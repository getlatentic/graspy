import { describe, expect, it } from "vitest";
import fixture from "../../../../../tests/fixtures/path-answers.json";
import { ANSWER_PATH, answerArguments } from "./answer";

describe("the path card's answer", () => {
  it("is sent to the tool the server answers it with", () => {
    expect(ANSWER_PATH).toBe(fixture.tool);
  });

  it.each(fixture.answers)(
    "is sent as the server reads it, for $name",
    ({ paths, off, arguments: args }) => {
      expect(answerArguments(paths, new Set(off))).toEqual(args);
    },
  );
});
