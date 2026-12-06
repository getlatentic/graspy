// @vitest-environment jsdom
import { cleanup, render, screen, waitFor } from "@testing-library/react";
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

  const PYTHON = "a = 5\nb = 7\nprint(a + b)\n";
  const fence = (language: string, source: string) =>
    "```" + language + "\n" + source + "```";

  it("colours a fenced block that names a language, and its text stays the source", async () => {
    shown(tutor(fence("python", PYTHON)));

    const code = document.querySelector("pre > code") as HTMLElement;
    await waitFor(() =>
      expect(code.querySelector(".hljs-number")).not.toBeNull(),
    );
    expect(code.textContent).toBe(PYTHON);
    expect(code.closest("pre")?.getAttribute("dir")).toBe("ltr");
    expect(code.closest("pre")?.className).toContain("font-mono");
  });

  it("leaves a block with no language, or one the highlighter lacks, plain", async () => {
    shown(
      tutor(
        [
          fence("python", PYTHON),
          fence("", "x = 1\n"),
          fence("brainfuck", "+[-->-[>>+>-----<<]<--<---]\n"),
        ].join("\n\n"),
      ),
    );

    const blocks = [...document.querySelectorAll("pre > code")];
    expect(blocks).toHaveLength(3);
    await waitFor(() =>
      expect(blocks[0].querySelector(".hljs-number")).not.toBeNull(),
    );
    expect(blocks[1].querySelector("span")).toBeNull();
    expect(blocks[2].querySelector("span")).toBeNull();
    expect(blocks[2].textContent).toBe("+[-->-[>>+>-----<<]<--<---]\n");
  });

  it("marks code inside a sentence with the pill", () => {
    shown(tutor("Call `print()` to show it."));

    const code = document.querySelector("code");
    expect(code?.className).toContain("bg-raised");
    expect(code?.closest("pre")).toBeNull();
    expect(code?.querySelector("span")).toBeNull();
  });
});
