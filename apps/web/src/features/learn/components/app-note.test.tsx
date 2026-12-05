// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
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
  it("is the line saying what changed, and nothing to press when nothing more was offered", () => {
    shown(note());

    expect(screen.getByText(/Added the path/)).toBeTruthy();
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("has a link to where the change shows only when the change has one", () => {
    shown(
      note({
        link: { label: "Open Sequences", to: "/app/learn/analysis/lesson/0" },
      }),
    );

    expect(
      screen.getByRole("link", { name: /Open Sequences/ }).getAttribute("href"),
    ).toBe("/app/learn/analysis/lesson/0");
  });

  it("offers a visitor sign-in inside the line that says why, after the note, as the only link", () => {
    shown(note({ signInOffer: "keep" }));

    const offer = screen.getByText(/Sign in to keep this/).closest("p")!;
    const signIn = screen.getByRole("link", { name: "Sign in" });
    expect(within(offer).getByRole("link", { name: "Sign in" })).toBe(signIn);
    expect(screen.getAllByRole("link")).toEqual([signIn]);
    expect(
      screen.getByText(/Added the path/).compareDocumentPosition(signIn) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });

  it("keeps the link to the change and the sign-in link apart, in that order", () => {
    shown(
      note({
        link: { label: "Open Sequences", to: "/app/learn/analysis/lesson/0" },
        signInOffer: "keep",
      }),
    );

    const [open, signIn] = screen.getAllByRole("link");
    expect(open.textContent).toMatch(/Open Sequences/);
    expect(signIn.textContent).toBe("Sign in");
  });

  it("offers nothing to a signed-in learner", () => {
    signedInAs({ id: "ada000000001", name: "Ada" });
    shown(note({ signInOffer: "keep" }));

    expect(screen.queryByText(/Sign in to keep this/)).toBeNull();
    expect(screen.queryByRole("link", { name: "Sign in" })).toBeNull();
  });
});
