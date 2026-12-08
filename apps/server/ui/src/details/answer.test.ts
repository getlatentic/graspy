import { describe, expect, it } from "vitest";
import fixture from "../../../../../tests/fixtures/details-answers.json";
import { ANSWER_DETAILS, answerArguments } from "./answer";

describe("the About you form's answer", () => {
  it("is sent to the tool the server answers it with", () => {
    expect(ANSWER_DETAILS).toBe(fixture.tool);
  });

  it.each(fixture.answers)(
    "is sent as the server reads it: $arguments",
    ({ arguments: args }) => {
      const kept = { ...args, sent: true };

      expect(answerArguments(kept)).toEqual(args);
    },
  );
});
