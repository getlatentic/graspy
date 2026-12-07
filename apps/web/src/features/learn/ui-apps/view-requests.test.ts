import { ProtocolErrorCode } from "@modelcontextprotocol/client";
import { describe, expect, it } from "vitest";
import {
  contextText,
  MAX_CONTEXT,
  MAX_MESSAGE,
  messageText,
  RateLimit,
} from "./view-requests";

const text = (value: string) => ({ type: "text", text: value });

describe("a view's message", () => {
  it("is its text, the blocks one to a line, trimmed", () => {
    expect(messageText([text(" Continue"), text("please ")])).toBe(
      "Continue\nplease",
    );
  });

  it("may be as long as a message the server takes, and no longer", () => {
    expect(messageText([text("x".repeat(MAX_MESSAGE))])).toHaveLength(
      MAX_MESSAGE,
    );
    expect(() => messageText([text("x".repeat(MAX_MESSAGE + 1))])).toThrow(
      `at most ${MAX_MESSAGE}`,
    );
  });

  it.each([
    ["no blocks", []],
    ["blank text", [text("  \n ")]],
    ["an image", [{ type: "image", data: "AA==" }]],
    ["a text block without text", [{ type: "text" }]],
  ])("is refused as invalid params with %s", (_, content) => {
    expect(() => messageText(content)).toThrow(
      expect.objectContaining({ code: ProtocolErrorCode.InvalidParams }),
    );
  });
});

describe("a view's context for the tutor", () => {
  it("is its text, then its structured content as JSON", () => {
    expect(
      contextText({
        content: [text("On question 3.")],
        structuredContent: { right: 2 },
      }),
    ).toBe('On question 3.\n{"right":2}');
  });

  it("is empty when the view clears it", () => {
    expect(contextText({})).toBe("");
    expect(contextText({ content: [] })).toBe("");
  });

  it("is refused past what the tutor reads, and for a block that is not text", () => {
    expect(() =>
      contextText({ content: [text("x".repeat(MAX_CONTEXT + 1))] }),
    ).toThrow(`at most ${MAX_CONTEXT}`);
    expect(() =>
      contextText({ structuredContent: { long: "x".repeat(MAX_CONTEXT) } }),
    ).toThrow(`at most ${MAX_CONTEXT}`);
    expect(() => contextText({ content: [{ type: "resource_link" }] })).toThrow(
      "text blocks only",
    );
  });
});

describe("a view's rate", () => {
  it("takes the limit in a window, refuses past it, and takes more once the window moves on", () => {
    let now = 0;
    const limit = new RateLimit(2, () => now);

    limit.take();
    limit.take();
    expect(() => limit.take()).toThrow("Too many requests");

    now = 9_999;
    expect(() => limit.take()).toThrow("Too many requests");
    now = 10_000;
    expect(() => limit.take()).not.toThrow();
  });
});
