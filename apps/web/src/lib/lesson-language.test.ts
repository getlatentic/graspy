import { describe, expect, it } from "vitest";
import type { CurriculumData } from "./curriculum-record";
import { keepingLessonLanguage, lessonLanguageOf } from "./lesson-language";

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
  });
});
