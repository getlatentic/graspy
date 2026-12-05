import {
  type askAgent,
  TurnStopped,
  type LearnerContext,
  type TutorReply,
} from "@/lib/a2a/client";
import { askTurn } from "@/lib/chat-turn/ask";
import type { TutorAction } from "@/lib/a2a/reply-data";
import type { AppCallRequest } from "@/lib/a2a/request-data";
import { ApiError, TRY_LIMIT } from "@/lib/api/errors";
import {
  saveChatMessage,
  type ChatMessage,
  type ChatMessageMetadata,
  type ChatThread,
  type NewChatMessage,
  type ThreadScope,
} from "@/lib/chat-db";
import type { MessageStore } from "./message-store";
import type { Translate } from "@/lib/i18n-context";

type Store = Pick<
  MessageStore,
  "addMessage" | "updateMessage" | "replaceMessage" | "messagesOf"
>;

interface TurnRequest {
  text: string;
  scope: ThreadScope;
  t: Translate;
  calls?: AppCallRequest[];
}

export interface TurnDeps {
  store: Store;
  ensureThread: (scope: ThreadScope) => Promise<ChatThread>;
  recordTurn: (
    threadId: string,
    turn: { agentContextId?: string; question: string },
  ) => Promise<void>;
  /** The conversation's context, not the page's. */
  learnerFor: (scope: ThreadScope) => Promise<LearnerContext>;
  carryOut: (
    actions: readonly TutorAction[],
    thread: ChatThread,
  ) => Promise<void>;
  ask?: typeof askAgent;
  save?: typeof saveChatMessage;
}

interface TurnEvents {
  signal: AbortSignal;
  onThread: (threadId: string) => void;
  onActivity: (tool: string | null) => void;
  onReconnecting?: (reconnecting: boolean) => void;
}

export async function runTurn(
  request: TurnRequest,
  deps: TurnDeps,
  events: TurnEvents,
): Promise<void> {
  let shown: StreamingMessage | null = null;
  try {
    const thread = await deps.ensureThread(request.scope);
    events.onThread(thread.id);
    const changes = new PlanChanges(deps.carryOut, thread);
    shown = new StreamingMessage(deps.store, thread.id, deps.save, changes);
    const unanswered = unansweredIn(deps.store.messagesOf(thread.id));
    await deps.store.addMessage(questionOf(thread.id, request));
    const reply = await askTutor(
      { ...request, unanswered },
      thread,
      deps,
      events,
      shown,
      changes,
    );
    await deps.recordTurn(thread.id, {
      agentContextId: reply.contextId,
      question: request.text,
    });
    const [card] = reply.cards;
    await shown.finish(reply.text, {
      followUps: reply.followUps,
      ...(card ? { card } : {}),
      ...(reply.stopped ? { stopped: true } : {}),
    });
    await changes.carryOut(reply.actions);
  } catch (error) {
    await failed(error, shown, deps.store, request.t);
  } finally {
    shown?.dispose();
  }
}

/** What the learner's own answer changes in their plan reaches the page before the tutor's words,
 * and again in the finished reply. Each action is carried out once, in the order it arrived, and
 * what comes after waits for what came before. */
class PlanChanges {
  private readonly carried = new Set<string>();
  private pending: Promise<void> = Promise.resolve();
  private readonly carry: TurnDeps["carryOut"];
  private readonly thread: ChatThread;

  constructor(carry: TurnDeps["carryOut"], thread: ChatThread) {
    this.carry = carry;
    this.thread = thread;
  }

  /** Resolves when everything handed over is carried out; rejects if any carrying out failed. */
  carryOut(actions: readonly TutorAction[]): Promise<void> {
    const fresh: TutorAction[] = [];
    for (const action of actions) {
      const key = JSON.stringify(action);
      if (this.carried.has(key)) continue;
      this.carried.add(key);
      fresh.push(action);
    }
    if (fresh.length > 0) {
      this.pending = this.pending.then(() => this.carry(fresh, this.thread));
      // Surfaces where the turn waits for its end, not as an unhandled rejection.
      this.pending.catch(() => undefined);
    }
    return this.pending;
  }

  /** Resolves when what was handed over so far is carried out, whether or not it worked. */
  settled(): Promise<void> {
    return this.pending.catch(() => undefined);
  }
}

/** Questions whose turns failed, so the tutor never read them. A note the app wrote is not an
 * answer: it can come before the tutor's reply. */
