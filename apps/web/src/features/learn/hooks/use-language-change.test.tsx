// @vitest-environment jsdom
import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { CurriculumData } from "@/lib/curriculum-record";

vi.mock("@/lib/i18n-context", () => ({
  useI18n: () => ({ t: (key: string) => key }),
}));

const { useLanguageChange } = await import("./use-language-change");

const said = {
  type: "set_language" as const,
  language: "Yoruba",
  languageCode: "yo",
};

const plan = {
  planId: "plan-1",
  language: "English",
  languageName: "English",
  languageCode: "en",
  subjects: [],
} as unknown as CurriculumData;

function change(read: () => CurriculumData | null = () => plan) {
  const onFailure = vi.fn();
  const applyCurriculum = vi.fn().mockResolvedValue(undefined);
  const { result } = renderHook(() =>
    useLanguageChange({ read, applyCurriculum, onFailure }),
  );
  return { run: () => result.current(said), onFailure, applyCurriculum };
}

describe("the language the learner asks the tutor for", () => {
  it("is kept on the plan as the language of its lessons, leaving the plan's own language alone", async () => {
    const { run, applyCurriculum, onFailure } = change();

    await run();

    expect(applyCurriculum).toHaveBeenCalledWith({
      ...plan,
      lessonLanguage: "Yoruba",
    });
    const kept = applyCurriculum.mock.calls[0][0];
    expect(kept.language).toBe("English");
    expect(kept.languageCode).toBe("en");
    expect(onFailure).not.toHaveBeenCalled();
  });

  it("leaves the learner's saved profile as it is, since the saved language changes only on the You page", async () => {
    const profile = JSON.stringify({ id: "u", language: "en", country: "NG" });
    localStorage.setItem("graspy_user_profile", profile);
    const { run } = change();

    await run();

    expect(localStorage.getItem("graspy_user_profile")).toBe(profile);
  });

  it("tells the learner when there is no plan to keep it on", async () => {
    const { run, applyCurriculum, onFailure } = change(() => null);

    await run();

    expect(applyCurriculum).not.toHaveBeenCalled();
    expect(onFailure).toHaveBeenCalledWith("chat.languageNotKept");
  });

  it("tells the learner when the plan was not saved", async () => {
    const { run, applyCurriculum, onFailure } = change();
    applyCurriculum.mockRejectedValue(new Error("storage full"));

    await run();

    expect(onFailure).toHaveBeenCalledWith("chat.languageNotKept");
  });
});
