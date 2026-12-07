import type { AppCallRequest } from "@/lib/a2a/request-data";
import type { ChatMessage } from "@/lib/chat-db";

/** The tools a card's view answers its card with: the server checks the answer and the message the
 * view sends after it carries the call, which the turn reads again and saves
 * (apps/server/src/app/agent/details_answer.py and path_answer.py). */
export const ANSWER_DETAILS = "answer_details";
export const ANSWER_PATH = "answer_path";

export const isAnsweringTool = (name: string): boolean =>
  name === ANSWER_DETAILS || name === ANSWER_PATH;

/** The calls a turn sends: the taps, then the answers of messages whose turns failed, then the
 * message's own answer last. The server keeps the newest calls past its cap and takes the last
 * answer of a card as its answer, so an answer is never dropped for a tap. */
export function callsToSend(
  own: readonly AppCallRequest[],
  failedAnswers: readonly AppCallRequest[],
): AppCallRequest[] {
  const answering = (call: AppCallRequest) => isAnsweringTool(call.params.name);
  return [
    ...own.filter((call) => !answering(call)),
    ...failedAnswers,
    ...own.filter(answering),
  ];
}

/** The answering calls a message carries, in the order the views made them. */
export const answeringCallsOf = (message: ChatMessage): AppCallRequest[] =>
  (message.metadata?.appCalls ?? []).filter((call) =>
    isAnsweringTool(call.params.name),
  );

/** The arguments of the last call of a tool that a message carries: a card answered again is its
 * later answer. */
export function lastAnswerOf(
  message: ChatMessage,
  tool: string,
): Record<string, unknown> | null {
  const calls = message.metadata?.appCalls ?? [];
  return (
    calls.findLast((call) => call.params.name === tool)?.params.arguments ??
    null
  );
}
