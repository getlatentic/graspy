import { ProtocolError, ProtocolErrorCode } from "@modelcontextprotocol/client";

/** A message a view sends is a learner's message, which the server takes up to this
 * (apps/server/src/app/turns/job.py MAX_MESSAGE_CHARS). */
export const MAX_MESSAGE = 2000;
/** What a view keeps in the tutor's context, which the server takes up to this
 * (apps/server/src/app/agent/model_context.py MAX_CONTEXT). */
export const MAX_CONTEXT = 4000;

/** What one view may ask of the host in a window: a message for each of the learner's presses, and
 * the context as often as a view that updates it on each change needs. */
const WINDOW_MS = 10_000;
export const MESSAGES_PER_WINDOW = 5;
export const CONTEXTS_PER_WINDOW = 20;

interface Block {
  type: string;
  text?: unknown;
}

const refused = (why: string) =>
  new ProtocolError(ProtocolErrorCode.InvalidParams, why);

/** The text of a view's content blocks: text alone, as the host declares it takes. */
function textOf(content: readonly Block[]): string {
  const blocks = content.map((block) => {
    if (block.type !== "text" || typeof block.text !== "string") {
      throw refused(`The host takes text blocks only, not ${block.type}`);
    }
    return block.text;
  });
  return blocks.join("\n");
}

/** A view's ui/message as the learner's next message: some text, no longer than a message. */
export function messageText(content: readonly Block[]): string {
  const text = textOf(content).trim();
  if (!text) throw refused("A message needs some text");
  if (text.length > MAX_MESSAGE) {
    throw refused(`A message holds at most ${MAX_MESSAGE} characters`);
  }
  return text;
}

/** A view's ui/update-model-context as one text: its text blocks, then its structured content as
 * JSON. Empty clears what the view kept. */
export function contextText({
  content = [],
  structuredContent,
}: {
  content?: readonly Block[];
  structuredContent?: Record<string, unknown>;
}): string {
  const parts = [textOf(content).trim()];
  if (structuredContent) parts.push(JSON.stringify(structuredContent));
  const text = parts.filter(Boolean).join("\n");
  if (text.length > MAX_CONTEXT) {
    throw refused(`The context holds at most ${MAX_CONTEXT} characters`);
  }
  return text;
}

/** At most `limit` requests in any window: a view past it is refused until the window moves on. */
export class RateLimit {
  private readonly times: number[] = [];
  private readonly limit: number;
  private readonly now: () => number;

  constructor(limit: number, now: () => number = Date.now) {
    this.limit = limit;
    this.now = now;
  }

  take(): void {
    const now = this.now();
    while (this.times.length && now - this.times[0] >= WINDOW_MS) {
      this.times.shift();
    }
    if (this.times.length >= this.limit) {
      throw new ProtocolError(
        ProtocolErrorCode.InvalidRequest,
        "Too many requests from this view; try again shortly",
      );
    }
    this.times.push(now);
  }
}
