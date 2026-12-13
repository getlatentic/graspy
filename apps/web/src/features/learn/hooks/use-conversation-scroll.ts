import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import type { CardAnswers } from "../lib/answers-to";
import type { Turn } from "../lib/chat-turns";
import { useChatScroll } from "./use-chat-scroll";

/** Call `pinNextTurn` as the learner sends. A question is kept at the top while its answer grows
 * below; the answer to a card is not shown, so the card stays in view and the reply follows it. */
export function useConversationScroll(
  lastTurn: Turn | undefined,
  { answerIds }: CardAnswers,
) {
  const { listRef, contentRef, atEnd, reserve, toNewestTurn, jumpToEnd } =
    useChatScroll();
  const [liveTurn, setLiveTurn] = useState<string | null>(null);
  // The question renders a tick after the send, so the send leaves a mark.
  const pinNext = useRef(false);

  useLayoutEffect(() => {
    if (!pinNext.current || lastTurn?.messages[0]?.sender !== "user") return;
    pinNext.current = false;
    if (answerIds.has(lastTurn.messages[0].id)) {
      setLiveTurn(null);
      toNewestTurn();
      return;
    }
    setLiveTurn(lastTurn.id);
  }, [lastTurn, answerIds, toNewestTurn]);

  // The turn holds its room by now, so its bottom is the question at the top.
  useEffect(() => {
    if (liveTurn) toNewestTurn();
  }, [liveTurn, toNewestTurn]);

  const pinNextTurn = useCallback(() => {
    pinNext.current = true;
  }, []);

  return {
    listRef,
    contentRef,
    atEnd,
    jumpToEnd,
    reserve,
    liveTurn,
    pinNextTurn,
  };
}

export type ConversationScroll = ReturnType<typeof useConversationScroll>;
