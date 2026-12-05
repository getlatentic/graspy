// @vitest-environment jsdom
import { act, cleanup, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { TutorAction } from "@/lib/a2a/reply-data";
import type { ChatThread } from "@/lib/chat-db";
import { I18nContext } from "@/lib/i18n-context";
import { buildCurriculum } from "../lib/curriculum-accumulator";
import { usePlanChanges } from "./use-plan-changes";

const CURRICULUM = buildCurriculum({
  country: "NG",
  language: "en",
  gradeLevel: "SS 2",
  subjects: [{ name: "Mathematics", slug: "mathematics" }],
  topics: { mathematics: ["Quadratic Equations"] },
  nextSubjectSlug: "mathematics",
});
const ADD: TutorAction = {
  type: "add_paths",
  paths: [
    {
      subject: "Real analysis",
      goal: "Real analysis",
      slug: "real-analysis",
      steps: [{ title: "Limits", level: "SS 3" }],
    },
  ],
};
const THREAD = { id: "t1" } as ChatThread;

const wrapper = ({ children }: { children: ReactNode }) => (
  <MemoryRouter>
    <I18nContext.Provider
      value={
        {
          t: (key: string) => key,
        } as unknown as React.ContextType<typeof I18nContext>
      }
    >
      {children}
    </I18nContext.Provider>
  </MemoryRouter>
);

afterEach(cleanup);

describe("a plan change the tutor's answer asks for", () => {
  it("is carried out only once its note is in the chat", async () => {
    let stored!: () => void;
    const writing = new Promise<void>((resolve) => (stored = resolve));
    const addMessage = vi.fn(async () => {
      await writing;
      return {} as never;
    });
    const { result } = renderHook(
      () =>
        usePlanChanges({
          addMessage,
          curriculum: CURRICULUM,
          applyCurriculum: vi.fn().mockResolvedValue(undefined),
          regenerate: vi.fn().mockResolvedValue(undefined),
        }),
      { wrapper },
    );
    let carried = false;

    const carrying = result.current
      .carryOut([ADD], THREAD)
      .then(() => (carried = true));
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 10));
    });

    expect(addMessage).toHaveBeenCalledOnce();
    expect(carried).toBe(false);

    await act(async () => {
      stored();
      await carrying;
    });
    expect(carried).toBe(true);
  });
});
