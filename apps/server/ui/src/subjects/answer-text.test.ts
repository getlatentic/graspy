import { describe, expect, it } from "vitest";
import fixture from "../../../../../tests/fixtures/subject-answers.json";
import {
  ANSWER_HEAD,
  answerText,
  cleanGoal,
  cutTo,
  MAX_GOAL,
} from "./answer-text";

describe("the message the subjects card sends", () => {
  it("begins with the words the tutor's rules name", () => {
    expect(ANSWER_HEAD).toBe(fixture.head);
  });

  it("holds a goal of the length the server keeps", () => {
    expect(MAX_GOAL).toBe(fixture.maxGoal);
  });

  it.each(fixture.answers)("is $text for $typed", (answer) => {
    expect(answerText(answer.typed)).toBe(answer.text);
    expect(cleanGoal(answer.typed)).toBe(answer.goal);
  });

  it("holds a goal of at most the length the server keeps", () => {
    expect(cleanGoal("x".repeat(MAX_GOAL + 20))).toHaveLength(MAX_GOAL);
  });

  it("holds nothing for a goal that is only spaces or full stops", () => {
    expect(cleanGoal(" . . ")).toBe("");
  });

  it("cuts by whole characters, so no character is left in halves", () => {
    const cut = cutTo("a" + "\u{1F600}".repeat(5), 3);

    expect(Array.from(cut)).toHaveLength(3);
    expect(cut).toBe("a\u{1F600}\u{1F600}");
  });
});
