import { describe, expect, it } from "vitest";
import contract from "@/lib/a2a/reply-contract.json";
import keys from "../../../../tests/fixtures/language-keys.json";
import type { CurriculumData } from "./curriculum-record";
import {
  keepingLessonLanguage,
  LESSON_LANGUAGES,
  OTHER_LANGUAGES,
  lessonLanguageKey,
  lessonLanguageOf,
  planLanguageOf,
  supportedLessonLanguage,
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

  it("and the others a plan can name are the server's", () => {
    expect(OTHER_LANGUAGES).toEqual(contract.otherLanguages);
  });

  it.each([
    ["es", "Spanish", "Spanish (Mexico)"],
    ["ar", "Arabic", "العربية"],
  ])("file %s, %s and %s as one", (code, name, written) => {
    expect(lessonLanguageKey(code)).toBe(lessonLanguageKey(name));
    expect(lessonLanguageKey(written)).toBe(lessonLanguageKey(name));
  });

  it.each([
    ["en", "English"],
    ["English (Nigeria)", "English"],
    ["Yorùbá", "Yoruba"],
    ["yo", "Yoruba"],
    ["pidgin", "Nigerian Pidgin"],
  ])("name %s as %s", (written, name) => {
    expect(supportedLessonLanguage(written)).toBe(name);
  });

  it.each([
    ["French"],
    ["Spanish"],
    ["x".repeat(100)],
    [""],
    [undefined],
    [42],
  ])("are not what %s is", (written) => {
    expect(supportedLessonLanguage(written)).toBeNull();
  });

  it("file two writings of a language together, and two other languages apart", () => {
    expect(lessonLanguageKey("en")).toBe(
      lessonLanguageKey("English (Nigeria)"),
    );
    expect(lessonLanguageKey("Yorùbá")).not.toBe(lessonLanguageKey("English"));
    expect(lessonLanguageKey("Spanish")).toBe(lessonLanguageKey(" spanish "));
    expect(lessonLanguageKey("Spanish")).not.toBe(lessonLanguageKey("English"));
    expect(lessonLanguageKey("Spanish")).not.toBe(lessonLanguageKey("Arabic"));
  });
});

describe("the key a language is filed under", () => {
  it.each(keys.keys)("is $key for $input, as on the server", (found) => {
    expect(lessonLanguageKey(found.input)).toBe(found.key);
  });
});

describe("the language of a plan whose language lessons cannot be asked in", () => {
  it.each([["Spanish"], ["Arabic"], ["French"]])(
    "is %s, as before a language could be asked for",
    (language) => {
      const own = plan({ language, languageName: language });

      expect(lessonLanguageOf(own)).toBe(language);
      expect(planLanguageOf(own)).toBe(language);
    },
  );

  it("is still the plan's own when the learner asked for English", () => {
    expect(
      lessonLanguageOf(
        plan({
          language: "Spanish",
          languageName: "Spanish",
          lessonLanguage: "English",
        }),
      ),
    ).toBe("English");
    expect(
      planLanguageOf(
        plan({
          language: "Spanish",
          languageName: "Spanish",
          lessonLanguage: "English",
        }),
      ),
    ).toBe("Spanish");
  });

  it("is the plan's own when what was kept as the learner's ask is not a language lessons come in", () => {
    expect(
      lessonLanguageOf(
        plan({
          language: "Arabic",
          languageName: "Arabic",
          lessonLanguage: "Klingon",
        }),
      ),
    ).toBe("Arabic");
  });

  it("is English when the plan names none or something that is not a name", () => {
    expect(
      lessonLanguageOf(plan({ language: "", languageName: undefined })),
    ).toBe("English");
    expect(
      lessonLanguageOf(
        plan({ language: "x".repeat(200), languageName: undefined }),
      ),
    ).toBe("English");
  });
});
