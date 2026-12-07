import { describe, expect, it } from "vitest";
import { appCall } from "@/lib/a2a/request-data";
import type { ChatMessage } from "@/lib/chat-db";
import fixture from "../../../../../../tests/fixtures/path-answers.json";
import { ANSWER_PATH } from "./answering-calls";
import { PATH_UI, pathAnswerOf, replacedPathCards } from "./path-card";

let n = 0;
const card = (resourceUri: string): ChatMessage["metadata"] => ({
  card: {
    resourceUri,
    toolName: "x",
    toolInput: {},
    toolResult: { content: [] },
  },
});
const message = (
  sender: "ai" | "user",
  content: string,
  resourceUri?: string,
): ChatMessage => ({
  id: `m${n++}`,
  threadId: "t",
  type: sender === "user" ? "user" : "system",
  content,
  timestamp: n,
  sender,
  ...(resourceUri ? { metadata: card(resourceUri) } : {}),
});
const path = () => message("ai", "Here is a path.", PATH_UI);
const said = (text: string) => message("user", text);
/** The learner's message from a path card's button, carrying the view's checked answer. */
const chose = (courses: unknown[], text = "Add to my plan (1)") => {
  const sent = said(text);
  sent.metadata = { appCalls: [appCall(ANSWER_PATH, { courses })] };
  return sent;
};
const CHOSEN = [
  { subject: "Real analysis", steps: [{ title: "Limits", level: "SS 3" }] },
];
const replaced = (messages: ChatMessage[]) =>
  messages.filter((m) => replacedPathCards(messages).has(m.id));

const COURSES = {
  paths: [
    {
      subject: "Real analysis",
      steps: [
        { title: "Limits", level: "SS 3" },
        { title: "Sequences", level: "Undergraduate" },
        { title: "Series", level: "Undergraduate" },
      ],
    },
    {
      subject: "Chess",
      steps: [
        { title: "Openings", level: "" },
        { title: "Endgames", level: "" },
      ],
    },
  ],
};
const shownPath = (structuredContent: object = COURSES): ChatMessage => {
  const shown = path();
  shown.metadata!.card!.toolResult.structuredContent = structuredContent;
  return shown;
};

describe("the learner's answer to a path card", () => {
  it("is called the tool the server answers it with", () => {
    expect(ANSWER_PATH).toBe(fixture.tool);
  });

  it.each(fixture.answers)(
    "is the topics the view's call left out, for $name",
    ({ paths, off, arguments: args }) => {
      expect(pathAnswerOf(chose(args.courses), shownPath({ paths }))).toEqual({
        off,
      });
    },
  );

  it("is the last answer the message carries", () => {
    const sent = chose(CHOSEN);
    sent.metadata!.appCalls!.push(
      appCall(ANSWER_PATH, {
        courses: [
          { subject: "Chess", steps: [{ title: "Openings", level: "" }] },
        ],
      }),
    );

    expect(pathAnswerOf(sent, shownPath())).toEqual({
      off: ["0:0", "0:1", "0:2", "1:1"],
    });
  });

  it.each([
    ["no call", said("Add to my plan (1)")],
    [
      "a course of no topic of the card",
      chose([{ subject: "Chess", steps: [] }]),
    ],
    [
      "topics the card never offered",
      chose([
        { subject: "Cooking", steps: [{ title: "Eggs", level: "SS 1" }] },
      ]),
    ],
    [
      "a topic at a level the card did not show",
      chose([
        { subject: "Real analysis", steps: [{ title: "Limits", level: "" }] },
      ]),
    ],
    ["courses that are not a list", chose("Chess" as unknown as unknown[])],
  ])("is not read from a message with %s", (_, sent) => {
    expect(pathAnswerOf(sent, shownPath())).toBeNull();
  });

  it("is read from the words of a message kept from before the card answered by a call", () => {
    expect(
      pathAnswerOf(
        said("Add to my plan:\nCourse: Real analysis\n- Limits | SS 3"),
        shownPath(),
      ),
    ).toEqual(pathAnswerOf(chose(CHOSEN), shownPath()));
  });

  it("is read from the call, not the words, of a message that carries one", () => {
    const sent = chose(CHOSEN);
    sent.content = "Add to my plan:\nCourse: Real analysis\n- Sequences | Undergraduate";

    expect(pathAnswerOf(sent, shownPath())).toEqual(
      pathAnswerOf(chose(CHOSEN), shownPath()),
    );
  });

  it("is not read from a card that lists no courses", () => {
    expect(pathAnswerOf(chose(CHOSEN), shownPath({}))).toBeNull();
  });
});

describe("the path cards of a conversation", () => {
  it("keep a single card", () => {
    expect(replaced([said("real analysis"), path()])).toEqual([]);
  });

  it("give way to the card that comes of what the learner said was missing", () => {
    const first = path();
    const second = path();

    expect(
      replaced([said("real analysis"), first, said("black holes"), second]),
    ).toEqual([first]);
  });

  it("give way through every change, leaving only the last", () => {
    const [a, b, c] = [path(), path(), path()];

    expect(
      replaced([said("x"), a, said("more"), b, said("more again"), c]),
    ).toEqual([a, b]);
  });

  it("keep a card the learner answered, showing what they chose, beside a later one", () => {
    const answered = path();
    const later = path();

    expect(
      replaced([
        said("real analysis"),
        answered,
        chose(CHOSEN),
        message("ai", "Starting with limits."),
        said("and quantum computing"),
        later,
      ]),
    ).toEqual([]);
  });

  it("replace an unanswered card even after an answered one came between", () => {
    const [a, b, c] = [path(), path(), path()];

    expect(replaced([said("x"), a, said("more"), b, chose(CHOSEN), c])).toEqual(
      [a],
    );
  });

  it("keep a card a message from before cards answered by a call answered in words", () => {
    const [a, b] = [path(), path()];

    expect(
      replaced([a, said("Add to my plan:\nCourse: X\n- Y | Z"), b]),
    ).toEqual([]);
  });

  it("replace a card whose next message only starts like an answer", () => {
    const [a, b] = [path(), path()];

    expect(replaced([a, said("Add to my plan: more chess"), b])).toEqual([a]);
  });

  it("do not count cards of other kinds, or a learner's own message that holds one", () => {
    const choice = message("ai", "Which?", "ui://graspy/choice");
    const mine = message("user", "x");
    mine.metadata = card(PATH_UI);

    expect(replaced([choice, path(), mine])).toEqual([]);
  });
});
