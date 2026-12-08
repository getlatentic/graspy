// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LearnerApp } from "@/test/learner-app";
import { loadedPlan } from "@/test/learner";
import type { DetailsSchema } from "../schemas/onboarding-schema";
import OnboardingPage from "./onboarding";

// A plan that stopped before it was kept, back on the form.
vi.mock("../hooks/use-plan-setup", () => ({
  usePlanSetup: () => ({
    phase: "form",
    error: "stopped",
    busy: false,
    start: () => Promise.resolve(),
  }),
}));
vi.mock("../hooks/use-subject-choices", () => ({
  useSubjectChoices: () => ({ available: [], loading: false, error: null }),
}));
// The fields themselves are not what is tested.
vi.mock("../components/steps/profile-step", () => ({ default: () => null }));
vi.mock("../components/steps/subjects-step", () => ({ default: () => null }));

// As chosen from the catalogue, which says whether the class learns by voice alone.
const inClass = (level: string, voiceOnly: boolean): DetailsSchema => ({
  country: "NG",
  language: "en",
  system: "NG",
  level,
  school: { names: { en: level }, descriptor: level, voiceOnly },
  course: "",
});

/** The form a learner changing their details comes back to. */
function replanning(details: DetailsSchema) {
  render(
    <LearnerApp
      plan={loadedPlan()}
      at={{ pathname: "/app/onboarding", state: { replan: details } }}
    >
      <OnboardingPage />
    </LearnerApp>,
  );
}

afterEach(cleanup);

describe("Onboarding after a plan stopped", () => {
  it("tells a class that learns by voice alone its plan was not kept, and offers to try again", () => {
    replanning(inClass("nursery-2", true));

    expect(screen.getByRole("alert").textContent).toBe(
      "onboarding.generating.failed",
    );
    expect(screen.getByText("onboarding.generating.tryAgain")).toBeTruthy();
  });

  it("says nothing on the last step of a class that chooses subjects", () => {
    replanning(inClass("primary-2", false));

    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("A new plan for changed details", () => {
  const graduate = (course: string): DetailsSchema => ({
    ...inClass("graduate", false),
    system: "",
    school: null,
    course,
  });

  it("opens on the details for a level after school with no course, to add what they study", () => {
    replanning(graduate(""));

    expect(screen.getByText("onboarding.next")).toBeTruthy();
  });

  it("opens on the subjects for a level after school with its course", () => {
    replanning(graduate("Law"));

    expect(screen.getByText("onboarding.start")).toBeTruthy();
  });
});

describe("Onboarding's ground", () => {
  it("is the form straight on the gradient: no picture, no card, the light palette pinned", () => {
    replanning(inClass("primary-2", false));
    const heading = screen.getByRole("heading", { level: 1 });
    const root = document.querySelector(".art-ground");
    expect(root?.classList.contains("theme-light")).toBe(true);
    expect(
      [...document.querySelectorAll("img")].map((img) =>
        img.getAttribute("src"),
      ),
    ).toEqual(["/brand/graspy-lockup-v1.svg"]);
    for (
      let box: Element | null = heading;
      box && box !== root;
      box = box.parentElement
    ) {
      expect(box.className).not.toMatch(/\b(bg-surface|shadow|rounded-sheet)/);
    }
  });
});
