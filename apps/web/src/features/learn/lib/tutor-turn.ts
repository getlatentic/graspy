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
import { ANSWER_PATH, answeringCallsOf, callsToSend } from "./answering-calls";
import { PlanChanges, PlanChangeUnconfirmed } from "./plan-changes";
import type { Translate } from "@/lib/i18n-context";

type Store = Pick<
  MessageStore,
  | "addMessage"
  | "updateMessage"
  | "replaceMessage"
  | "messagesOf"
  | "keepMetadata"
>;

interface TurnRequest {
  text: string;
  scope: ThreadScope;
  t: Translate;
  calls?: AppCallRequest[];
  /** What the cards last asked to keep in the tutor's context (ui/update-model-context). */
  modelContext?: string;
  /** A question already in the conversation that the tutor never read, asked again as it is. */
  retryOf?: ChatMessage;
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

/** Runs one turn; true once the tutor's reply is kept, false for a turn that failed or stopped. */
export async function runTurn(
  request: TurnRequest,
  deps: TurnDeps,
  events: TurnEvents,
): Promise<boolean> {
  let shown: StreamingMessage | null = null;
  let asked: ChatMessage | undefined = request.retryOf;
  try {
    const thread = await deps.ensureThread(request.scope);
    events.onThread(thread.id);
    const changes = new PlanChanges(deps.carryOut, thread);
    shown = new StreamingMessage(deps.store, thread.id, deps.save, changes);
    const unanswered = unansweredIn(
      deps.store.messagesOf(thread.id),
      request.retryOf,
    );
    asked ??= await deps.store.addMessage(questionOf(thread.id, request));
    const reply = await askTutor(
      {
        ...request,
        unanswered: unanswered.texts,
        calls: callsToSend(request.calls ?? [], unanswered.calls),
      },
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
    return true;
  } catch (error) {
    await failed(error, { shown, asked }, deps.store, request.t);
    return false;
  } finally {
    shown?.dispose();
  }
}

interface Unanswered {
  texts: string[];
  /** The cards' answers those messages carried: the server saves an answer only with a reply, so
   * the next message carries them again, before its own, which are the later answers. */
  calls: AppCallRequest[];
}

const isReply = (message: ChatMessage) =>
  message.sender === "ai" &&
  message.type !== "error" &&
  message.type !== "complete";

/** A reply the turn completed: one that stopped or failed part way was streaming when it ended. */
const isCompletedReply = (message: ChatMessage) =>
  isReply(message) && !message.metadata?.stopped;

/** What the tutor never read or never finished answering, after the last reply of the right kind:
 * a question is read once any reply follows it, an answer is saved only once a reply completes.
 * A note the app wrote is no reply: it can come before the tutor's. A path the learner chose that
 * the app has already added, as a note after it says, is not sent again, nor its words; the
 * message's other answers are. */
export function unansweredIn(
  messages: readonly ChatMessage[],
  asking?: ChatMessage,
): Unanswered {
  const learnersAfter = (isAnswer: (message: ChatMessage) => boolean) => {
    const since = messages.slice(messages.findLastIndex(isAnswer) + 1);
    return since.flatMap((message, index) =>
      message.sender === "user" && message.id !== asking?.id
        ? [{ message, added: pathAdded(since, index) }]
        : [],
    );
  };
  return {
    texts: learnersAfter(isReply)
      .filter(({ added }) => !added)
      .map(({ message }) => message.content),
    calls: learnersAfter(isCompletedReply).flatMap(({ message, added }) =>
      answeringCallsOf(message).filter(
        (call) => !(added && call.params.name === ANSWER_PATH),
      ),
    ),
  };
}

/** Whether the learner's message at `index` chose a path and the app noted it added, before their
 * next message. */
function pathAdded(since: readonly ChatMessage[], index: number): boolean {
  if (
    !answeringCallsOf(since[index]).some((c) => c.params.name === ANSWER_PATH)
  )
    return false;
  const rest = since.slice(index + 1);
  const next = rest.findIndex((message) => message.sender === "user");
  return (next < 0 ? rest : rest.slice(0, next)).some(
    (message) => message.type === "complete",
  );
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
      modelContext: request.modelContext,
    },
    {
      signal: events.signal,
      onActivity: events.onActivity,
      onActions: (actions) => changes.hand(actions),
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
  { shown, asked }: { shown: StreamingMessage | null; asked?: ChatMessage },
  store: Store,
  t: Translate,
): Promise<void> {
  if (error instanceof TurnStopped) {
    await shown?.finish(null, { stopped: true });
    // Kept on the question, so a reload does not tell the learner it failed.
    if (asked) store.keepMetadata(asked.id, { stopped: true });
    return;
  }
  console.error("Tutor response failed:", error);
  // What streamed before the failure is kept as stopped: it is not a reply the turn completed.
  await shown?.finish(null, { stopped: true });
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
  if (error instanceof PlanChangeUnconfirmed)
    return t("chat.planChangeUnconfirmed");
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
