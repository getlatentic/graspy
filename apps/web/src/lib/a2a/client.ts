import {
  ClientFactory,
  ClientFactoryOptions,
  DefaultAgentCardResolver,
  JsonRpcTransportFactory,
  createAuthenticatingFetchWithRetry,
} from "@a2a-js/sdk/client";
import type { AuthenticationHandler, Client } from "@a2a-js/sdk/client";
import { A2A_BASE_URL } from "@/lib/env";
import {
  ApiError,
  UNREADABLE_ANSWER,
  toApiError,
  toNetworkError,
} from "@/lib/api/errors";
import { chatTokens } from "@/lib/api/chat-session";
import {
  activityOf,
  agentData,
  earlyActionsOf,
  agentText,
  NO_DATA,
  ROLE_AGENT,
  type ReplyData,
  type TutorAction,
} from "./reply-data";
import { messageParts, type AppCallRequest } from "./request-data";
import { rpcFailureIn, sdkFailure } from "./rpc-errors";

// The wire format is protobuf-derived (numeric roles, `{content: {$case, value}}`
// parts); this folder is the only place that shape is known.
const ROLE_USER = 1;
const STATE_COMPLETED = 3;

// The agent card lives at the origin root and carries the RPC URL itself.
const DISCOVERY_ORIGIN = new URL(A2A_BASE_URL).origin;

// An expired session token is re-minted inside the transport, not surfaced as a failed turn.
const authentication: AuthenticationHandler = {
  headers: async () => ({ Authorization: `Bearer ${await chatTokens.get()}` }),
  shouldRetryWithHeaders: async (_request, response) =>
    response.status === 401
      ? { Authorization: `Bearer ${await chatTokens.refresh()}` }
      : undefined,
};

const authenticatingFetch = createAuthenticatingFetchWithRetry(
  fetch,
  authentication,
);

// The SDK reports an HTTP answer as a plain Error with the status only in its text, and drops
// a JSON-RPC error's code: thrown here, each keeps what it says.
async function answeredFetch(
  input: RequestInfo | URL,
  init?: RequestInit,
): Promise<Response> {
  const response = await authenticatingFetch(input, init);
  if (!response.ok) throw await toApiError(response);
  if (response.headers.get("Content-Type")?.includes("json")) {
    const body: unknown = await response
      .clone()
      .json()
      .catch(() => null);
    const failure = rpcFailureIn(body);
    if (failure) throw failure;
  }
  return response;
}

const factoryOptions = ClientFactoryOptions.createFrom(
  ClientFactoryOptions.default,
  {
    transports: [new JsonRpcTransportFactory({ fetchImpl: answeredFetch })],
    cardResolver: new DefaultAgentCardResolver({ fetchImpl: answeredFetch }),
  },
);

/** A rejected fetch is a NetworkError and an HTTP answer an ApiError already; anything else
 * the SDK threw is a JSON-RPC error or an answer it could not read. */
function tutorFailure(cause: unknown): ApiError {
  if (cause instanceof ApiError || cause instanceof TypeError) {
    return toNetworkError(cause);
  }
  return cause instanceof Error
    ? sdkFailure(cause)
    : new ApiError(String(cause), UNREADABLE_ANSWER);
}

let client: Promise<Client> | null = null;

function getClient(): Promise<Client> {
  client ??= new ClientFactory(factoryOptions)
    .createFromUrl(DISCOVERY_ORIGIN)
    .catch((cause) => {
      client = null;
      throw tutorFailure(cause);
    });
  return client;
}

/** Sent as message metadata so the message text stays the learner's own words. */
export interface LearnerContext {
  country?: string;
  /** The ISO code, which finds the country's classes. */
  countryCode?: string;
  /** Where the device guesses the learner is, sent while they have not said their country: the
   * server starts its form on its own idea of it, and on this only when it has none. */
  deviceCountry?: string;
  /** The learner's plan has no subjects yet, as one made for the try link's chat. */
  emptyPlan?: boolean;
  language?: string;
  /** The plan's own language, which a lesson made before languages could be asked for is in. */
  planLanguage?: string;
  /** The language the About you form starts on: the one asked for in the chat, else the saved one
   * of a signed-in learner, else the device's. */
  formLanguage?: string;
  gradeLevel?: string;
  subject?: string;
  subjectSlug?: string;
  topic?: string;
  topics?: string[];
  subjects?: { name: string; slug: string }[];
  planId?: string;
}

export interface TutorReply extends ReplyData {
  text: string;
  contextId?: string;
  /** The learner stopped the turn: the text is the words it had written. */
  stopped?: boolean;
}

