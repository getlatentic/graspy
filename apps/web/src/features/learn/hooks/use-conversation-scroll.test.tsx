// @vitest-environment jsdom
import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { ChatMessage } from "@/lib/chat-db";
import type { CardAnswers } from "../lib/answers-to";
import type { Turn } from "../lib/chat-turns";
import { useConversationScroll } from "./use-conversation-scroll";

class FakeObserver {
  observe() {}
  disconnect() {}
}
globalThis.ResizeObserver = FakeObserver as never;

const turn = (id: string): Turn => ({
  id,
  messages: [{ id, sender: "user" } as ChatMessage],
});
const answers = (...answerIds: string[]): CardAnswers => ({
  answered: new Map(),
  answerIds: new Set(answerIds),
});

function sendAs(next: Turn, known: CardAnswers) {
  const { result, rerender } = renderHook(
    ({ last, now }) => useConversationScroll(last, now),
    { initialProps: { last: undefined as Turn | undefined, now: known } },
  );
  act(() => result.current.pinNextTurn());
  rerender({ last: next, now: known });
  return result.current;
}

describe("the scroll of a conversation", () => {
  it("keeps the question the learner sent at the top while its answer grows", () => {
    expect(sendAs(turn("q1"), answers()).liveTurn).toBe("q1");
  });

  it("keeps no room for a card's answer, which is not shown, so the card stays in view", () => {
    expect(sendAs(turn("a1"), answers("a1")).liveTurn).toBeNull();
  });
});
