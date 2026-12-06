import { describe, expect, it } from "vitest";
import type { ChatMessage } from "@/lib/chat-db";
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
  it("is the topics the answer left out, by their course and place", () => {
    const answer =
      "Add to my plan:\nCourse: Real analysis\n- Limits | SS 3\n- Series | Undergraduate\nCourse: Chess\n- Openings |";

    expect(pathAnswerOf(answer, shownPath())).toEqual({
      off: ["0:1", "1:1"],
    });
  });

  it("keeps a last topic that has no level, in the text the host trimmed", () => {
    const sent = "Add to my plan:\nCourse: Chess\n- Openings | \n- Endgames | ";

    expect(pathAnswerOf(sent.trim(), shownPath())).toEqual({
      off: ["0:0", "0:1", "0:2"],
    });
    expect(pathAnswerOf(sent, shownPath())).toEqual({
      off: ["0:0", "0:1", "0:2"],
    });
  });

  it.each([
    ["words with no course", "Add to my plan: real analysis please"],
    ["only the head", "Add to my plan:"],
    ["no head", "Course: Real analysis\n- Limits"],
    ["nothing", ""],
    ["a course of no topic of the card", "Add to my plan:\nCourse: Chess"],
    [
      "topics the card never offered",
      "Add to my plan:\nCourse: Cooking\n- Eggs | SS 1",
    ],
  ])("is not read from %s, which is the learner's own words", (_, content) => {
    expect(pathAnswerOf(content, shownPath())).toBeNull();
  });

  it("is not read from a card that lists no courses", () => {
    expect(
      pathAnswerOf(
        "Add to my plan:\nCourse: Chess\n- Openings | ",
        shownPath({}),
      ),
    ).toBeNull();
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
        said("Add to my plan:\nCourse: Real analysis\n- Limits | SS 3"),
        message("ai", "Starting with limits."),
        said("and quantum computing"),
        later,
      ]),
    ).toEqual([]);
  });

  it("replace an unanswered card even after an answered one came between", () => {
    const [a, b, c] = [path(), path(), path()];

    expect(
      replaced([
        said("x"),
        a,
        said("more"),
        b,
        said("Add to my plan:\nCourse: X\n- Y | Z"),
        c,
      ]),
    ).toEqual([a]);
  });

  it("do not count cards of other kinds, or a learner's own message that holds one", () => {
    const choice = message("ai", "Which?", "ui://graspy/choice");
    const mine = message("user", "x");
    mine.metadata = card(PATH_UI);

    expect(replaced([choice, path(), mine])).toEqual([]);
  });
});
