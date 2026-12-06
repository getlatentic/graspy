import { describe, expect, it } from "vitest";
import { answerText, offIn, stepKey } from "./answer-text";

const PATHS = [
  {
    subject: "Real analysis",
    goal: "Real analysis",
    steps: [
      { title: "Limits", level: "SS 3" },
      { title: "Sequences", level: "Undergraduate" },
    ],
  },
  {
    subject: "Chess",
    goal: "Chess",
    steps: [
      { title: "Openings", level: "" },
      { title: "Endgames", level: "" },
    ],
  },
];

describe("the topics an answer left out", () => {
  it("are what answerText did not write, whatever the learner turned off", () => {
    const off = new Set([stepKey(0, 1), stepKey(1, 0)]);

    expect(offIn(PATHS, answerText(PATHS, off))).toEqual(off);
  });

  it("leave a whole course out when the answer names none of its topics", () => {
    const off = new Set([stepKey(1, 0), stepKey(1, 1)]);

    expect(offIn(PATHS, answerText(PATHS, off))).toEqual(off);
  });

  it("are every topic of the card the answer does not name", () => {
    const answer = "Add to my plan:\nCourse: Chess\n- Openings | ";

    expect(offIn(PATHS, answer)).toEqual(
      new Set([stepKey(0, 0), stepKey(0, 1), stepKey(1, 1)]),
    );
  });

  it("are none to read from an answer that names no topic of the card", () => {
    expect(offIn(PATHS, "Add to my plan:\nCourse: Cooking\n- Eggs | ")).toBe(
      null,
    );
    expect(offIn(PATHS, "Add to my plan:")).toBe(null);
  });
});
