import { describe, expect, it } from "vitest";
import ar from "@/locales/ar.json";
import en from "@/locales/en.json";
import pcm from "@/locales/pcm.json";
import yo from "@/locales/yo.json";
import type { ChatMessage } from "@/lib/chat-db";
import fixture from "../../../../../../tests/fixtures/form-answers.json";
import { answerLine } from "./answer-line";
import {
  DETAILS_UI,
  answeredForms,
  formAnswerMeta,
  formAnswerOf,
} from "./form-answer";
import { withAnswered } from "./card-answers";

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
            toolName: "ask_about_you",
            toolInput: {},
            toolResult: { content: [], _meta: { kept: true } },
          },
        },
      }
    : {}),
});
const form = () => message("ai", "Tell me about you.", DETAILS_UI);
const said = (text: string) => message("user", text);

type Messages = { chat: { formAnswer: string; formAnswerCourse: string } };

const translator =
  (messages: Messages) =>
  (key: string, values: Record<string, string | number> = {}) =>
    messages.chat[key.replace("chat.", "") as keyof Messages["chat"]].replace(
      /\{(\w+)\}/g,
      (_, name) => String(values[name]),
    );

describe("the answer of the About you form", () => {
  it.each(fixture.answers)("is read from $text", (answer) => {
    expect(formAnswerOf(answer.text)).toEqual({
      country: answer.country,
      code: answer.code,
      className: answer.className,
      course: answer.course,
    });
  });

  it.each(fixture.notAnswers)("is not read from %j", (text) => {
    expect(formAnswerOf(text)).toBeNull();
  });
});

describe("the forms the learner has answered", () => {
  it("are the forms the learner's next message answers", () => {
    const first = form();
    const second = form();
    const answered = answeredForms([
      first,
      said("Hello"),
      second,
      said("Country: Nigeria (NG). Class: SS 3."),
    ]);
    expect([...answered.keys()]).toEqual([second.id]);
    expect(answered.get(second.id)?.className).toBe("SS 3");
  });

  it("leave a form open when no answer follows", () => {
    expect(answeredForms([form(), said("Why?")]).size).toBe(0);
    expect(answeredForms([form()]).size).toBe(0);
  });

  it("answer every form that came before one reply", () => {
    const a = form();
    const b = form();
    const answered = answeredForms([
      a,
      b,
      said("Country: Ghana (GH). Class: Basic 5."),
    ]);
    expect([...answered.keys()]).toEqual([a.id, b.id]);
  });
});

describe("a card whose form was answered", () => {
  it("carries the choice in the result's _meta, beside what was there", () => {
    const shown = form().metadata!.card!;
    const answered = withAnswered(
      shown,
      formAnswerMeta({
        country: "Nigeria",
        code: "NG",
        className: "Undergraduate",
        course: "Law",
      }),
    );
    expect(answered.toolResult._meta).toEqual({
      kept: true,
      answered: { country: "NG", className: "Undergraduate", course: "Law" },
    });
    expect(shown.toolResult._meta).toEqual({ kept: true });
  });
});

describe("the learner's bubble for the form's answer", () => {
  const locales: Record<string, Messages> = { en, ar, pcm, yo };

  it.each(Object.keys(locales))("is a line of their own in %s", (locale) => {
    const t = translator(locales[locale]);
    for (const answer of fixture.answers) {
      const line = answerLine(answer.text, t);
      expect(line).toContain(answer.country);
      expect(line).toContain(answer.className);
      if (answer.course) expect(line).toContain(answer.course);
      expect(line).not.toMatch(/Country:|\([A-Z]{2}\)/);
    }
  });

  it("is a middle-dot line in English", () => {
    const t = translator(en);
    expect(answerLine("Country: Nigeria (NG). Class: SS 3.", t)).toBe(
      "Nigeria · SS 3",
    );
    expect(
      answerLine(
        "Country: Nigeria (NG). Class: Undergraduate. Course: Law.",
        t,
      ),
    ).toBe("Nigeria · Undergraduate · Law");
  });

  it("is nothing for what the learner typed", () => {
    expect(answerLine("I like maths", translator(en))).toBeNull();
  });
});