function unansweredIn(messages: readonly ChatMessage[]): string[] {
  const answered = messages.findLastIndex(
    (message) =>
      message.sender === "ai" &&
      message.type !== "error" &&
      message.type !== "complete",
  );
  return messages
    .slice(answered + 1)
    .filter((message) => message.sender === "user")
    .map((message) => message.content);
}

function questionOf(threadId: string, request: TurnRequest): NewChatMessage {
  return {
    threadId,
    type: "user",
    content: request.text,
    sender: "user",
    ...(request.calls?.length ? { metadata: { appCalls: request.calls } } : {}),
  };
}

async function askTutor(
  request: TurnRequest & { unanswered: string[] },
  thread: ChatThread,
  deps: TurnDeps,
  events: TurnEvents,
  shown: StreamingMessage,
  changes: PlanChanges,
): Promise<TutorReply> {
  const ask = deps.ask ?? askTurn;
  return ask(
    {
      text: request.text,
      contextId: thread.agentContextId,
      learner: await deps.learnerFor(request.scope),
      appCalls: request.calls,
      unanswered: request.unanswered,
    },
    {
      signal: events.signal,
      onActivity: events.onActivity,
      onActions: (actions) => void changes.carryOut(actions),
      onReconnecting: events.onReconnecting,
      onDelta: (delta) => {
        events.onActivity(null);
        shown.append(delta);
      },
      onRestart: () => shown.restart(),
    },
  );
}

async function failed(
  error: unknown,
  shown: StreamingMessage | null,
  store: Store,
  t: Translate,
): Promise<void> {
  if (error instanceof TurnStopped) {
    await shown?.finish(null, { stopped: true });
    return;
  }
  console.error("Tutor response failed:", error);
  await shown?.finish(null, {});
  if (!shown) return;
  await store.addMessage(
    {
      threadId: shown.threadId,
      type: "error",
      content: failureText(error, t),
      sender: "ai",
      metadata:
        error instanceof ApiError && error.code === TRY_LIMIT
          ? { signInOffer: "continue" }
          : undefined,
    },
    // Not persisted, or failures would stack up in the learner's history.
    { persist: false },
  );
}

function failureText(error: unknown, t: Translate): string {
  if (error instanceof ApiError && error.code === TRY_LIMIT) {
    return t("chat.tryLimit");
  }
  return error instanceof ApiError && error.retryable
    ? t("chat.temporaryProblem")
    : t("chat.tutorError");
}

/** Updated at most once a frame. */
class StreamingMessage {
  readonly threadId: string;
  private readonly store: Store;
  private readonly save: typeof saveChatMessage;
  private readonly changes: PlanChanges;
  private text = "";
  private created: Promise<ChatMessage> | null = null;
  private frame: number | null = null;
  private finished = false;

  constructor(
    store: Store,
    threadId: string,
    save: typeof saveChatMessage | undefined,
    changes: PlanChanges,
  ) {
    this.store = store;
    this.threadId = threadId;
    this.save = save ?? saveChatMessage;
    this.changes = changes;
  }

  /** The words show after the plan changes the learner's answer made, which the app has already
   * said in a note. */
  append(delta: string) {
    this.text += delta;
    this.created ??= this.changes.settled().then(() =>
      this.store.addMessage(
        {
          threadId: this.threadId,
          type: "system",
          content: this.text,
          sender: "ai",
          metadata: { streaming: true },
        },
        { persist: false },
      ),
    );
    this.frame ??= requestAnimationFrame(this.flush);
  }

  restart() {
    this.text = "";
    this.frame ??= requestAnimationFrame(this.flush);
  }

  /** Null `answer` keeps what streamed. The answer is kept once: a turn that fails after it was
   * kept does not keep it again. */
  async finish(answer: string | null, metadata: ChatMessageMetadata) {
    this.dispose();
    const kept = (answer ?? this.text).trim();
    if (!kept || this.finished) return;
    this.finished = true;
    await this.changes.settled();
    const message: NewChatMessage = {
      threadId: this.threadId,
      type: "system",
      content: kept,
      sender: "ai",
      metadata,
    };
    if (!this.created) {
      await this.store.addMessage(message);
      return;
    }
    const temporary = await this.created;
    this.store.replaceMessage(temporary.id, await this.save(message));
  }

  dispose() {
    if (this.frame !== null) cancelAnimationFrame(this.frame);
    this.frame = null;
  }

  private flush = () => {
    this.frame = null;
    void this.created?.then((message) =>
      this.store.updateMessage(message.id, { content: this.text }),
    );
  };
}
