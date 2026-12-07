import { describe, expect, it } from "vitest";
import { appCall } from "@/lib/a2a/request-data";
import type { ChatMessage } from "@/lib/chat-db";
import { ANSWER_DETAILS, ANSWER_PATH } from "./answering-calls";
import { answersIn, withAnswered } from "./card-answers";
import { CHOICE_UI } from "./choice-card";
import { DETAILS_UI } from "./form-answer";
import { PATH_UI } from "./path-card";
import { SUBJECTS_UI } from "./subject-answer";
import { FORM_SHOWN } from "./form-shown.fixture";

let n = 0;
const message = (
  sender: "ai" | "user",
  content: string,
  card?: { resourceUri: string; structuredContent?: Record<string, unknown> },
): ChatMessage => ({
  id: `m${n++}`,
  threadId: "t",
  type: sender === "user" ? "user" : "system",
  content,
  timestamp: n,
  sender,
  ...(card
    ? {
        metadata: {
          card: {
            resourceUri: card.resourceUri,
            toolName: "x",
            toolInput: {},
            toolResult: {
              content: [],
              structuredContent: card.structuredContent,
              _meta: { kept: true },
            },
          },
        },
      }
    : {}),
});
const card = (
  resourceUri: string,
  structuredContent?: Record<string, unknown>,
) => message("ai", "Here.", { resourceUri, structuredContent });
const said = (text: string) => message("user", text);

/** The learner's message from a card's button, carrying the answer its view had checked. */
const carrying = (
  text: string,
  tool: string,
  args: Record<string, unknown>,
) => {
  const sent = said(text);
  sent.metadata = { appCalls: [appCall(tool, args)] };
  return sent;
};
const formAnswer = (
  args: Record<string, unknown> = { country: "NG", className: "SS 3" },
) => carrying("Continue", ANSWER_DETAILS, args);
const pathAnswer = (subject = "Real analysis") =>
  carrying("Add to my plan (1)", ANSWER_PATH, {
    courses: [{ subject, steps: [{ title: "Limits", level: "SS 3" }] }],
  });

describe("the About you form's answer", () => {
  it("is what the learner's next message says, and the card shows it", () => {
    const form = card(DETAILS_UI);
    const answer = formAnswer();

    const { answered, answerIds } = answersIn([form, answer]);

    expect(answered.get(form.id)).toEqual({
      country: "NG",
      className: "SS 3",
      course: "",
    });
    expect(answerIds).toEqual(new Set([answer.id]));
  });

  it("carries the course of a learner after school", () => {
    const form = card(DETAILS_UI);

    const { answered } = answersIn([
      form,
      formAnswer({ country: "SK", className: "Graduate", course: "Law" }),
    ]);

    expect(answered.get(form.id)).toEqual({
      country: "SK",
      className: "Graduate",
      course: "Law",
    });
  });

  it("is only that of the form the answer follows", () => {
    const first = card(DETAILS_UI);
    const second = card(DETAILS_UI);

    const { answered } = answersIn([
      first,
      said("Hello"),
      second,
      formAnswer(),
    ]);

    expect([...answered.keys()]).toEqual([second.id]);
  });

  it("answers every form that came before one reply", () => {
    const a = card(DETAILS_UI);
    const b = card(DETAILS_UI);

    const { answered } = answersIn([a, b, formAnswer()]);

    expect([...answered.keys()]).toEqual([a.id, b.id]);
  });
});

describe("the subjects card's answer", () => {
  it("is the goal the next message names, tapped or typed", () => {
    const subjects = card(SUBJECTS_UI);
    const answer = said("I want to learn: Learning to fly.");

    const { answered, answerIds } = answersIn([subjects, answer]);

    expect(answered.get(subjects.id)).toEqual({ goal: "Learning to fly" });
    expect(answerIds.has(answer.id)).toBe(true);
  });
});

