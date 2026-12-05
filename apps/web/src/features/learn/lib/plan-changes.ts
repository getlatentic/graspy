import type { TutorAction } from "@/lib/a2a/reply-data";
import type { ChatThread } from "@/lib/chat-db";

/** How long the tutor's words wait for a plan change before they show without it. */
export const PLAN_HOLD_MS = 5000;

/** A plan change that did not finish in time: it may or may not have been kept. */
export class PlanChangeUnconfirmed extends Error {
  constructor() {
    super("The plan change did not finish in time");
    this.name = "PlanChangeUnconfirmed";
  }
}

type CarryOut = (
  actions: readonly TutorAction[],
  thread: ChatThread,
) => Promise<void>;

/** What the learner's own answer changes in their plan reaches the page before the tutor's
 * words, and again in the finished reply. Each action runs once, in the order it arrived, and
 * what comes after waits for what came before, whether that worked or not. */
export class PlanChanges {
  private readonly seen = new Set<string>();
  private readonly carry: CarryOut;
  private readonly thread: ChatThread;
  private readonly holdMs: number;
  // Never rejects: a failure is kept in `failure`.
  private pending: Promise<void> = Promise.resolve();
  private failure: unknown = null;
  private outstanding = 0;
  private stalled = false;

  constructor(carry: CarryOut, thread: ChatThread, holdMs = PLAN_HOLD_MS) {
    this.carry = carry;
    this.thread = thread;
    this.holdMs = holdMs;
  }

  /** Starts carrying out the actions not seen before. */
  hand(actions: readonly TutorAction[]): void {
    const fresh: TutorAction[] = [];
    for (const action of actions) {
      const key = JSON.stringify(action);
      if (this.seen.has(key)) continue;
      this.seen.add(key);
      fresh.push(action);
    }
    if (fresh.length > 0) {
      this.outstanding += 1;
      this.pending = this.pending.then(() => this.run(fresh));
    }
  }

  /** Hands the actions over and waits for everything handed over: rejects with the first failure,
   * or with `PlanChangeUnconfirmed` when the wait ran out. */
  async carryOut(actions: readonly TutorAction[]): Promise<void> {
    this.hand(actions);
    const finished = await this.within();
    if (this.failure) throw this.failure;
    if (!finished) throw new PlanChangeUnconfirmed();
  }

  /** Waits, for a bounded time, for what was handed over so far, whether or not it worked. */
  async settled(): Promise<void> {
    await this.within();
  }

  private async run(actions: readonly TutorAction[]): Promise<void> {
    try {
      await this.carry(actions, this.thread);
    } catch (error) {
      this.failure ??= error;
    } finally {
      this.outstanding -= 1;
    }
  }

  /** False when the wait ran out with a change still running; a plan that stalled once is not
   * waited for again, but a change that finished since counts as finished. */
  private async within(): Promise<boolean> {
    if (this.outstanding === 0) return true;
    if (this.stalled) return false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const ran = await Promise.race([
      this.pending.then(() => true),
      new Promise<false>((resolve) => {
        timer = setTimeout(() => resolve(false), this.holdMs);
      }),
    ]);
    clearTimeout(timer);
    this.stalled = !ran;
    return ran;
  }
}
