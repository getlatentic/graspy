import { describe, expect, it } from "vitest";
import contract from "@/lib/a2a/reply-contract.json";
import type { CurriculumData } from "./curriculum-record";
import {
  canonicalLessonLanguage,
  keepingLessonLanguage,
  LESSON_LANGUAGES,
  lessonLanguageKey,
  lessonLanguageOf,
} from "./lesson-language";

const plan = (update: Partial<CurriculumData> = {}): CurriculumData => ({
  id: "current",
  planId: "plan-1",
  country: "Nigeria",
  language: "English",
  languageName: "English",
  gradeLevel: "SS 3",
  subjects: [],
  createdAt: 1,
  updatedAt: 1,
  ...update,
});

describe("the language a plan's lessons are written in", () => {
  it("is English for a plan made in English", () => {
    expect(lessonLanguageOf(plan())).toBe("English");
  });

  it("is the one the learner asked the tutor for", () => {
    expect(lessonLanguageOf(plan({ lessonLanguage: "Yoruba" }))).toBe("Yoruba");
  });

  it("is back to English when the learner asks for it again", () => {
    expect(
      lessonLanguageOf(plan({ language: "Yoruba", lessonLanguage: "English" })),
    ).toBe("English");
  });

  it("is the plan's language when its name is missing, as in a plan from an earlier version", () => {
    expect(lessonLanguageOf(plan({ languageName: undefined }))).toBe("English");
  });
});

describe("a plan made again", () => {
  it("keeps the language the learner asked for", () => {
    const again = keepingLessonLanguage(
      plan({ planId: "plan-2" }),
      plan({ lessonLanguage: "Yoruba" }),
    );

    expect(again.lessonLanguage).toBe("Yoruba");
  });

  it("is the very plan when there is nothing to keep", () => {
    const rebuilt = plan({ planId: "plan-2" });

    expect(keepingLessonLanguage(rebuilt, plan())).toBe(rebuilt);
    expect(keepingLessonLanguage(rebuilt, null)).toBe(rebuilt);
  });
});

describe("the languages a lesson can be written in", () => {
  it("are the server's", () => {
    expect(LESSON_LANGUAGES).toEqual(contract.lessonLanguages);
  });

  it.each([
    ["en", "English"],
    ["English (Nigeria)", "English"],
    ["Yorùbá", "Yoruba"],
    ["yo", "Yoruba"],
    ["pidgin", "Nigerian Pidgin"],
  ])("name %s as %s", (written, name) => {
    expect(canonicalLessonLanguage(written)).toBe(name);
  });

  it.each([["French"], ["x".repeat(100)], [""], [undefined], [42]])(
    "fall back to English for %s",
    (written) => {
      expect(canonicalLessonLanguage(written)).toBe("English");
    },
  );

  it("file two writings of a language together", () => {
    expect(lessonLanguageKey("en")).toBe(
      lessonLanguageKey("English (Nigeria)"),
    );
    expect(lessonLanguageKey("Yorùbá")).not.toBe(lessonLanguageKey("English"));
  });

  it("make a plan with a language it cannot be written in an English one", () => {
    expect(lessonLanguageOf(plan({ lessonLanguage: "Klingon" }))).toBe(
      "English",
    );
  });
});
