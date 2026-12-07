import { App } from "@modelcontextprotocol/ext-apps";
import { InMemoryTransport } from "@modelcontextprotocol/client";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ViewHost } from "./view-bridge";
import { MAX_CONTEXT, MAX_MESSAGE, MESSAGES_PER_WINDOW } from "./view-requests";

vi.mock("@/lib/mcp/server", () => ({
  HOST_INFO: { name: "graspy", version: "1.0.0" },
  uiView: async () => ({}),
}));
vi.mock("@/lib/mcp/sandbox", () => ({ sandboxAddress: () => "" }));
vi.mock("@/lib/mcp/outbox", () => ({ callOrKeep: vi.fn() }));

const { bridgeTo, hostContextFor } = await import("./view-bridge");

const CHECKED = {
  content: [
    { type: "text" as const, text: "They answered the About you form." },
  ],
  structuredContent: { country: "NG", className: "SS 3", course: "" },
};

/** The real host bridge and the real view-side App the cards are built on, joined in memory. */
async function connectedView(host: Partial<ViewHost> = {}) {
  const calls: [string, Record<string, unknown>][] = [];
  const sent: string[] = [];
  const kept: string[] = [];
  const whole: ViewHost = {
    callTool: async (name, args) => {
      calls.push([name, args]);
      return CHECKED;
    },
    toolCalled: vi.fn(),
    message: (text) => {
      sent.push(text);
      return true;
    },
    keepContext: (text) => kept.push(text),
    ...host,
  };
  const bridge = bridgeTo(
    { style: {} } as HTMLIFrameElement,
    () => whole,
    hostContextFor("en", "light"),
  );
  const [hostSide, viewSide] = InMemoryTransport.createLinkedPair();
  const app = new App(
    { name: "graspy details", version: "1.0.0" },
    {},
    { autoResize: false },
  );
  await bridge.connect(hostSide);
  await app.connect(viewSide);
  closing.push(() => app.close());
  return { app, calls, sent, kept, whole };
}

const closing: (() => Promise<void>)[] = [];
afterEach(async () => {
  await Promise.all(closing.splice(0).map((close) => close()));
});

describe("a view joined to the host", () => {
  it("is told the host takes text messages and text or structured context", async () => {
    const { app } = await connectedView();

    expect(app.getHostCapabilities()).toMatchObject({
      message: { text: {} },
      updateModelContext: { text: {}, structuredContent: {} },
    });
  });

  it("answers its card by tools/call, then sends the button's words as the message", async () => {
    const { app, calls, sent, whole } = await connectedView();
    const args = { country: "NG", className: "SS 3", course: "" };

    const result = await app.callServerTool({
      name: "answer_details",
      arguments: args,
    });
    const message = await app.sendMessage({
      role: "user",
      content: [{ type: "text", text: "Continue" }],
    });

    expect(result.structuredContent).toEqual(CHECKED.structuredContent);
    expect(calls).toEqual([["answer_details", args]]);
    expect(whole.toolCalled).toHaveBeenCalledWith(
      "answer_details",
      args,
      CHECKED,
    );
    expect(message.isError).toBeFalsy();
    expect(sent).toEqual(["Continue"]);
  });

  it("is told its message was not taken while the host cannot take it", async () => {
    const { app } = await connectedView({ message: () => false });

    const message = await app.sendMessage({
      role: "user",
      content: [{ type: "text", text: "Continue" }],
    });

    expect(message.isError).toBe(true);
  });

  it.each([
    ["an image", [{ type: "image", data: "AA==", mimeType: "image/png" }]],
    ["no words", [{ type: "text", text: "   " }]],
    [
      "more than a message holds",
      [{ type: "text", text: "x".repeat(MAX_MESSAGE + 1) }],
    ],
  ])(
    "is refused a message of %s, which never reaches the chat",
    async (_, content) => {
      const { app, sent } = await connectedView();

      await expect(
        app.sendMessage({ role: "user", content } as Parameters<
          App["sendMessage"]
        >[0]),
      ).rejects.toThrow();
      expect(sent).toEqual([]);
    },
  );

  it("is refused messages past the rate a learner presses at", async () => {
    const { app, sent } = await connectedView();
    const press = () =>
      app.sendMessage({
        role: "user",
        content: [{ type: "text", text: "Next" }],
      });

    for (let n = 0; n < MESSAGES_PER_WINDOW; n++) await press();

    await expect(press()).rejects.toThrow(/Too many requests/);
    expect(sent).toHaveLength(MESSAGES_PER_WINDOW);
  });

  it("keeps its context as text, its structured content as JSON, the last update winning", async () => {
    const { app, kept } = await connectedView();

    await app.updateModelContext({
      content: [{ type: "text", text: "On question 2 of 5." }],
    });
    await app.updateModelContext({
      content: [{ type: "text", text: "On question 3 of 5." }],
      structuredContent: { right: 2 },
    });

    expect(kept).toEqual([
      "On question 2 of 5.",
      'On question 3 of 5.\n{"right":2}',
    ]);
  });

  it.each([
    [
      "an image",
      { content: [{ type: "image", data: "AA==", mimeType: "image/png" }] },
    ],
    [
      "more than the tutor reads",
      { content: [{ type: "text", text: "x".repeat(MAX_CONTEXT + 1) }] },
    ],
  ])("is refused context of %s, keeping none of it", async (_, params) => {
    const { app, kept } = await connectedView();

    await expect(
      app.updateModelContext(
        params as Parameters<App["updateModelContext"]>[0],
      ),
    ).rejects.toThrow();
    expect(kept).toEqual([]);
  });
});
