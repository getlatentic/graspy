import { describe, expect, it } from "vitest";
import ar from "@/locales/ar.json";
import en from "@/locales/en.json";
import pcm from "@/locales/pcm.json";
import yo from "@/locales/yo.json";
import type { ChatMessage } from "@/lib/chat-db";
import fixture from "../../../../../../tests/fixtures/subject-answers.json";
import { answerLine } from "./answer-line";
import { answeredCards, withAnswered } from "./card-answers";
import { asksLearner, awaitsChoice } from "./choice-card";
import {
  SUBJECTS_UI,
  answeredSubjects,
  subjectAnswerMeta,
  subjectAnswerOf,
} from "./subject-answer";

let n = 0;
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
  ...(resourceUri
    ? {
        metadata: {
          card: {
            resourceUri,
            toolName: "offer_subjects",
            toolInput: {},
            toolResult: { content: [], _meta: { kept: true } },
          },
        },
      }
    : {}),
});
const card = () => message("ai", "I've saved your details.", SUBJECTS_UI);
const said = (text: string) => message("user", text);

describe("the answer of the subjects card", () => {
  it("begins with the words the card sends", () => {
    expect(fixture.answers.every((a) => a.text.startsWith(fixture.head))).toBe(
      true,
    );
  });

  it.each(fixture.answers)("is read from $text", (answer) => {
    expect(subjectAnswerOf(answer.text)).toBe(answer.goal);
  });

  it.each(fixture.notAnswers)("is not read from %j", (text) => {
    expect(subjectAnswerOf(text)).toBeNull();
  });
});

describe("the subjects cards the learner has answered", () => {
  it("are the cards the learner's next message answers", () => {
    const shown = card();

    const answered = answeredSubjects([
      said("hi"),
      shown,
      said("I want to learn: AI."),
    ]);

    expect([...answered]).toEqual([[shown.id, "AI"]]);
  });

  it("leave a card open when no answer follows", () => {
    expect(answeredSubjects([card(), said("Why?")]).size).toBe(0);
    expect(answeredSubjects([card()]).size).toBe(0);
  });

  it("answer a card by its own kind only", () => {
    const form = message("ai", "About you.", "ui://graspy/details");

    expect(answeredSubjects([form, said("I want to learn: AI.")]).size).toBe(0);
  });

  it("reach the views as the goal, beside the forms' answers", () => {
    const shown = card();

    const answered = answeredCards([shown, said("I want to learn: Biology.")]);

    expect(answered.get(shown.id)).toEqual(subjectAnswerMeta("Biology"));
    expect(answered.get(shown.id)).toEqual({ goal: "Biology" });
  });
});

describe("a subjects card that was answered", () => {
  it("carries the goal in the result's _meta, beside what was there", () => {
    const shown = card().metadata!.card!;

    const answered = withAnswered(shown, subjectAnswerMeta("AI"));

    expect(answered.toolResult._meta).toEqual({
      kept: true,
      answered: { goal: "AI" },
    });
    expect(shown.toolResult._meta).toEqual({ kept: true });
  });
});

describe("the subjects card as a question", () => {
  it("is one the conversation waits on while it is the last message", () => {
    expect(asksLearner(SUBJECTS_UI)).toBe(true);
    expect(awaitsChoice(card())).toBe(true);
    expect(awaitsChoice(said("I want to learn: AI."))).toBe(false);
  });
});

describe("the learner's bubble for the subjects card's answer", () => {
  type Messages = { chat: { subjectAnswer: string } };
  const locales: Record<string, Messages> = { en, ar, pcm, yo };
  const translator =
    (messages: Messages) =>
    (key: string, values: Record<string, string | number> = {}) =>
      messages.chat[key.replace("chat.", "") as keyof Messages["chat"]].replace(
        /\{(\w+)\}/g,
        (_, name) => String(values[name]),
      );

  it.each(Object.keys(locales))("is a line of their own in %s", (locale) => {
    const t = translator(locales[locale]);
    for (const answer of fixture.answers) {
      const line = answerLine(answer.text, t);
      expect(line).toContain(answer.goal);
      expect(line).not.toContain(fixture.head);
    }
  });

  it("reads as a person's in English", () => {
    const t = translator(en);

    expect(answerLine("I want to learn: Biology.", t)).toBe(
      "I want to learn \u2068Biology\u2069",
    );
  });

  it("keeps the subject in its own direction inside an Arabic sentence", () => {
    const line = answerLine("I want to learn: Biology.", translator(ar));

    expect(line).toContain("\u2068Biology\u2069");
  });

  it("is nothing for what the learner typed", () => {
    expect(answerLine("I want to learn AI", translator(en))).toBeNull();
  });
});
