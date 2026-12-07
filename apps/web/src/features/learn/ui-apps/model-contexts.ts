import { MAX_CONTEXT } from "./view-requests";

// One for each card on screen that keeps one; past this the oldest card's is dropped.
const MAX_CARDS = 8;

/** What the chat's cards last asked to keep in the tutor's context (ui/update-model-context), by
 * the message that holds each card: a card's update replaces its last. The host defers them to the
 * learner's next message, which takes them all. */
export class ModelContexts {
  private readonly byCard = new Map<string, string>();

  readonly keep = (cardId: string, text: string): void => {
    this.byCard.delete(cardId);
    if (!text) return;
    this.byCard.set(cardId, text);
    if (this.byCard.size > MAX_CARDS) {
      const [oldest] = this.byCard.keys();
      this.byCard.delete(oldest);
    }
  };

  /** Every card's context, the latest last, as one text the server takes whole; then none. */
  readonly take = (): string => {
    const texts = [...this.byCard.values()];
    this.byCard.clear();
    let taken = "";
    for (const text of texts.reverse()) {
      const next = taken ? `${text}\n\n${taken}` : text;
      if (next.length > MAX_CONTEXT) break;
      taken = next;
    }
    return taken;
  };
}
