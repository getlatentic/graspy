// @vitest-environment jsdom
import type { ReactNode } from "react";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { setAccount } from "@/lib/account/account-store";
import type { ThreadScope } from "@/lib/chat-db";
import { I18nContext } from "@/lib/i18n-context";
import { signedInAs } from "@/test/account-session";
import en from "@/locales/en.json";
import { ChatContextBar } from "./chat-context-bar";

vi.mock("@/lib/env", async (original) => ({
  ...(await original<typeof import("@/lib/env")>()),
  FIREBASE_CONFIG: { apiKey: "key" },
}));
const learner = vi.hoisted(() => ({
  threads: [] as { scope: unknown }[],
  threadsLoaded: true,
}));
vi.mock("../learner-context", () => ({
  usePlan: () => ({ curriculum: null, nextSubject: null }),
  useChat: () => ({
    threads: learner.threads,
    threadsLoaded: learner.threadsLoaded,
  }),
}));
vi.mock("@/features/learn/components/chat-directory", () => ({
  ChatDirectory: () => null,
}));

const t = (key: string) =>
  key
    .split(".")
    .reduce<unknown>((value, part) => (value as never)?.[part], en) as string;

const GENERAL: ThreadScope = { kind: "general", planId: "plan-1" };

const EARLIER_CHAT = { scope: { kind: "earlier", planId: "plan-1" } };

function bar(
  path: string,
  changeable: boolean,
  welcoming = false,
  trailing: ReactNode = <button>Hide</button>,
) {
  return render(
    <I18nContext.Provider
      value={{ t, locale: "en", setLocale: () => {} } as never}
    >
      <MemoryRouter initialEntries={[path]}>
        <ChatContextBar
          scope={GENERAL}
          changeable={changeable}
          welcoming={welcoming}
          trailing={trailing}
        />
      </MemoryRouter>
    </I18nContext.Provider>,
  );
}

beforeEach(() => {
  learner.threads = [];
  learner.threadsLoaded = true;
  window.sessionStorage.clear();
  setAccount(null);
});
afterEach(cleanup);

describe("the chat's header", () => {
  it.each([true, false])(
    "has no sign-in link, for a visitor either (changeable: %s)",
    (changeable) => {
      bar("/app/learn/ask/general", changeable);

      expect(screen.queryByRole("link", { name: "Sign in" })).toBeNull();
    },
  );

  it("offers Change when there is another conversation to open", () => {
    learner.threads = [EARLIER_CHAT];

    bar("/app/learn/ask/general", true);

    expect(screen.getByRole("button", { name: "Change" })).toBeTruthy();
  });

  it("has no Change when there is nowhere to switch to", () => {
    bar("/app/learn/ask/general", true);

    expect(screen.queryByRole("button", { name: "Change" })).toBeNull();
  });

  it("is not there for the general chat while its threads are loading", () => {
    learner.threads = [EARLIER_CHAT];
    learner.threadsLoaded = false;

    const { container } = bar("/app/learn/ask/general", true, false, null);

    expect(container.firstChild).toBeNull();
  });

  it("stays for the general chat with nowhere to switch to when a control sits beside it", () => {
    bar("/app/learn/ask/general", true);

    expect(screen.getByRole("button", { name: "Hide" })).toBeTruthy();
    expect(screen.getByText(t("ask.anything"))).toBeTruthy();
  });

  it("is not there at all for the general chat with nowhere to switch to and nothing beside it", () => {
    const { container } = bar("/app/learn/ask/general", true, false, null);

    expect(container.firstChild).toBeNull();
  });

  it("stays for the general chat when another conversation can be opened", () => {
    learner.threads = [EARLIER_CHAT];

    const { container } = bar("/app/learn/ask/general", true, false, null);

    expect(container.firstChild).not.toBeNull();
  });

  it("names the general chat once a message exists", () => {
    bar("/app/learn/ask/general", true);

    expect(screen.getByText(t("ask.anything"))).toBeTruthy();
  });

  it("leaves the general chat's name to the welcome while nothing has been said, with Change still there", () => {
    learner.threads = [EARLIER_CHAT];

    bar("/app/learn/ask/general", true, true);

    expect(screen.queryByText(t("ask.anything"))).toBeNull();
    expect(screen.getByRole("button", { name: "Change" })).toBeTruthy();
  });

  it("keeps a topic's name while nothing has been said", () => {
    render(
      <I18nContext.Provider
        value={{ t, locale: "en", setLocale: () => {} } as never}
      >
        <MemoryRouter>
          <ChatContextBar
            scope={{
              kind: "topic",
              planId: "plan-1",
              subjectSlug: "mathematics",
              topic: "Fractions",
            }}
            changeable
            welcoming
          />
        </MemoryRouter>
      </I18nContext.Provider>,
    );

    expect(screen.getByText("Fractions")).toBeTruthy();
  });

  it("has none for a signed-in learner", () => {
    signedInAs({ id: "ada000000001", name: "Ada" });

    bar("/app/learn/ask/general", true);

    expect(screen.queryByRole("link", { name: "Sign in" })).toBeNull();
  });
});
