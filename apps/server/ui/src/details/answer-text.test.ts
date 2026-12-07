import { describe, expect, it } from "vitest";
import type { AboutYou } from "@/lib/content";
import fixture from "../../../../../tests/fixtures/form-answers.json";
import { answerText } from "./use-about-you";

const form = (
  names: Record<string, string>,
  languages?: { code: string; name: string }[],
): AboutYou => ({ names, languages }) as unknown as AboutYou;

describe("the message the About you form sends", () => {
  it.each(fixture.answers)("is $text", (answer) => {
    const languages = answer.languageCode
      ? [{ code: answer.languageCode, name: answer.language }]
      : undefined;

    const sent = answerText(
      form({ [answer.code]: answer.country }, languages),
      {
        country: answer.code,
        language: answer.languageCode ?? "",
        className: answer.className,
        course: answer.course,
      },
    );

    expect(sent).toBe(answer.text);
  });
});
