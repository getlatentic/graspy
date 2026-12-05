import { describe, expect, it } from "vitest";
import fixture from "../../../../../tests/fixtures/subject-answers.json";
import { ANSWER_HEAD, answerText, cleanGoal, MAX_GOAL } from "./answer-text";

describe("the message the subjects card sends", () => {
  it("begins with the words the tutor's rules name", () => {
    expect(ANSWER_HEAD).toBe(fixture.head);
  });

  it.each(fixture.answers)("is $text for $typed", (answer) => {
    expect(answerText(answer.typed)).toBe(answer.text);
  });

  it("holds a goal of at most the length the server keeps", () => {
    expect(cleanGoal("x".repeat(MAX_GOAL + 20))).toHaveLength(MAX_GOAL);
    expect(MAX_GOAL).toBe(80);
  });

  it("holds nothing for a goal that is only spaces or full stops", () => {
    expect(cleanGoal(" . . ")).toBe("");
  });
});
