// @vitest-environment jsdom
import { lessonLanguageOf } from "@/lib/lesson-language";
import { describe, expect, it } from "vitest";
import type { CurriculumData } from "@/lib/curriculum-record";
import type { UserProfile } from "@/lib/user-storage";
import {
  curriculumRequest,
  planWanted,
  rebuildRequest,
} from "./curriculum-request";

const plan = (subjects: CurriculumData["subjects"]): CurriculumData => ({
  id: "current",
  planId: "plan-1",
  country: "Nigeria",
  language: "English",
  gradeLevel: "",
  subjects,
  createdAt: 1,
  updatedAt: 1,
});

const MATHS = [{ name: "Mathematics", slug: "mathematics" }];

describe("planWanted", () => {
  it("makes a plan once the server says the class learns by slides and voice", () => {
    expect(planWanted(null, false)).toBe(true);
    expect(planWanted(plan([]), false)).toBe(true);
  });

  it("makes none once there are subjects", () => {
    expect(planWanted(plan(MATHS), false)).toBe(false);
  });

  it("makes none for a class the server says learns by voice alone", () => {
    expect(planWanted(plan([]), true)).toBe(false);
  });

  it("makes none before the server has said: it could replace a voice-only plan", () => {
    expect(planWanted(plan([]), null)).toBe(false);
    expect(planWanted(null, null)).toBe(false);
  });
});

const PROFILE = {
  country: "Nigeria",
  language: "en",
  gradeLevel: "SS 3",
  system: "ng",
  level: "ss-3",
  preferredSubjects: ["Mathematics"],
} as UserProfile;

describe("curriculumRequest", () => {
  it("names the profile's language in English, as the server reads it, not by its code", () => {
    expect(curriculumRequest(PROFILE).language).toBe("English");
    expect(curriculumRequest({ ...PROFILE, language: "yo" }).language).toBe(
      "Yoruba",
    );
  });

  it("writes in the language the learner asked the tutor for when one is given", () => {
    expect(curriculumRequest(PROFILE, ["Physics"], "Yoruba").language).toBe(
      "Yoruba",
    );
  });
});

describe("a profile in a language lessons cannot be asked in", () => {
  it.each([
    ["es", "Spanish"],
    ["ar", "Arabic"],
  ])("writes topics and the plan's lessons alike in %s", (code, name) => {
    const profile = { ...PROFILE, language: code };
    localStorage.setItem("graspy_user_profile", JSON.stringify(profile));
    const own = {
      ...plan([{ name: "Physics", slug: "physics" }]),
      language: name,
      languageName: name,
    };

    expect(curriculumRequest(profile).language).toBe(name);
    expect(rebuildRequest(own)?.language).toBe(name);
    expect(lessonLanguageOf(own)).toBe(name);
  });
});

describe("rebuildRequest", () => {
  it("follows the plan's lesson language, not the profile's", () => {
    localStorage.setItem("graspy_user_profile", JSON.stringify(PROFILE));
    const asked = {
      ...plan([{ name: "Physics", slug: "physics" }]),
      lessonLanguage: "Yoruba",
    };

    expect(rebuildRequest(asked)?.language).toBe("Yoruba");
    expect(
      rebuildRequest(plan([{ name: "Physics", slug: "physics" }]))?.language,
    ).toBe("English");
  });
});
