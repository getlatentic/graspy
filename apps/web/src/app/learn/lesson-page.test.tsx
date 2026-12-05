// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {
  MemoryRouter,
  Route,
  Routes,
  useLocation,
  useNavigationType,
} from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { I18nContext } from "@/lib/i18n-context";

const mocks = vi.hoisted(() => ({
  useLessonCard: vi.fn(),
  topic: {
    slug: "real-analysis",
    subject: { name: "Real analysis", slug: "real-analysis" },
    subjectName: "Real analysis",
    target: { topic: "Sequences" },
    next: null,
  },
}));
vi.mock("@/features/learn/hooks/use-lesson-topic", () => ({
  useLessonTopic: () => mocks.topic,
}));
vi.mock("@/features/learn/hooks/use-lesson-card", () => ({
  useLessonCard: mocks.useLessonCard,
}));
vi.mock("@/features/learn/learner-context", () => ({
  usePlan: () => ({ isLoaded: true }),
  useProgress: () => ({}),
}));
vi.mock("@/features/learn/ui-apps/app-frame", () => ({ AppFrame: () => null }));

const { default: LessonPage } = await import("./lesson-page");

function Where() {
  const { pathname, state } = useLocation();
  const how = useNavigationType();
  return (
    <p data-testid="where">{`${how} ${pathname} ${JSON.stringify(state)}`}</p>
  );
}

function open(state?: unknown, from?: string) {
  mocks.useLessonCard.mockReturnValue({
    key: "k",
    card: null,
    failure: null,
    retry: vi.fn(),
  });
  render(
    <I18nContext.Provider
      value={
        {
          t: (key: string, values?: Record<string, string>) =>
            values?.subject ? `${key} ${values.subject}` : key,
        } as unknown as React.ContextType<typeof I18nContext>
      }
    >
      <MemoryRouter
        initialIndex={from ? 1 : 0}
        initialEntries={[
          ...(from ? [from] : []),
          { pathname: "/app/learn/real-analysis/lesson/1", state },
        ]}
      >
        <Routes>
          <Route
            path="/app/learn/:subject/lesson/:topicIndex"
            element={<LessonPage />}
          />
          <Route path="*" element={<Where />} />
        </Routes>
      </MemoryRouter>
    </I18nContext.Provider>,
  );
}

afterEach(() => {
  cleanup();
  mocks.useLessonCard.mockReset();
});

describe("a lesson opened from a card in the chat", () => {
  it("has one way back, to that chat, and not the subject", () => {
    open({ backToChat: "/try", lessonId: "lesson-9" });

    expect(screen.getAllByRole("button")).toHaveLength(1);
    expect(
      screen.getByRole("button", { name: "lesson.backToChat" }),
    ).toBeTruthy();
    expect(screen.queryByRole("button", { name: /lesson.backTo / })).toBeNull();
  });

  it("goes back to the chat as the browser's Back does, leaving no extra entry", async () => {
    open({ backToChat: "/try" }, "/try");

    await userEvent.click(
      screen.getByRole("button", { name: "lesson.backToChat" }),
    );

    expect(screen.getByTestId("where").textContent).toMatch(/^POP \/try /);
  });

  it("goes to the chat by its address when the page was opened directly", async () => {
    open({ backToChat: "/try" });

    await userEvent.click(
      screen.getByRole("button", { name: "lesson.backToChat" }),
    );

    expect(screen.getByTestId("where").textContent).toMatch(/^PUSH \/try /);
  });

  it("opens the lesson the chat made", () => {
    open({ backToChat: "/try", lessonId: "lesson-9" });

    expect(mocks.useLessonCard).toHaveBeenCalledWith(
      mocks.topic.target,
      "lesson-9",
    );
  });

  it("has one way back, to the subject, for a lesson opened any other way", async () => {
    open();

    expect(screen.getAllByRole("button")).toHaveLength(1);
    expect(
      screen.queryByRole("button", { name: "lesson.backToChat" }),
    ).toBeNull();
    expect(mocks.useLessonCard).toHaveBeenCalledWith(
      mocks.topic.target,
      undefined,
    );

    await userEvent.click(
      screen.getByRole("button", { name: "lesson.backTo Real analysis" }),
    );

    expect(screen.getByTestId("where").textContent).toMatch(
      /^PUSH \/app\/learn\/real-analysis /,
    );
  });

  it("does not go to a place outside the app", () => {
    open({ backToChat: "https://evil.example" });

    expect(
      screen.queryByRole("button", { name: "lesson.backToChat" }),
    ).toBeNull();
    expect(
      screen.getByRole("button", { name: "lesson.backTo Real analysis" }),
    ).toBeTruthy();
  });
});