export interface TurnListener {
  onDelta?: (text: string) => void;
  /** What streamed is withdrawn: the tutor is writing the answer again. */
  onRestart?: () => void;
  onActivity?: (tool: string | null) => void;
  /** What the learner's own answer changes in their plan, sent before the answer: the app carries
   * it out then. The finished reply carries the same actions again. */
  onActions?: (actions: TutorAction[]) => void;
  /** The connection to the turn is down, and opened again when it can be. */
  onReconnecting?: (reconnecting: boolean) => void;
  /** Aborting stops the turn: askAgent rejects with TurnStopped, and askTutor resolves with the words
   * the turn had. */
  signal?: AbortSignal;
}

export class TurnStopped extends Error {
  constructor() {
    super("The learner stopped the tutor");
    this.name = "TurnStopped";
  }
}

export interface TutorTurn {
  text: string;
  contextId?: string;
  learner?: LearnerContext;
  appCalls?: AppCallRequest[];
  /** The learner's earlier messages whose turns failed, oldest first. */
  unanswered?: string[];
  /** What the cards last asked to keep in the tutor's context. */
  modelContext?: string;
}

/** The stream is a preview; the resolved reply's text replaces what streamed. */
export async function askAgent(
  turn: TutorTurn,
  listener: TurnListener = {},
): Promise<TutorReply> {
  let heard = false;
  const heeded: TurnListener = {
    ...listener,
    onDelta: (delta) => {
      heard = true;
      listener.onDelta?.(delta);
    },
  };
  try {
    return await askOnce(turn, heeded);
  } catch (error) {
    // One silent retry for a gateway blip, unless words already showed: a rerun would repeat them.
    if (!(error instanceof ApiError) || !error.retryable || heard) throw error;
    await new Promise((resolve) => setTimeout(resolve, 600));
    return askOnce(turn, heeded);
  }
}

interface Heard {
  answer: string;
  data: ReplyData;
  thread: string | undefined;
  finished: boolean;
  streamed: boolean;
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type EventValue = any;

function keepSaid(heard: Heard, message: EventValue) {
  const said = agentText(message);
  if (!said.trim()) return;
  heard.answer = said;
  heard.data = agentData(message);
}

type OnEvent = (
  value: EventValue,
  heard: Heard,
  listener: TurnListener,
) => void;

const ON_EVENT = new Map<string, OnEvent>(
  Object.entries({
    task: (value, heard) => {
      heard.thread = value?.contextId ?? heard.thread;
    },
    artifactUpdate: (value, heard, listener) => {
      const piece = agentText({
        role: ROLE_AGENT,
        parts: value?.artifact?.parts,
      });
      // A2A replaces an artifact sent without append, withdrawing what showed.
      if (value?.append === false && heard.streamed) listener.onRestart?.();
      if (!piece) return;
      heard.streamed = true;
      listener.onDelta?.(piece);
    },
    statusUpdate: (value, heard, listener) => {
      const status = value?.status;
      if (status?.state === STATE_COMPLETED) heard.finished = true;
      const tool = activityOf(status?.message);
      if (tool) listener.onActivity?.(tool);
      const early = earlyActionsOf(status?.message);
      if (early.length > 0) listener.onActions?.(early);
      keepSaid(heard, status?.message);
    },
    message: (value, heard) => keepSaid(heard, value),
  } satisfies Record<string, OnEvent>),
);

function requestOf({
  text,
  contextId,
  learner,
  appCalls,
  unanswered,
  modelContext,
}: TutorTurn) {
  return {
    message: {
      messageId: crypto.randomUUID(),
      role: ROLE_USER,
      parts: messageParts(text, { calls: appCalls, unanswered, modelContext }),
      ...(contextId ? { contextId } : {}),
      ...(learner ? { metadata: { learner } } : {}),
    },
  };
}

async function askOnce(
  turn: TutorTurn,
  listener: TurnListener,
): Promise<TutorReply> {
  const agent = await getClient();
  const heard: Heard = {
    answer: "",
    data: NO_DATA,
    thread: turn.contextId,
    finished: false,
    streamed: false,
  };

  try {
    for await (const event of agent.sendMessageStream(
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      requestOf(turn) as any,
      { signal: listener.signal },
    )) {
      const payload = (
        event as { payload?: { $case: string; value: EventValue } }
      ).payload;
      if (payload)
        ON_EVENT.get(payload.$case)?.(payload.value, heard, listener);
    }
  } catch (cause) {
    if (listener.signal?.aborted) throw new TurnStopped();
    throw tutorFailure(cause);
  }

  if (!heard.answer.trim() && !heard.finished) {
    throw new ApiError("The tutor stopped before answering", UNREADABLE_ANSWER);
  }
  return { text: heard.answer.trim(), contextId: heard.thread, ...heard.data };
}
