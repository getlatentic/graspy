import { describe, expect, it } from "vitest";
import type { AboutYou } from "@/lib/content";
import fixture from "../../../../../tests/fixtures/form-answers.json";
import { answerText } from "./use-about-you";

const LANGUAGES = [
  { code: "yo", name: "Yoruba" },
  { code: "ha", name: "Hausa" },
  { code: "es", name: "Spanish" },
];

const form = (names: Record<string, string>, language?: string): AboutYou =>
  ({
    names,
    language,
    languages: language ? LANGUAGES : undefined,
  }) as unknown as AboutYou;

describe("the message the About you form sends", () => {
  it.each(fixture.answers)("is $text", (answer) => {
    const started = answer.languageWas ?? answer.languageCode;

    const sent = answerText(form({ [answer.code]: answer.country }, started), {
      country: answer.code,
      language: answer.languageCode ?? "",
      className: answer.className,
      course: answer.course,
    });

    expect(sent).toBe(answer.text);
  });
});