describe("the path card's answer", () => {
  const paths = {
    paths: [
      {
        subject: "Real analysis",
        steps: [
          { title: "Limits", level: "SS 3" },
          { title: "Series", level: "" },
        ],
      },
    ],
  };

  it("is the topics left out of the answer, which it names the topics kept of", () => {
    const path = card(PATH_UI, paths);
    const answer = pathAnswer();

    const { answered, answerIds } = answersIn([path, answer]);

    expect(answered.get(path.id)).toEqual({ off: ["0:1"] });
    expect(answerIds.has(answer.id)).toBe(true);
  });

  it("is not a message worded as one that names no topic of the card", () => {
    const path = card(PATH_UI, paths);

    const { answered, answerIds } = answersIn([path, pathAnswer("Chess")]);

    expect(answered.size).toBe(0);
    expect(answerIds.size).toBe(0);
  });

  it("is not what the learner says is missing", () => {
    const path = card(PATH_UI);
    const note = said("Something is missing: black holes");

    const { answered, answerIds } = answersIn([path, note]);

    expect(answered.size).toBe(0);
    expect(answerIds.size).toBe(0);
  });
});

describe("the choice card's answer", () => {
  const options = { question: "Which class?", options: ["JSS 1", "JSS 2"] };

  it("is the option the learner's next message is the words of", () => {
    const choice = card(CHOICE_UI, options);
    const answer = said("JSS 2");

    const { answered, answerIds } = answersIn([choice, answer]);

    expect(answered.get(choice.id)).toEqual({ option: "JSS 2" });
    expect(answerIds.has(answer.id)).toBe(true);
  });

  it("is not a message that is none of the options", () => {
    const choice = card(CHOICE_UI, options);

    const { answered, answerIds } = answersIn([choice, said("Primary 6")]);

    expect(answered.size).toBe(0);
    expect(answerIds.size).toBe(0);
  });

  it("is not read from a card with no options", () => {
    expect(answersIn([card(CHOICE_UI), said("JSS 2")]).answered.size).toBe(0);
  });
});

describe("a message that is the learner's own words", () => {
  it.each([
    [
      "the form's",
      DETAILS_UI,
      "Country: Nigeria (NG). Class: SS 3.",
      FORM_SHOWN,
    ],
    [
      "a path card's",
      PATH_UI,
      "Add to my plan:\nCourse: Real analysis\n- Limits | SS 3",
      {
        paths: [
          {
            subject: "Real analysis",
            steps: [{ title: "Limits", level: "SS 3" }],
          },
        ],
      },
    ],
  ])(
    "is %s answer in the old words only in a message that carries no call",
    (_, resourceUri, text, shown) => {
      const kept = said(text);
      const tapped = said(text);
      tapped.metadata = {
        appCalls: [
          {
            jsonrpc: "2.0",
            id: 1,
            method: "tools/call",
            params: { name: "answer_practice", arguments: {} },
          },
        ],
      };

      expect(
        answersIn([card(resourceUri, shown), kept]).answerIds.has(kept.id),
      ).toBe(true);
      const { answered, answerIds } = answersIn([
        card(resourceUri, shown),
        tapped,
      ]);
      expect(answered.size).toBe(0);
      expect(answerIds.size).toBe(0);
    },
  );

  it.each([
    ["with no card before it", [formAnswer()]],
    ["after a card of another kind", [card(SUBJECTS_UI), formAnswer()]],
    ["after a reply with no card", [message("ai", "Hi"), pathAnswer()]],
    ["that no answer follows", [card(DETAILS_UI), said("Why?")]],
  ] as const)("is not an answer, %s", (_, messages) => {
    const { answered, answerIds } = answersIn(messages);

    expect(answered.size).toBe(0);
    expect(answerIds.size).toBe(0);
  });

  it("is one the card does not read, though another message answered it", () => {
    const form = card(DETAILS_UI);
    const first = formAnswer();
    const later = formAnswer({ country: "GH", className: "Basic 5" });

    const { answerIds } = answersIn([form, first, later]);

    expect(answerIds).toEqual(new Set([first.id]));
  });
});

describe("a card that was answered", () => {
  it("carries the choice in the result's _meta, beside what was there", () => {
    const shown = card(SUBJECTS_UI).metadata!.card!;

    const answered = withAnswered(shown, { goal: "AI" });

    expect(answered.toolResult._meta).toEqual({
      kept: true,
      answered: { goal: "AI" },
    });
    expect(shown.toolResult._meta).toEqual({ kept: true });
  });
});
