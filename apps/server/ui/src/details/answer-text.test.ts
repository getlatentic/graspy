import { describe, expect, it } from "vitest";
import type { AboutYou } from "@/lib/content";
import fixture from "../../../../../tests/fixtures/form-answers.json";
import { answerText } from "./use-about-you";

const form = (names: Record<string, string>): AboutYou =>
  ({ names }) as unknown as AboutYou;

describe("the message the About you form sends", () => {
  it.each(fixture.answers)("is $text", (answer) => {
    const sent = answerText(form({ [answer.code]: answer.country }), {
      country: answer.code,
      className: answer.className,
      course: answer.course,
    });

    expect(sent).toBe(answer.text);
  });
});
