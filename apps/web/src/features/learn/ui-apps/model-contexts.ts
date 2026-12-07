import { MAX_CONTEXT } from "./view-requests";

// One for each card on screen that keeps one; past this the oldest card's is dropped.
const MAX_CARDS = 8;

interface Kept {
  threadId: string;
  text: string;
  // Which update it is, so a send forgets only what it took.
  seq: number;
}

/** What a send takes of the cards' contexts: the text, and the update of each card it holds. */
export interface PendingContext {
  text: string;
  taken: ReadonlyMap<string, number>;
}

/** What the chat's cards last asked to keep in the tutor's context (ui/update-model-context), by
 * the message that holds each card: a card's update replaces its last. The host defers them to the
 * learner's next message in the card's thread, and forgets them once that message is sent. */
export class ModelContexts {
  private readonly byCard = new Map<string, Kept>();
  private seq = 0;

  readonly keep = (threadId: string, cardId: string, text: string): void => {
    this.byCard.delete(cardId);
    if (!text) return;
    this.seq += 1;
    this.byCard.set(cardId, { threadId, text, seq: this.seq });
    if (this.byCard.size > MAX_CARDS) {
      const [oldest] = this.byCard.keys();
      this.byCard.delete(oldest);
    }
  };

  /** The thread's cards' contexts, the latest last, as one text the server takes whole. The
   * oldest that do not fit wait for a later send. */
  readonly pending = (threadId: string): PendingContext => {
    const kept = [...this.byCard].filter(
      ([, entry]) => entry.threadId === threadId,
    );
    let text = "";
    const taken = new Map<string, number>();
    for (const [cardId, entry] of kept.reverse()) {
      const next = text ? `${entry.text}\n\n${text}` : entry.text;
      if (next.length > MAX_CONTEXT) break;
      text = next;
      taken.set(cardId, entry.seq);
    }
    return { text, taken };
  };

  /** Forgets what a send took; a card's update made since, and what did not fit, stay. */
  readonly sent = ({ taken }: PendingContext): void => {
    for (const [cardId, seq] of taken) {
      if (this.byCard.get(cardId)?.seq === seq) this.byCard.delete(cardId);
    }
  };
}
