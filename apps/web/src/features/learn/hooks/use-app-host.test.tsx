// @vitest-environment jsdom
import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { haptics } from "@/features/haptics/lib/haptics";
import { appCall, type AppCallRequest } from "@/lib/a2a/request-data";
import type { ChatMessage } from "@/lib/chat-db";
import { useAppHost } from "./use-app-host";

const answer = (key: string, over = {}) => ({
  key,
  chosenIndex: 1,
  answerIndex: 1,
  question: "2 + 2?",
  ...over,
});

function host(message: Partial<ChatMessage>) {
  const { result: hook } = renderHook(() =>
    useAppHost({
      learner: LEARNER,
      busy: false,
      ask: vi.fn(),
      keepViewCalls: vi.fn(),
    }),
  );
  return hook.current(message as ChatMessage);
}

const felt = () => vi.spyOn(haptics, "trigger").mockImplementation(() => {});

// What the conversation's turns say of the learner, which a card's answer is checked against.
const LEARNER = () => ({ planLanguage: "Spanish" });

describe("a chat card's answers", () => {
  it("are felt as the tap arrives, and not again when sent with the message", () => {
    const trigger = felt();
    const view = host({});
    view.toolCalling?.("answer_practice", answer("v1:0"));
    expect(trigger).toHaveBeenCalledWith("correct");

    view.toolCalling?.("answer_practice", answer("v1:0"));
    expect(trigger).toHaveBeenCalledOnce();
  });

  it("are not felt again when the message already holds them from an earlier visit", () => {
    const trigger = felt();
    const kept = appCall("answer_practice", answer("v2:0"));
    host({
      metadata: { viewCalls: [kept] },
    } as Partial<ChatMessage>).toolCalling?.("answer_practice", answer("v2:0"));
    expect(trigger).not.toHaveBeenCalled();
  });

  it("feel wrong for a wrong option, and nothing for another tool", () => {
    const trigger = felt();
    const view = host({});
    view.toolCalling?.("answer_practice", answer("v3:0", { chosenIndex: 0 }));
    expect(trigger).toHaveBeenCalledWith("wrong");
    trigger.mockClear();
    view.toolCalling?.("save_note", answer("v3:1"));
    expect(trigger).not.toHaveBeenCalled();
  });
});

describe("a card's button to open a lesson", () => {
  it("is handed to the host's own way of going there, and to nothing else", () => {
    const open = vi.fn();
    const { result } = renderHook(() =>
      useAppHost({
        learner: LEARNER,
        busy: false,
        ask: vi.fn(),
        keepViewCalls: vi.fn(),
        open,
      }),
    );

    result.current({} as ChatMessage).open?.("/app/learn/maths/lesson/0");

    expect(open).toHaveBeenCalledWith("/app/learn/maths/lesson/0");
  });

  it("goes nowhere in a chat that has no place to open it", () => {
    expect(host({}).open).toBeUndefined();
  });
});

describe("a choice card's tap", () => {
  const hostWith = (
    busy: boolean,
    ask = vi.fn(),
    message: Partial<ChatMessage> = {},
    lastMessageId?: string,
  ) => {
    const { result } = renderHook(() =>
      useAppHost({
        learner: LEARNER,
        busy,
        lastMessageId,
        ask,
        keepViewCalls: vi.fn(),
      }),
    );
    return result.current(message as ChatMessage);
  };
  const choice = (id: string) =>
    ({
      id,
      metadata: { card: { resourceUri: "ui://graspy/choice" } },
    }) as Partial<ChatMessage>;

  it("is the learner's message, as they would have typed it", () => {
    const ask = vi.fn();

    expect(hostWith(false, ask).message("JSS 2")).toBe(true);

    expect(ask).toHaveBeenCalledWith("JSS 2", []);
  });

  it("is refused while the tutor is still answering, so the card says to wait", () => {
    const ask = vi.fn();

    expect(hostWith(true, ask).message("JSS 2")).toBe(false);

    expect(ask).not.toHaveBeenCalled();
  });

  it("is refused once the conversation has gone on past its card, so an old card cannot answer", () => {
    const ask = vi.fn();

    expect(hostWith(false, ask, choice("m1"), "m3").message("JSS 3")).toBe(
      false,
    );
    expect(hostWith(false, ask, choice("m3"), "m3").message("JSS 3")).toBe(
      true,
    );

    expect(ask).toHaveBeenCalledOnce();
  });

  it("is refused for the About you form too once the conversation has gone on past it", () => {
    const form = {
      id: "m1",
      metadata: { card: { resourceUri: "ui://graspy/details" } },
    } as Partial<ChatMessage>;

    expect(hostWith(false, vi.fn(), form, "m3").message("Continue")).toBe(
      false,
    );
    expect(
      hostWith(false, vi.fn(), { ...form, id: "m3" }, "m3").message("Continue"),
    ).toBe(true);
  });

  it("leaves another kind of card as it was", () => {
    const practice = {
      id: "m1",
      metadata: { card: { resourceUri: "ui://graspy/practice" } },
    } as Partial<ChatMessage>;

    expect(hostWith(false, vi.fn(), practice, "m3").message("Another")).toBe(
      true,
    );
  });
});

