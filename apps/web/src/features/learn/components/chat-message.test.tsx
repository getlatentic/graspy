// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { setAccount } from "@/lib/account/account-store";
import { signedInAs } from "@/test/account-session";
import type { ChatMessage } from "@/lib/chat-db";
import { I18nContext } from "@/lib/i18n-context";
import en from "@/locales/en.json";
import { ChatMessageItem } from "./chat-message";

vi.mock("@/lib/env", async (original) => ({
  ...(await original<typeof import("@/lib/env")>()),
  FIREBASE_CONFIG: { apiKey: "key" },
}));

const user = (content: string): ChatMessage => ({
  id: "m1",
  threadId: "t",
  type: "user",
  content,
  timestamp: 1,
  sender: "user",
});

function shown(message: ChatMessage) {
  render(
    <MemoryRouter>
      <I18nContext.Provider
        value={
          {
            t: (key: string, values: Record<string, string | number> = {}) =>
              Object.entries(values).reduce(
                (text, [name, value]) =>
                  text.replace(`{${name}}`, String(value)),
                (key
                  .split(".")
                  .reduce<unknown>(
                    (found, part) => (found as never)?.[part],
                    en,
                  ) as string | undefined) ?? key,
              ),
          } as unknown as React.ContextType<typeof I18nContext>
        }
      >
        <ChatMessageItem message={message} />
      </I18nContext.Provider>
    </MemoryRouter>,
  );
}

beforeEach(() => setAccount(null));
afterEach(cleanup);

describe("the learner's messages", () => {
  it.each([
    "Add to my plan: real analysis",
    "I like maths",
    "Country: Nigeria (NG). Class: SS 3.",
  ])("show %j as it was written", (content) => {
    shown(user(content));

    expect(screen.getByText(content)).toBeTruthy();
  });
});

const note = (signInOffer?: "keep" | "continue"): ChatMessage => ({
  id: "m2",
  threadId: "t",
  type: "complete",
  content: "Added Real analysis to your path",
  timestamp: 1,
  sender: "ai",
  metadata: signInOffer ? { signInOffer } : undefined,
});

describe("what is added to a visitor's path", () => {
  it("offers sign-in to keep it", () => {
    shown(note("keep"));

    expect(screen.getByText(/Sign in to keep this/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Sign in" })).toBeTruthy();
  });

  it("offers nothing to a signed-in learner, or where nothing was offered", () => {
    signedInAs({ id: "ada000000001", name: "Ada" });
    shown(note("keep"));
    cleanup();
    setAccount(null);
    shown(note());

    expect(screen.queryByRole("link", { name: "Sign in" })).toBeNull();
  });
});

describe("the refusal of a visitor past the limits", () => {
  it("is a button to sign in, not a dead end", () => {
    shown({
      ...note("continue"),
      type: "error",
      content: "Sign in to keep going.",
    });

    expect(screen.getByRole("alert").textContent).toBe(
      "Sign in to keep going.",
    );
    expect(screen.getByRole("link", { name: "Sign in" })).toBeTruthy();
  });

  it("is only the words for any other failure", () => {
    shown({ ...note(), type: "error", content: "Something went wrong." });

    expect(screen.queryByRole("link", { name: "Sign in" })).toBeNull();
  });
});

describe("code in the tutor's reply", () => {
  const tutor = (content: string): ChatMessage => ({
    ...user(content),
    sender: "ai",
  });

  it("sets a fenced block as plain monospace lines, with or without a language", () => {
    shown(tutor("```python\na = 5\nb = 7\n```\n\n```\nx = 1\n```"));

    const blocks = [...document.querySelectorAll("pre > code")];
    expect(blocks).toHaveLength(2);
    for (const code of blocks) {
      expect(code.className).toBe("");
      expect(code.closest("pre")?.className).toContain("font-mono");
    }
  });

  it("marks code inside a sentence with the pill", () => {
    shown(tutor("Call `print()` to show it."));

    const code = document.querySelector("code");
    expect(code?.className).toContain("bg-raised");
    expect(code?.closest("pre")).toBeNull();
  });
});
