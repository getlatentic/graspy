// @vitest-environment jsdom
import { renderHook, waitFor } from "@testing-library/react";
import { IDBFactory, IDBKeyRange } from "fake-indexeddb";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { CurriculumData } from "@/lib/curriculum-record";

// The About you form's language, through the real path an answer takes: the details the words
// make, the profile and plan they are saved on, and the interface that follows the profile. Only
// the server and the catalogue are stood in for.

const said = (language: object = {}) => ({
  type: "set_details" as const,
  className: "",
  country: "Nigeria",
  countryCode: "NG",
  course: "",
  ...language,
});
const YORUBA_UNCHANGED = {
  language: "Yoruba",
  languageCode: "yo",
  languageChanged: false,
};
const HAUSA_CHANGED = {
  language: "Hausa",
  languageCode: "ha",
  languageChanged: true,
};

async function device() {
  vi.resetModules();
  vi.doMock("@/lib/shared-plan-api", () => ({
    accountPlan: vi.fn(),
    sendPlan: vi.fn(),
    joinPlan: vi.fn(),
  }));
  vi.doMock("@/lib/plan-level", () => ({
    withRecoveredLevel: async (plan: CurriculumData) => plan,
  }));
  const [{ I18nProvider }, hook, db, storage] = await Promise.all([
    import("@/lib/i18n-provider"),
    import("./use-details-change"),
    import("@/lib/curriculum-db"),
    import("@/lib/user-storage"),
  ]);
  return { I18nProvider, ...hook, db, storage };
}

/** A learner with no class yet, as the form is shown to: their saved language is English. */
async function learner(plan: Partial<CurriculumData> = {}) {
  const world = await device();
  world.storage.saveUserProfile({
    country: "NG",
    language: "en",
    gradeLevel: "",
    onboardingCompleted: true,
  });
  await world.db.saveCurriculum({
    country: "Nigeria",
    language: "English",
    languageName: "English",
    languageCode: "en",
    gradeLevel: "",
    subjects: [],
    topics: {},
    ...plan,
  });
  return world;
}

async function answer(
  world: Awaited<ReturnType<typeof device>>,
  action: ReturnType<typeof said>,
  plan: CurriculumData,
) {
  const applyCurriculum = vi.fn().mockResolvedValue(undefined);
  const wrapper = ({ children }: { children: ReactNode }) => (
    <world.I18nProvider>{children}</world.I18nProvider>
  );
  const { result } = renderHook(
    () =>
      world.useDetailsChange({
        read: () => plan,
        applyCurriculum,
        onFailure: vi.fn(),
      }),
    { wrapper },
  );
  await waitFor(() => expect(result.current).not.toBeNull());
  await result.current(action);
  const kept = applyCurriculum.mock.calls[0]?.[0] as CurriculumData | undefined;
  return { applyCurriculum, kept };
}

beforeEach(() => {
  localStorage.clear();
  document.cookie = "graspy_locale=; max-age=0";
  vi.stubGlobal("indexedDB", new IDBFactory());
  vi.stubGlobal("IDBKeyRange", IDBKeyRange);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.doUnmock("@/lib/shared-plan-api");
  vi.doUnmock("@/lib/plan-level");
});

describe("the language the learner left alone on the form", () => {
  it("is the language of the plan's course and never the saved language", async () => {
    const world = await learner();
    const plan = (await world.db.getCurriculum())!;

    const { kept } = await answer(world, said(YORUBA_UNCHANGED), plan);

    expect(kept?.lessonLanguage).toBe("Yoruba");
    expect(kept?.language).toBe("English");
    expect(world.storage.getUserProfile()?.language).toBe("en");
  });

  it("leaves the interface as it was, whatever the plan or the device held while the form was open", async () => {
    const world = await learner();
    const plan = (await world.db.getCurriculum())!;
    // The plan the account holds arrived after the form was shown, in another language than the
    // device's: the answer is read from the card, so nothing is worked out again.
    const synced = { ...plan, language: "Hausa", languageName: "Hausa" };

    await answer(world, said(YORUBA_UNCHANGED), synced);

    expect(world.storage.getUserProfile()?.language).toBe("en");
    expect(document.documentElement.lang).not.toBe("yo");
  });

  it("is also left alone for a learner with no plan to hold the course's language", async () => {
    const world = await device();
    world.storage.saveUserProfile({
      country: "NG",
      language: "en",
      gradeLevel: "",
      onboardingCompleted: true,
    });
    const plan = { subjects: [] } as unknown as CurriculumData;

    const { kept } = await answer(world, said(YORUBA_UNCHANGED), plan);

    expect(kept).toBeUndefined();
    expect(world.storage.getUserProfile()?.language).toBe("en");
  });
});

describe("the language the learner changed on the form", () => {
  it("becomes the saved language and the plan's own, and the course's", async () => {
    const world = await learner();
    const plan = (await world.db.getCurriculum())!;

    const { kept } = await answer(world, said(HAUSA_CHANGED), plan);

    expect(world.storage.getUserProfile()?.language).toBe("ha");
    expect(kept).toMatchObject({
      language: "Hausa",
      languageCode: "ha",
      lessonLanguage: "Hausa",
    });
  });

  it("makes the interface follow the saved language, where the app has its words", async () => {
    const world = await learner();
    const plan = (await world.db.getCurriculum())!;

    await answer(
      world,
      said({ language: "Yoruba", languageCode: "yo", languageChanged: true }),
      plan,
    );

    expect(world.storage.getUserProfile()?.language).toBe("yo");
    await waitFor(() => expect(document.documentElement.lang).toBe("yo"));
  });

  it("never makes a language the app has no locale for the saved one or the interface's", async () => {
    const world = await learner();
    const plan = (await world.db.getCurriculum())!;

    const { kept } = await answer(
      world,
      said({
        language: "Polish",
        languageCode: "polish",
        languageChanged: true,
      }),
      plan,
    );

    expect(world.storage.getUserProfile()?.language).toBe("en");
    expect(document.documentElement.lang).not.toBe("polish");
    expect(kept?.lessonLanguage).toBe("Polish");
  });
});

describe("an answer that names no language", () => {
  it("changes none of the plan's or the profile's", async () => {
    const world = await learner();
    const plan = (await world.db.getCurriculum())!;

    const { kept } = await answer(world, said(), plan);

    expect(kept?.lessonLanguage).toBeUndefined();
    expect(world.storage.getUserProfile()?.language).toBe("en");
  });
});