describe("a card's answer", () => {
  const FORM = {
    id: "m3",
    metadata: { card: { resourceUri: "ui://graspy/details" } },
  } as ChatMessage;
  const ARGS = { country: "NG", className: "SS 3", course: "" };
  const CHECKED = {
    content: [{ type: "text" as const, text: "They answered." }],
    structuredContent: ARGS,
  };
  const names = (calls: AppCallRequest[]) =>
    calls.map((call) => call.params.name);

  function answering(busy = false, lastMessageId = "m3") {
    const ask = vi.fn();
    const keepViewCalls = vi.fn();
    const callAnswer = vi.fn(async () => CHECKED);
    const { result } = renderHook(() =>
      useAppHost({
        learner: LEARNER,
        busy,
        lastMessageId,
        ask,
        keepViewCalls,
        callAnswer,
      }),
    );
    return { ask, keepViewCalls, callAnswer, view: () => result.current(FORM) };
  }

  it("goes to the server at once, never to the outbox, while its card is the last", async () => {
    const { callAnswer, view } = answering();

    expect(await view().callTool?.("answer_details", ARGS)).toBe(CHECKED);
    expect(callAnswer).toHaveBeenCalledWith("answer_details", ARGS, undefined, {
      learner: LEARNER(),
    });
  });

  it.each([
    ["a turn runs", true, "m3"],
    ["the conversation went on past its card", false, "m5"],
  ])(
    "is refused while %s, and the server never sees it",
    async (_, busy, last) => {
      const { callAnswer, view } = answering(busy, last);

      const result = await view().callTool?.("answer_details", ARGS);

      expect(result?.isError).toBe(true);
      expect(callAnswer).not.toHaveBeenCalled();
    },
  );

  it("rides last with the view's next message, after its taps, and is not kept on the card", () => {
    const { ask, keepViewCalls, view } = answering();
    const host = view();
    host.toolCalled("answer_practice", { chosenIndex: 1 }, CHECKED);
    host.toolCalled("answer_details", ARGS, CHECKED);

    expect(host.message("Continue")).toBe(true);

    const [text, calls] = ask.mock.calls[0];
    expect(text).toBe("Continue");
    expect(names(calls)).toEqual(["answer_practice", "answer_details"]);
    expect(calls[1].params.arguments).toEqual(ARGS);
    expect(names(keepViewCalls.mock.calls[0][1])).toEqual(["answer_practice"]);
  });

  it("rides once: the card's next message carries none", () => {
    const { ask, view } = answering();
    const host = view();
    host.toolCalled("answer_details", ARGS, CHECKED);
    host.message("Continue");

    host.message("Continue");

    expect(ask.mock.calls[1][1]).toEqual([]);
  });

  it("is dropped with a message the host refuses, so the view asks the server again", () => {
    const ask = vi.fn();
    const { result, rerender } = renderHook(
      ({ busy }) =>
        useAppHost({
          learner: LEARNER,
          busy,
          lastMessageId: "m3",
          ask,
          keepViewCalls: vi.fn(),
        }),
      { initialProps: { busy: true } },
    );
    result.current(FORM).toolCalled("answer_details", ARGS, CHECKED);
    expect(result.current(FORM).message("Continue")).toBe(false);

    rerender({ busy: false });
    result.current(FORM).message("Continue");

    expect(ask).toHaveBeenCalledWith("Continue", []);
  });
});

describe("what a card keeps in the tutor's context", () => {
  it("is kept by the thread and the message that hold the card", () => {
    const keepContext = vi.fn();
    const { result } = renderHook(() =>
      useAppHost({
        learner: LEARNER,
        busy: false,
        ask: vi.fn(),
        keepViewCalls: vi.fn(),
        keepContext,
      }),
    );

    result
      .current({ id: "m7", threadId: "t2" } as ChatMessage)
      .keepContext?.("On question 3.");

    expect(keepContext).toHaveBeenCalledWith("t2", "m7", "On question 3.");
  });
});
