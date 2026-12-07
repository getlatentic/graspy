import { describe, expect, it } from "vitest";
import type { CurriculumData } from "./curriculum-record";
import { formLanguageOf, replacesSavedLanguage } from "./form-language";

const plan = (update: Partial<CurriculumData> = {}): CurriculumData => ({
  id: "current",
  planId: "plan-1",
  country: "Nigeria",
  language: "Hausa",
  languageName: "Hausa",
  gradeLevel: "SS 3",
  subjects: [],
  createdAt: 1,
  updatedAt: 1,
  ...update,
});

describe("the language the About you form starts on", () => {
  it("is the one asked for in the chat before any other", () => {
    expect(
      formLanguageOf({
        plan: plan({ lessonLanguage: "Yoruba" }),
        signedIn: true,
        deviceLanguage: "es",
      }),
    ).toBe("Yoruba");
    expect(
      formLanguageOf({
        plan: plan({ lessonLanguage: "Yoruba" }),
        signedIn: false,
        deviceLanguage: "es",
      }),
    ).toBe("Yoruba");
  });

  it("is the saved one of a signed-in learner who asked for none, before the device's", () => {
    expect(
      formLanguageOf({ plan: plan(), signedIn: true, deviceLanguage: "es" }),
    ).toBe("Hausa");
  });

  it("is the device's for a learner who is not signed in, whatever the plan holds", () => {
    expect(
      formLanguageOf({ plan: plan(), signedIn: false, deviceLanguage: "yo" }),
    ).toBe("Yoruba");
  });

  it("is the device's when a signed-in learner has saved none", () => {
    expect(
      formLanguageOf({
        plan: plan({ language: "", languageName: undefined }),
        signedIn: true,
        deviceLanguage: "yo",
      }),
    ).toBe("Yoruba");
  });

  it("lets a device language that lessons cannot be asked in pass through", () => {
    expect(
      formLanguageOf({ plan: null, signedIn: false, deviceLanguage: "es" }),
    ).toBe("Spanish");
  });

  it("is English only when the device has no locale", () => {
    expect(
      formLanguageOf({ plan: null, signedIn: false, deviceLanguage: "" }),
    ).toBe("English");
  });

  it("is the plan's own language when the learner asked for it back", () => {
    expect(
      formLanguageOf({
        plan: plan({
          language: "Spanish",
          languageName: "Spanish",
          lessonLanguage: "es",
        }),
        signedIn: false,
        deviceLanguage: "en",
      }),
    ).toBe("Spanish");
  });
});

describe("a language the learner confirmed on the form", () => {
  it("becomes their saved one when they changed it", () => {
    expect(replacesSavedLanguage("Hausa", "English")).toBe(true);
  });

  it("stays the course's alone when it is left as the chat or the device gave it", () => {
    expect(replacesSavedLanguage("Yoruba", "Yoruba")).toBe(false);
    expect(replacesSavedLanguage("yo", "Yorùbá")).toBe(false);
  });

  it("becomes their saved one when lessons cannot be asked in it, which a plan holds only as its own", () => {
    expect(replacesSavedLanguage("Spanish", "Spanish")).toBe(true);
  });
});
