import type { ChatMessage } from "@/lib/chat-db";

/** What a view is told of the choice made on its card, in the result's `_meta.answered`. */
export type AnsweredMeta = Record<string, string>;

/** The cards of one kind the learner has answered, by the message that holds the card: the
 * learner's next message after it is the answer, when `read` takes it for one. The conversation
 * says so, so a card still shows what was chosen where the view kept nothing, after a reload and
 * on another device. */
export function answersTo<A>(
  messages: readonly ChatMessage[],
  resourceUri: string,
  read: (content: string) => A | null,
): ReadonlyMap<string, A> {
  const answered = new Map<string, A>();
  let open: string[] = [];
  for (const message of messages) {
    if (message.sender === "user") {
      const answer = read(message.content);
      if (answer) for (const id of open) answered.set(id, answer);
      open = [];
    } else if (
      message.sender === "ai" &&
      message.metadata?.card?.resourceUri === resourceUri
    ) {
      open.push(message.id);
    }
  }
  return answered;
}
