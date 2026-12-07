import { describe, expect, it } from "vitest";
import type { CurriculumData } from "@/lib/curriculum-record";
import { scopeContext } from "./tutor-context";

const curriculum: CurriculumData = {
  id: "c1",
  planId: "plan-1",
  country: "NG",
  countryName: "Nigeria",
  language: "yo",
  languageName: "Yoruba",
  gradeLevel: "JSS 1",
  subjects: [{ name: "Mathematics", slug: "mathematics" }],
  topics: { mathematics: ["Number Systems", "Fractions"] },
  createdAt: 0,
  updatedAt: 0,
};

const topicScope = {
  kind: "topic",
  planId: "plan-1",
  subjectSlug: "mathematics",
  topic: "Fractions",
} as const;

describe("scopeContext", () => {
  it("sends the country's code, which finds its classes, and no subjects for a plan with none", () => {
    const starting = {
      ...curriculum,
      countryCode: "NG",
      subjects: [],
      topics: {},
    };

    const sent = scopeContext(starting, { kind: "general", planId: "plan-1" });

    expect(sent).toMatchObject({
      countryCode: "NG",
      planId: "plan-1",
      emptyPlan: true,
    });
    expect(sent.subjects).toBeUndefined();
  });

  it("sends the language the form starts on: the one asked for in the chat, else the plan's saved one for a signed-in learner, else the device's", () => {
    const general = { kind: "general", planId: "plan-1" } as const;
    const asked = { ...curriculum, lessonLanguage: "Hausa" };

    expect(scopeContext(asked, general).formLanguage).toBe("Hausa");
    expect(scopeContext(curriculum, general).formLanguage).toBe("English");
  });

  it("sends the language the learner asked for in place of the plan's own", () => {
    const general = { kind: "general", planId: "plan-1" } as const;
    const asked = { ...curriculum, lessonLanguage: "Hausa" };

    expect(scopeContext(asked, general).language).toBe("Hausa");
    expect(scopeContext(curriculum, general).language).toBe("Yoruba");
    expect(scopeContext(asked, general).planLanguage).toBe("Yoruba");
  });

  it("says a plan is empty only when it has no subjects", () => {
    const sent = scopeContext(curriculum, {
      kind: "general",
      planId: "plan-1",
    });

    expect(sent.emptyPlan).toBeUndefined();
  });

  it.each([
    ["ng", "NG"],
    [" gh ", "GH"],
    ["NGA", undefined],
    ["N1", undefined],
    ["", undefined],
  ])("sends the country code %j as %j", (code, sent) => {
    const context = scopeContext(
      { ...curriculum, countryCode: code },
      { kind: "general", planId: "plan-1" },
    );

    expect(context.countryCode).toBe(sent);
  });

  it("names the learner's place, subjects and the conversation's topic", () => {
    expect(scopeContext(curriculum, topicScope)).toEqual({
      country: "Nigeria",
      language: "Yoruba",
      planLanguage: "Yoruba",
      formLanguage: "English",
      gradeLevel: "JSS 1",
      planId: "plan-1",
      subject: "Mathematics",
      subjectSlug: "mathematics",
      topic: "Fractions",
      topics: ["Number Systems", "Fractions"],
      subjects: [{ name: "Mathematics", slug: "mathematics" }],
    });
  });

  it("sends the language of a plan that has only a code as it is, and keeps the country code", () => {
    const { countryName: _c, languageName: _l, ...plain } = curriculum;
    const context = scopeContext(plain, topicScope);
    expect([context.country, context.language]).toEqual(["NG", "yo"]);
  });

  it.each([["Spanish"], ["Arabic"]])(
    "sends the language of a plan in %s as it is, as before a language could be asked for",
    (language) => {
      const own = { ...curriculum, language, languageName: language };

      expect(scopeContext(own, topicScope).language).toBe(language);
      expect(
        scopeContext({ ...own, lessonLanguage: "Yoruba" }, topicScope).language,
      ).toBe("Yoruba");
    },
  );

  it("sends a subject without a topic, and neither for a general chat", () => {
    const subject = scopeContext(curriculum, {
      kind: "subject",
      planId: "plan-1",
      subjectSlug: "mathematics",
    });
    expect(subject).toMatchObject({ subject: "Mathematics" });
    expect(subject.topic).toBeUndefined();

    const general = scopeContext(curriculum, {
      kind: "general",
      planId: "plan-1",
    });
    expect(general.subject).toBeUndefined();
    expect(general.topics).toBeUndefined();
    expect(general.subjects).toHaveLength(1);
  });

  it("works before any plan exists", () => {
    expect(scopeContext(null, { kind: "earlier" })).toEqual({});
  });
});
