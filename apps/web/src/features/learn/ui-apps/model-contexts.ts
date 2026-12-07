import { MAX_CONTEXT } from "./view-requests";

// One for each card on screen that keeps one; past this the oldest card's is dropped.
const MAX_CARDS = 8;

interface Kept {
  threadId: string;
  text: string;
  // Which update it is, so a send forgets only what it took.
  seq: number;
}

/** What a send takes of the cards' contexts: the text, and how far it reaches. */
export interface PendingContext {
  text: string;
  upTo: number;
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

  /** The thread's cards' contexts, the latest last, as one text the server takes whole. */
  readonly pending = (threadId: string): PendingContext => {
    const kept = [...this.byCard.values()].filter(
      (entry) => entry.threadId === threadId,
    );
    let text = "";
    for (const entry of kept.reverse()) {
      const next = text ? `${entry.text}\n\n${text}` : entry.text;
      if (next.length > MAX_CONTEXT) break;
      text = next;
    }
    return { text, upTo: this.seq };
  };

  /** Forgets what a send took of the thread's contexts; an update made since stays. */
  readonly sent = (threadId: string, { upTo }: PendingContext): void => {
    for (const [cardId, entry] of this.byCard) {
      if (entry.threadId === threadId && entry.seq <= upTo) {
        this.byCard.delete(cardId);
      }
    }
  };
}
