// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { setAccount } from "@/lib/account/account-store";
import type { ChatMessage } from "@/lib/chat-db";
import { I18nContext } from "@/lib/i18n-context";
import { signedInAs } from "@/test/account-session";
import en from "@/locales/en.json";
import { AppNote } from "./app-note";

vi.mock("@/lib/env", async (original) => ({
  ...(await original<typeof import("@/lib/env")>()),
  FIREBASE_CONFIG: { apiKey: "key" },
}));

const note = (metadata?: ChatMessage["metadata"]): ChatMessage => ({
  id: "n1",
  threadId: "t",
  type: "complete",
  content: "Added the path “Artificial Intelligence” to your plan.",
  timestamp: 1,
  sender: "ai",
  metadata,
});

function shown(message: ChatMessage) {
  const t = (key: string) =>
    key
      .split(".")
      .reduce<unknown>((value, part) => (value as never)?.[part], en) as string;
  return render(
    <MemoryRouter>
      <I18nContext.Provider
        value={{ t } as unknown as React.ContextType<typeof I18nContext>}
      >
        <AppNote message={message} />
      </I18nContext.Provider>
    </MemoryRouter>,
  );
}

beforeEach(() => setAccount(null));
afterEach(cleanup);

describe("the note the app leaves in the chat", () => {
  it("is one quiet line in the tutor's column, with no fill and no centring", () => {
    const { container } = shown(note());

    const line = screen.getByText(/Added the path/).closest("p");
    expect(line?.className).not.toMatch(/\bbg-|rounded-full|text-center/);
    expect(container.firstElementChild?.className).toMatch(/items-start/);
    expect(container.firstElementChild?.className).not.toMatch(/items-center/);
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("has a link to where the change shows only when the change has one, and it is the one filled action", () => {
    shown(
      note({
        link: { label: "Open Sequences", to: "/app/learn/analysis/lesson/0" },
        signInOffer: "keep",
      }),
    );

    const open = screen.getByRole("link", { name: /Open Sequences/ });
    expect(open.getAttribute("href")).toBe("/app/learn/analysis/lesson/0");
    expect(open.className).toMatch(/\bbg-accent\b/);
    const filled = screen
      .getAllByRole("link")
      .filter((link) => /\bbg-accent\b/.test(link.className));
    expect(filled).toEqual([open]);
  });

  it("offers a visitor sign-in as a plain link after the note, not a second button", () => {
    shown(note({ signInOffer: "keep" }));

    const offer = screen.getByText(/Sign in to keep this/).closest("p");
    const signIn = screen.getByRole("link", { name: "Sign in" });
    expect(offer?.contains(signIn)).toBe(true);
    expect(signIn.className).not.toMatch(/\bbg-/);
    expect(
      screen.getByText(/Added the path/).compareDocumentPosition(signIn) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });

  it("offers nothing to a signed-in learner", () => {
    signedInAs({ id: "ada000000001", name: "Ada" });
    shown(note({ signInOffer: "keep" }));

    expect(screen.queryByText(/Sign in to keep this/)).toBeNull();
    expect(screen.queryByRole("link", { name: "Sign in" })).toBeNull();
  });
});
