import { describe, expect, it } from "vitest";
import fixture from "../../../../../../tests/fixtures/form-answers.json";
import { formAnswerMeta, formAnswerOf } from "./form-answer";

describe("the answer of the About you form", () => {
  it.each(fixture.answers)("is read from $text", (answer) => {
    expect(formAnswerOf(answer.text)).toEqual({
      country: answer.country,
      code: answer.code,
      language: answer.languageCode ?? "",
      className: answer.className,
      course: answer.course,
    });
  });

  it.each(fixture.notAnswers)("is not read from %j", (text) => {
    expect(formAnswerOf(text)).toBeNull();
  });

  it("is told to the form by the country's code", () => {
    expect(
      formAnswerMeta({
        country: "Nigeria",
        code: "NG",
        language: "",
        className: "Undergraduate",
        course: "Law",
      }),
    ).toEqual({ country: "NG", className: "Undergraduate", course: "Law" });
  });

  it("tells the form the language the learner chose", () => {
    expect(
      formAnswerMeta({
        country: "Nigeria",
        code: "NG",
        language: "yo",
        className: "SS 3",
        course: "",
      }),
    ).toEqual({ country: "NG", className: "SS 3", course: "", language: "yo" });
  });
});
