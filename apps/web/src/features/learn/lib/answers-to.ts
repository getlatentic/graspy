import type { ChatMessage } from "@/lib/chat-db";

/** What a view is told of the choice made on its card, in the result's `_meta.answered`. */
export type AnsweredMeta = Record<string, string | string[]>;

/** What a card of one kind makes of the learner's message that follows it, by its words or the
 * calls it carries: the choice, or null when the message is not that card's answer. */
export type CardReader = (
  message: ChatMessage,
  card: ChatMessage,
) => AnsweredMeta | null;

export interface CardAnswers {
  /** The cards the learner has answered, by the message that holds the card, and what they chose. */
  answered: ReadonlyMap<string, AnsweredMeta>;
  /** The learner's messages that are the answer to a card, which the card shows as its own state
   * and the chat does not show as a message. */
  answerIds: ReadonlySet<string>;
}

/** The cards the learner has answered: the learner's next message after a card is its answer when
 * the card's reader takes it for one. The conversation says so, so a card shows what was chosen
 * where the view kept nothing, after a reload and on another device. A message that no open card
 * reads as its answer is the learner's own words, however much it looks like one. */
export function cardAnswers(
  messages: readonly ChatMessage[],
  readers: Readonly<Record<string, CardReader>>,
): CardAnswers {
  const answered = new Map<string, AnsweredMeta>();
  const answerIds = new Set<string>();
  let open: ChatMessage[] = [];
  for (const message of messages) {
    if (message.sender === "user") {
      for (const card of open) {
        const read = readers[card.metadata?.card?.resourceUri ?? ""];
        const answer = read?.(message, card);
        if (!answer) continue;
        answered.set(card.id, answer);
        answerIds.add(message.id);
      }
      open = [];
    } else if (message.sender === "ai" && message.metadata?.card) {
      open.push(message);
    }
  }
  return { answered, answerIds };
}
