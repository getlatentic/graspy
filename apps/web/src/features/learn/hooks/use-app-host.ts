import { useCallback, useRef } from "react";
import type { CallToolResult } from "@modelcontextprotocol/client";
import { onceForAnswers } from "@/features/haptics/lib/answer-cue";
import { haptics } from "@/features/haptics/lib/haptics";
import type { LearnerContext } from "@/lib/a2a/client";
import { appCall, type AppCallRequest } from "@/lib/a2a/request-data";
import type { ChatMessage } from "@/lib/chat-db";
import { callOrKeep } from "@/lib/mcp/outbox";
import { callAppTool } from "@/lib/mcp/server";
import { isAnsweringTool } from "../lib/answering-calls";
import { asksLearner } from "../lib/choice-card";
import type { ViewHost } from "../ui-apps/view-bridge";

interface AppHostDeps {
  busy: boolean;
  /** The last message of the conversation. */
  lastMessageId?: string;
  ask: (text: string, calls: AppCallRequest[]) => void;
  keepViewCalls: (messageId: string, calls: AppCallRequest[]) => void;
  /** What a card last asked to keep in the tutor's context, by its thread and the message that
   * holds it. */
  keepContext?: (threadId: string, messageId: string, text: string) => void;
  /** Where a card's button takes the learner, when it names a place in the app. */
  open?: (url: string) => void;
  /** The learner as the conversation's turns describe them, which the server checks a card's
   * answer against as the turn will. */
  learner: () => LearnerContext;
  /** Calls a card's answering tool on the server. */
  callAnswer?: typeof callAppTool;
}

const NOT_NOW: CallToolResult = {
  isError: true,
  content: [{ type: "text", text: "The chat cannot take this answer now." }],
};

const sameCall = (a: AppCallRequest, b: AppCallRequest) =>
  a.params.name === b.params.name &&
  JSON.stringify(a.params.arguments) === JSON.stringify(b.params.arguments);

const withCall = (calls: AppCallRequest[], call: AppCallRequest) =>
  calls.some((kept) => sameCall(kept, call)) ? calls : [...calls, call];

const feltOnce = onceForAnswers();

/** A view's taps wait, deduplicated, for the next message, which carries them to the tutor. A card's
 * answer goes to the server at once, only while the card is the conversation's last and no turn
 * runs: the server checks it, and the message the view sends next carries it first, so the turn
 * saves it. An answer is never kept to send later: one the learner cannot see saved is not one. */
export function useAppHost({
  busy,
  lastMessageId,
  ask,
  keepViewCalls,
  keepContext,
  open,
  learner,
  callAnswer = callAppTool,
}: AppHostDeps) {
  const pending = useRef<AppCallRequest[]>([]);
  // The answer each card's view had the server check, by the message that holds the card.
  const answers = useRef(new Map<string, AppCallRequest>());

  return useCallback(
    (message: ChatMessage): ViewHost => {
      const answerable = !busy && message.id === lastMessageId;
      return {
        callTool: (name, args) => {
          if (!isAnsweringTool(name)) return callOrKeep(name, args);
          return answerable
            ? callAnswer(name, args, undefined, { learner: learner() })
            : Promise.resolve(NOT_NOW);
        },
        // Felt as the tap arrives, graded here as the card grades it. A card sends
        // its answers again with the message, and one kept on the message came
        // from an earlier visit: only a new tap is felt.
        toolCalling: (name, args) => {
          const cue = feltOnce(name, args);
          const known = (message.metadata?.viewCalls ?? []).some((earlier) =>
            sameCall(earlier, appCall(name, args)),
          );
          if (!cue || known) return;
          haptics.wake();
          haptics.trigger(cue);
        },
        toolCalled: (name, args) => {
          const call = appCall(name, args);
          if (isAnsweringTool(name)) {
            answers.current.set(message.id, call);
            return;
          }
          const kept = message.metadata?.viewCalls ?? [];
          pending.current = withCall(pending.current, call);
          keepViewCalls(message.id, withCall(kept, call));
        },
        message: (text) => {
          const answer = answers.current.get(message.id);
          answers.current.delete(message.id);
          const answered =
            asksLearner(message.metadata?.card?.resourceUri) &&
            message.id !== lastMessageId;
          if (busy || answered) return false;
          ask(text, [...pending.current, ...(answer ? [answer] : [])]);
          pending.current = [];
          return true;
        },
        keepContext:
          keepContext &&
          ((text) => keepContext(message.threadId, message.id, text)),
        open,
      };
    },
    [
      ask,
      busy,
      callAnswer,
      keepContext,
      keepViewCalls,
      lastMessageId,
      learner,
      open,
    ],
  );
}
