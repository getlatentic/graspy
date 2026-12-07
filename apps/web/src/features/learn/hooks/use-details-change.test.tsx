// @vitest-environment jsdom
import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { LearnerDetails } from "@/lib/user-storage";

const saveDetails = vi.fn();
const detailsSaid = vi.fn();
let profile: Partial<LearnerDetails> | null = null;
let signedIn = false;
let device = "en";

vi.mock("@/features/onboarding/lib/details-save", () => ({ saveDetails }));
vi.mock("../lib/said-details", () => ({ detailsSaid }));
vi.mock("@/lib/user-storage", () => ({ getUserProfile: () => profile }));
vi.mock("@/lib/account/account-store", () => ({
  currentAccount: () => (signedIn ? { uid: "u" } : null),
}));
vi.mock("@/lib/locale-detector", () => ({
  detectLocale: () => ({ language: device, country: null }),
}));
vi.mock("@/lib/i18n-context", () => ({
  useI18n: () => ({ t: (key: string) => key }),
}));

const { useDetailsChange } = await import("./use-details-change");

const said = {
  type: "set_details" as const,
  className: "Grade 5",
  country: "Ghana",
  course: "",
};
const details = { country: "GH", gradeLevel: "Grade 5" };

const withSubjects = {
  subjects: [{ name: "Mathematics", slug: "mathematics" }],
};
const withNone = { subjects: [] };

function change(plan: { subjects: unknown[] } = withNone, spoken = said) {
  const onFailure = vi.fn();
  const applyCurriculum = vi.fn();
  const read = () => plan as never;
  const { result } = renderHook(() =>
    useDetailsChange({ read, applyCurriculum, onFailure }),
  );
  return { run: () => result.current(spoken), onFailure, applyCurriculum };
}

beforeEach(() => {
  signedIn = false;
  device = "en";
  saveDetails.mockReset();
  detailsSaid.mockReset();
  detailsSaid.mockResolvedValue({ details, voiceOnly: false });
  saveDetails.mockResolvedValue("kept");
});

describe("what the tutor is told to save of a learner's school", () => {
  it("fills in a class not yet kept, through the details path", async () => {
    profile = { country: "NG", gradeLevel: "" };
    const { run, onFailure } = change();

    await run();

    expect(saveDetails).toHaveBeenCalledWith(
      details,
      false,
      expect.any(Function),
    );
    expect(onFailure).not.toHaveBeenCalled();
  });

  it("never changes a class that is kept, whatever the model sent", async () => {
    profile = { country: "NG", gradeLevel: "JSS 2" };
    const { run, onFailure } = change();

    await run();

    expect(detailsSaid).not.toHaveBeenCalled();
    expect(saveDetails).not.toHaveBeenCalled();
    expect(onFailure).not.toHaveBeenCalled();
  });

  it("never fills in a learner who has subjects but no class, as an older profile may", async () => {
    profile = { country: "NG", gradeLevel: "" };
    const { run, onFailure } = change(withSubjects);

    await run();

    expect(detailsSaid).not.toHaveBeenCalled();
    expect(saveDetails).not.toHaveBeenCalled();
    expect(onFailure).not.toHaveBeenCalled();
  });

  it("says so when what the learner named is not in the catalogue, so the tutor can ask again", async () => {
    profile = { country: "NG", gradeLevel: "" };
    detailsSaid.mockResolvedValue(null);
    const { run, onFailure } = change();

    await run();

    expect(saveDetails).not.toHaveBeenCalled();
    expect(onFailure).toHaveBeenCalledWith("chat.detailsNotKept");
  });

  it("says so when saving fails", async () => {
    profile = { country: "NG", gradeLevel: "" };
    saveDetails.mockResolvedValue("failed");
    const { run, onFailure } = change();

    await run();

    expect(onFailure).toHaveBeenCalledWith("chat.detailsNotKept");
  });
});

describe("the language the About you form confirmed", () => {
  const plan = (own: string, asked?: string) => ({
    subjects: [],
    language: own,
    languageName: own,
    ...(asked ? { lessonLanguage: asked } : {}),
  });
  const confirmed = (language: string, languageCode: string) => ({
    ...said,
    language,
    languageCode,
  });

  async function kept(
    current: ReturnType<typeof plan>,
    spoken: ReturnType<typeof confirmed>,
  ) {
    profile = { country: "NG", gradeLevel: "", language: "en" };
    const { run, applyCurriculum } = change(current, spoken);
    await run();
    const saved = detailsSaid.mock.calls[0][3] as string | undefined;
    const onPlan = await saveDetails.mock.calls[0][2]({ planId: "p" });
    return { saved, applyCurriculum, onPlan };
  }

  it("is the plan's language for its course, and leaves the saved one alone when it is the language they asked for in the chat", async () => {
    const { saved, applyCurriculum } = await kept(
      plan("English", "Yoruba"),
      confirmed("Yoruba", "yo"),
    );

    expect(saved).toBeUndefined();
    expect(applyCurriculum).toHaveBeenCalledWith({
      planId: "p",
      lessonLanguage: "Yoruba",
    });
  });

  it("becomes the saved language, and the course's, when the learner changed it from the chat's", async () => {
    const { saved, applyCurriculum } = await kept(
      plan("English", "Yoruba"),
      confirmed("Hausa", "ha"),
    );

    expect(saved).toBe("ha");
    expect(applyCurriculum).toHaveBeenCalledWith({
      planId: "p",
      lessonLanguage: "Hausa",
    });
  });

  it("is left as the saved one of a signed-in learner without being saved again", async () => {
    signedIn = true;
    const { saved } = await kept(plan("Hausa"), confirmed("Hausa", "ha"));

    expect(saved).toBeUndefined();
  });

  it("becomes the saved one of a signed-in learner who changed it", async () => {
    signedIn = true;
    const { saved } = await kept(plan("Hausa"), confirmed("Igbo", "ig"));

    expect(saved).toBe("ig");
  });

  it("is left as the device's for a learner who is not signed in, as the course's alone", async () => {
    device = "yo";
    const { saved } = await kept(plan("English"), confirmed("Yoruba", "yo"));

    expect(saved).toBeUndefined();
  });

  it("becomes the saved one of a learner not signed in who changed it from the device's", async () => {
    device = "yo";
    const { saved } = await kept(plan("English"), confirmed("Hausa", "ha"));

    expect(saved).toBe("ha");
  });

  it("changes nothing of the language when the answer names none", async () => {
    const { saved, applyCurriculum } = await kept(
      plan("English"),
      said as never,
    );

    expect(saved).toBeUndefined();
    expect(applyCurriculum).toHaveBeenCalledWith({ planId: "p" });
  });
});
