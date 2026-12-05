import { describe, expect, it } from "vitest";
import contract from "./card-contract.json";
import {
  helpOf,
  isAboutYou,
  isChoiceSet,
  isPassageSet,
  isPathChoice,
  isPracticeSet,
  isStartLesson,
  isSubjectAnswer,
  isSubjectPick,
  practiceAnswer,
  type AboutYou,
  type PathChoice,
  type PracticeSet,
  type StartLesson,
} from "./content";

const PRACTICE = "ui://graspy/practice";
const PASSAGE = "ui://graspy/passage";
const CHOICE = "ui://graspy/choice";
const DETAILS = "ui://graspy/details";
const PATH = "ui://graspy/path";
const START = "ui://graspy/start";
const SUBJECTS = "ui://graspy/subjects";

describe("the server's cards", () => {
  it("are what each view shows", () => {
    expect(isPracticeSet(contract.content[PRACTICE])).toBe(true);
    expect(isPassageSet(contract.content[PASSAGE])).toBe(true);
    expect(isChoiceSet(contract.content[CHOICE])).toBe(true);
    expect(isAboutYou(contract.content[DETAILS])).toBe(true);
    expect(isPathChoice(contract.content[PATH])).toBe(true);
    expect(isStartLesson(contract.content[START])).toBe(true);
    expect(isSubjectPick(contract.content[SUBJECTS])).toBe(true);
  });

  it("are refused as subjects with none, or with a blank one", () => {
    expect(isSubjectPick({ subjects: [] })).toBe(false);
    expect(isSubjectPick({ subjects: ["Biology", " "] })).toBe(false);
    expect(isSubjectPick({ subjects: ["Biology", 7] })).toBe(false);
    expect(isSubjectPick({})).toBe(false);
  });

  it("read a subjects answer as a goal that is not blank", () => {
    expect(isSubjectAnswer({ goal: "AI" })).toBe(true);
    expect(isSubjectAnswer({ goal: " " })).toBe(false);
    expect(isSubjectAnswer({ country: "NG" })).toBe(false);
    expect(isSubjectAnswer(null)).toBe(false);
  });

  it("are refused as a path with no topic, or a topic with no title", () => {
    const path = contract.content[PATH] as PathChoice;
    expect(isPathChoice({ paths: [] })).toBe(false);
    expect(isPathChoice({ paths: [{ ...path.paths[0], steps: [] }] })).toBe(
      false,
    );
    expect(
      isPathChoice({
        paths: [{ ...path.paths[0], steps: [{ title: " ", level: "SS 1" }] }],
      }),
    ).toBe(false);
  });

  it("are refused as a lesson to open unless it is one of the app's own", () => {
    const start = contract.content[START] as StartLesson;
    expect(isStartLesson({ ...start, openPath: "https://evil.example" })).toBe(
      false,
    );
    expect(isStartLesson({ ...start, status: "done" })).toBe(false);
    expect(isStartLesson({ ...start, target: null })).toBe(false);
  });

  it("carry the class a form starts on, and are read without one", () => {
    const form = contract.content[DETAILS] as AboutYou;
    expect(form.className).toBe("JSS 2");
    expect(isAboutYou({ ...form, className: null })).toBe(true);
    expect(isAboutYou({ ...form, className: undefined })).toBe(true);
    expect(isAboutYou({ ...form, className: 7 })).toBe(false);
  });

  it("are refused as a form when a country has no classes", () => {
    const form = contract.content[DETAILS] as AboutYou;
    expect(isAboutYou({ ...form, classListOf: { NG: 0 } })).toBe(false);
    expect(isAboutYou({ ...form, countries: [] })).toBe(false);
  });

  it("are refused as a choice when they have fewer than two answers", () => {
    expect(isChoiceSet({ question: "Which?", options: ["A"] })).toBe(false);
    expect(isChoiceSet({ question: " ", options: ["A", "B"] })).toBe(false);
  });

  it("are answered with the arguments the server reads", () => {
    const set = contract.content[PRACTICE] as PracticeSet;
    const { arguments: expected } = contract.answer;

    expect(
      practiceAnswer(
        set.questions[0],
        expected.chosenIndex,
        contract.meta.where,
        `${contract.meta.viewUUID}:0`,
      ),
    ).toEqual(expected);
  });

  it("are refused when a passage has nothing to read", () => {
    expect(isPassageSet({ ...contract.content[PASSAGE], passage: " " })).toBe(
      false,
    );
  });
});

const QUESTION = {
  question: "Convert 13/40 to a decimal.",
  options: ["0.325", "0.35", "3.25"],
  answerIndex: 0,
  correctFeedback: "13 ÷ 40 = 0.325.",
  incorrectFeedback: "Divide the top by the bottom.",
  hint: "",
};

const setOf = (...questions: object[]) => ({ instruction: "", questions });

describe("a practice set", () => {
  it("accepts a question the card can show", () => {
    expect(isPracticeSet(setOf(QUESTION))).toBe(true);
  });

  it.each([
    ["one option", { options: ["0.325"] }],
    ["an answer past the options", { answerIndex: 3 }],
    ["a negative answer", { answerIndex: -1 }],
    ["an answer that is not a whole number", { answerIndex: 0.5 }],
    ["options that are not text", { options: [1, 2, 3] }],
    ["no feedback", { correctFeedback: undefined }],
  ])("rejects %s, which the card cannot mark", (_, change) => {
    expect(isPracticeSet(setOf({ ...QUESTION, ...change }))).toBe(false);
  });

  it("takes one to five questions", () => {
    const setOfCount = (count: number) => setOf(...Array(count).fill(QUESTION));
    expect(isPracticeSet(setOfCount(0))).toBe(false);
    expect(isPracticeSet(setOfCount(5))).toBe(true);
    expect(isPracticeSet(setOfCount(6))).toBe(false);
  });
});

describe("the help a wrong answer to a check is given", () => {
  it("is read from answer_check's result", () => {
    expect(helpOf({ help: { kind: "narrow", keep: [0, 3] } })).toEqual({
      kind: "narrow",
      keep: [0, 3],
    });
    expect(helpOf({ help: { kind: "told" } })).toEqual({
      kind: "told",
      keep: [],
    });
  });

  it("keeps only the options it names by number", () => {
    expect(
      helpOf({ help: { kind: "narrow", keep: [0, "1", 2.5, 3] } }),
    ).toEqual({ kind: "narrow", keep: [0, 3] });
  });

  it("is none for a right answer, a kept call, or help it does not know", () => {
    expect(helpOf({ correct: true })).toBeNull();
    expect(helpOf(undefined)).toBeNull();
    expect(helpOf({ help: { kind: "solve" } })).toBeNull();
  });
});
