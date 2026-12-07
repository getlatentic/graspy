import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { TutorAction } from "@/lib/a2a/reply-data";
import { appCall, type AppCallRequest } from "@/lib/a2a/request-data";
import {
  TurnStopped,
  type TutorReply,
  type TutorTurn,
  type TurnListener,
} from "@/lib/a2a/client";
import { ApiError } from "@/lib/api/errors";
import {
  inOrder,
  type ChatMessage,
  type NewChatMessage,
  type ThreadScope,
} from "@/lib/chat-db";
import en from "@/locales/en.json";
import { MessageStore } from "./message-store";
import { PLAN_HOLD_MS } from "./plan-changes";
import { runTurn, type TurnDeps } from "./tutor-turn";

const SCOPE: ThreadScope = {
  kind: "topic",
  planId: "plan-1",
  subjectSlug: "mathematics",
  topic: "Fractions",
};
const THREAD = {
  id: "thread-1",
  scope: SCOPE,
  createdAt: 0,
  updatedAt: 0,
};

const t = (key: string) =>
  key
    .split(".")
    .reduce<unknown>(
      (value, part) => (value as Record<string, unknown>)[part],
      en,
    ) as string;

let saved = 0;
const save = async (message: NewChatMessage): Promise<ChatMessage> => ({
  ...message,
  id: `saved-${++saved}`,
  timestamp: saved,
});

function turnWith(
  ask: (turn: TutorTurn, listener: TurnListener) => Promise<TutorReply>,
  carryOut: TurnDeps["carryOut"] = async () => {},
) {
  const messages = new MessageStore({
    load: async () => [],
    save,
    saveMetadata: async () => {},
  });
  const deps: TurnDeps = {
    store: messages,
    ensureThread: async () => THREAD,
    recordTurn: async () => {},
    learnerFor: async () => ({ topic: "Fractions" }),
    carryOut,
    ask: (turn, listener = {}) => ask(turn, listener),
    save,
  };
  const run = (
    text: string,
    retryOf?: ChatMessage,
    beside: { calls?: AppCallRequest[]; modelContext?: string } = {},
  ) =>
    runTurn({ text, scope: SCOPE, t, retryOf, ...beside }, deps, {
      signal: new AbortController().signal,
      onThread: () => {},
      onActivity: () => {},
    });
  return { run, messages, shown: () => messages.messagesOf(THREAD.id) };
}

const REPLY: TutorReply = {
  text: "0.375",
  contextId: "context-1",
  followUps: ["Try another?"],
  actions: [],
  cards: [
    {
      resourceUri: "ui://graspy/practice",
      toolName: "give_practice",
      toolInput: { question: "3/8 as a decimal?" },
      toolResult: { content: [] },
    },
  ],
};

beforeEach(() => {
  vi.stubGlobal("requestAnimationFrame", (flush: () => void) => {
    queueMicrotask(flush);
    return 1;
  });
  vi.stubGlobal("cancelAnimationFrame", () => {});
  vi.spyOn(console, "error").mockImplementation(() => {});
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("a turn with the tutor", () => {
  it("keeps the question and the answer, with its follow-ups and card", async () => {
    const turn = turnWith(async (_, listener) => {
      listener.onDelta?.("0.3");
      listener.onDelta?.("75");
      return REPLY;
    });

    await turn.run("What is 3/8?");

    expect(turn.shown().map((m) => [m.sender, m.content])).toEqual([
      ["user", "What is 3/8?"],
      ["ai", "0.375"],
    ]);
    expect(turn.shown()[1].metadata).toEqual({
      followUps: ["Try another?"],
      card: REPLY.cards[0],
    });
  });

  it("says, when a visitor with no account is past the limits, to sign in, and offers it", async () => {
    const turn = turnWith(async () => {
      throw new ApiError("limit", 429, {
        detail: { error: "limit", code: "try_limit" },
      });
    });

    await turn.run("What is 3/8?");

    expect(turn.shown().map((m) => [m.type, m.content])).toEqual([
      ["user", "What is 3/8?"],
      ["error", "Sign in to keep going."],
    ]);
    expect(turn.shown()[1].metadata).toEqual({ signInOffer: "continue" });
  });

  it("does not take that limit for a blip a retry may pass, as it does a plain 429", () => {
    const limit = new ApiError("limit", 429, { detail: { code: "try_limit" } });

    expect(limit.retryable).toBe(false);
    expect(new ApiError("busy", 429).retryable).toBe(true);
  });

  it.each([
    [0, en.chat.temporaryProblem],
    [400, en.chat.tutorError],
  ])(
    "says a failure with status %i in the conversation",
    async (status, said) => {
      const turn = turnWith(async () => {
        throw new ApiError("Failed", status);
      });

      await turn.run("What is 3/8?");

      expect(turn.shown().map((m) => [m.type, m.content])).toEqual([
        ["user", "What is 3/8?"],
        ["error", said],
      ]);
    },
  );

  it("withdraws what streamed when the tutor writes the answer again", async () => {
    let shownBeforeEnd = "";
    const turn = turnWith(async (_, listener) => {
      listener.onDelta?.("| Example (------");
      listener.onRestart?.();
      listener.onDelta?.("Place value is ");
      await new Promise((resolve) => setTimeout(resolve));
      shownBeforeEnd = turn.shown()[1].content;
      throw new TurnStopped();
    });

    await turn.run("Explain place value");

    expect(shownBeforeEnd).toBe("Place value is ");
    expect(turn.shown()[1].content).toBe("Place value is");
  });

  it("keeps the words of a turn the learner stopped, marked stopped", async () => {
    const turn = turnWith(async () => ({
      ...REPLY,
      text: "Place value is",
      followUps: [],
      cards: [],
      stopped: true,
    }));

    await turn.run("Explain place value");

    expect(turn.shown()[1].content).toBe("Place value is");
    expect(turn.shown()[1].metadata).toEqual({ followUps: [], stopped: true });
  });
});

describe("a turn the learner stops before any words", () => {
  it("is marked stopped on the question, so a reload does not say it failed", async () => {
    const turn = turnWith(async () => {
      throw new TurnStopped();
    });

    await turn.run("Explain place value");

    expect(turn.shown().map((m) => [m.sender, m.metadata?.stopped])).toEqual([
      ["user", true],
    ]);
  });

  it("is kept in storage with the question", async () => {
    const saveMetadata = vi.fn(async () => {});
    const messages = new MessageStore({
      load: async () => [],
      save,
      saveMetadata,
    });
    const asked = await messages.addMessage({
      threadId: THREAD.id,
      type: "user",
      content: "Explain place value",
      sender: "user",
    });

    messages.keepMetadata(asked.id, { stopped: true });

    expect(saveMetadata).toHaveBeenCalledWith(
      asked.id,
      { stopped: true },
      expect.any(Number),
    );
  });

  it("is not marked when the turn failed, which the learner may ask again", async () => {
    const turn = turnWith(async () => {
      throw new ApiError("Failed", 0);
    });

    await turn.run("Explain place value");

    expect(turn.shown()[0].metadata?.stopped).toBeUndefined();
  });
});

describe("asking again a question the tutor never read", () => {
  it("sends the same words, adds no second question, and keeps the reply", async () => {
    let attempt = 0;
    let sent: { text: string; unanswered?: string[] } | undefined;
    const turn = turnWith(async (asked) => {
      attempt += 1;
      if (attempt === 1) throw new ApiError("Failed", 0);
      sent = asked;
      return { ...REPLY, cards: [] };
    });
    await turn.run("I want to learn: Biology.");
    const [question] = turn.shown();

    await turn.run(question.content, question);

    expect(sent?.text).toBe("I want to learn: Biology.");
    expect(sent?.unanswered).toEqual([]);
    expect(
      turn
        .shown()
        .filter((m) => m.type !== "error")
        .map((m) => [m.sender, m.content]),
    ).toEqual([
      ["user", "I want to learn: Biology."],
      ["ai", "0.375"],
    ]);
  });

  it("still tells the tutor of earlier questions it never read", async () => {
    let attempt = 0;
    let unanswered: string[] | undefined;
    const turn = turnWith(async (asked) => {
      attempt += 1;
      if (attempt < 3) throw new ApiError("Failed", 0);
      unanswered = asked.unanswered;
      return { ...REPLY, cards: [] };
    });
    await turn.run("What is a fraction?");
    await turn.run("I want to learn: Biology.");
    const question = turn.shown().findLast((m) => m.sender === "user");

    await turn.run("I want to learn: Biology.", question);

    expect(unanswered).toEqual(["What is a fraction?"]);
  });
});

const ADD: TutorAction = {
  type: "add_paths",
  paths: [
    {
      subject: "Artificial Intelligence",
      goal: "Artificial Intelligence",
      slug: "artificial-intelligence",
      steps: [{ title: "Introduction", level: "SS 3" }],
    },
  ],
};
const OPEN: TutorAction = {
  type: "open_subject",
  subjectSlug: "mathematics",
  subject: "Mathematics",
};

/** What the app does for a plan change: says so in a note, as use-plan-changes does. */
function noting(turn: () => ReturnType<typeof turnWith>, wait?: Promise<void>) {
  const carried: TutorAction[][] = [];
  const carryOut: TurnDeps["carryOut"] = async (actions, thread) => {
    carried.push([...actions]);
    await wait;
    await turn().messages.addMessage({
      threadId: thread.id,
      type: "complete",
      content: `Added ${actions.map((a) => a.type).join(", ")}.`,
      sender: "ai",
    });
  };
  return { carried, carryOut };
}

describe("a turn whose answer changes the plan", () => {
  it("says so in a note right after the learner's words, before the tutor's", async () => {
    let turn: ReturnType<typeof turnWith>;
    const { carried, carryOut } = noting(() => turn);
    turn = turnWith(async (_, listener) => {
      listener.onActions?.([ADD]);
      listener.onDelta?.("We'll begin ");
      listener.onDelta?.("with Introduction.");
      return {
        ...REPLY,
        text: "We'll begin with Introduction.",
        actions: [ADD],
      };
    }, carryOut);

    await turn.run("Add to my plan: Artificial Intelligence (1)");

    expect(turn.shown().map((m) => [m.type, m.content])).toEqual([
      ["user", "Add to my plan: Artificial Intelligence (1)"],
      ["complete", "Added add_paths."],
      ["system", "We'll begin with Introduction."],
    ]);
    expect(carried).toEqual([[ADD]]);
  });

  it("keeps that order when the conversation is read again, which sorts by time", async () => {
    let turn: ReturnType<typeof turnWith>;
    const { carryOut } = noting(() => turn);
    turn = turnWith(async (_, listener) => {
      listener.onActions?.([ADD]);
      listener.onDelta?.("Starting.");
      return { ...REPLY, text: "Starting.", actions: [ADD], cards: [] };
    }, carryOut);

    await turn.run("Add to my plan: Artificial Intelligence (1)");

    expect(
      [...turn.shown()].sort(inOrder).map((message) => message.type),
    ).toEqual(["user", "complete", "system"]);
  });

  it("keeps the order when the plan takes longer to change than the tutor to speak", async () => {
    let turn: ReturnType<typeof turnWith>;
    let release = () => {};
    const slow = new Promise<void>((resolve) => (release = resolve));
    const { carryOut } = noting(() => turn, slow);
    let spoke: () => void = () => {};
    const heard = new Promise<void>((resolve) => (spoke = resolve));
    turn = turnWith(async (_, listener) => {
      listener.onActions?.([ADD]);
      listener.onDelta?.("Starting.");
      spoke();
      await slow;
      return { ...REPLY, text: "Starting.", actions: [ADD] };
    }, carryOut);

    const running = turn.run("Add to my plan: Artificial Intelligence (1)");
    await heard;
    await new Promise((resolve) => setTimeout(resolve));
    expect(turn.shown().map((m) => m.sender)).toEqual(["user"]);
    release();
    await running;

    expect(turn.shown().map((m) => m.type)).toEqual([
      "user",
      "complete",
      "system",
    ]);
  });

  it("carries out each action once, those that come only with the reply at its end", async () => {
    let turn: ReturnType<typeof turnWith>;
    const { carried, carryOut } = noting(() => turn);
    turn = turnWith(async (_, listener) => {
      listener.onActions?.([ADD]);
      listener.onActions?.([ADD]);
      return { ...REPLY, actions: [OPEN, ADD], cards: [] };
    }, carryOut);

    await turn.run("Add to my plan: Artificial Intelligence (1)");

    expect(carried).toEqual([[ADD], [OPEN]]);
  });

  it("carries out the actions of a reply that sent none early, as before", async () => {
    let turn: ReturnType<typeof turnWith>;
    const { carried, carryOut } = noting(() => turn);
    turn = turnWith(
      async () => ({ ...REPLY, actions: [OPEN], cards: [] }),
      carryOut,
    );

    await turn.run("Open maths");

    expect(carried).toEqual([[OPEN]]);
  });

  it("keeps the answer once and says it failed when the plan could not be changed", async () => {
    const turn = turnWith(
      async (_, listener) => {
        listener.onActions?.([ADD]);
        listener.onDelta?.("Starting.");
        return { ...REPLY, text: "Starting.", actions: [ADD], cards: [] };
      },
      async () => {
        throw new Error("The plan was not kept");
      },
    );

    await turn.run("Add to my plan: Artificial Intelligence (1)");

    expect(turn.shown().map((m) => m.type)).toEqual([
      "user",
      "system",
      "error",
    ]);
  });

  it("does not ask again for a path the app already added when the tutor's turn failed", async () => {
    let turn: ReturnType<typeof turnWith>;
    const { carried, carryOut } = noting(() => turn);
    const sent: TutorTurn[] = [];
    let attempt = 0;
    turn = turnWith(async (asked, listener) => {
      attempt += 1;
      if (attempt === 1) {
        listener.onActions?.([ADD]);
        throw new ApiError("Failed", 0);
      }
      sent.push(asked);
      return { ...REPLY, cards: [] };
    }, carryOut);

    await turn.run(PATH_ANSWER, undefined, { calls: [PATH_CALL] });
    await turn.run("Hello?");

    expect(sent.map((asked) => [asked.unanswered, asked.appCalls])).toEqual([
      [[], []],
    ]);
    expect(carried).toEqual([[ADD]]);
    expect(turn.shown().filter((m) => m.type === "complete")).toHaveLength(1);
  });

  it.each([
    ["path", PATH_ANSWER, () => PATH_CALL],
    ["form", "Continue", () => DETAILS_CALL],
  ])(
    "sends a %s answer whose turn failed again with the next message, after its taps",
    async (_, text, call) => {
      const sent: TutorTurn[] = [];
      let attempt = 0;
      const turn = turnWith(async (asked) => {
        attempt += 1;
        if (attempt === 1) throw new ApiError("Failed", 0);
        sent.push(asked);
        return { ...REPLY, cards: [] };
      });
      const tap = appCall("answer_practice", { chosenIndex: 1 });

      await turn.run(text, undefined, { calls: [call()] });
      await turn.run("Hello?", undefined, { calls: [tap] });

      expect(sent[0].unanswered).toEqual([text]);
      expect(sent[0].appCalls).toEqual([tap, call()]);
      const hello = turn.shown().find((m) => m.content === "Hello?");
      expect(hello?.metadata?.appCalls).toEqual([tap]);
    },
  );

  it("sends the message's own answer last, after a failed turn's answer, so it is the newest", async () => {
    const sent: TutorTurn[] = [];
    let attempt = 0;
    const turn = turnWith(async (asked) => {
      attempt += 1;
      if (attempt === 1) throw new ApiError("Failed", 0);
      sent.push(asked);
      return { ...REPLY, cards: [] };
    });
    const tap = appCall("answer_practice", { chosenIndex: 1 });
    const again = appCall("answer_details", {
      country: "SK",
      className: "Grade 8",
    });

    await turn.run("Continue", undefined, { calls: [DETAILS_CALL] });
    await turn.run("Continue", undefined, { calls: [again, tap] });

    expect(sent[0].appCalls).toEqual([tap, DETAILS_CALL, again]);
  });

  it("sends an answer again when the connection drops after the reply began, but not its words", async () => {
    const sent: TutorTurn[] = [];
    let attempt = 0;
    const turn = turnWith(async (asked, listener) => {
      attempt += 1;
      if (attempt === 1) {
        listener.onDelta?.("Thanks, let me");
        throw new ApiError("Failed", 0);
      }
      sent.push(asked);
      return { ...REPLY, cards: [] };
    });

    await turn.run("Continue", undefined, { calls: [DETAILS_CALL] });
    await turn.run("Hello?");

    const partial = turn.shown().find((m) => m.content === "Thanks, let me");
    expect(partial?.metadata).toEqual({ stopped: true });
    expect(sent[0].unanswered).toEqual([]);
    expect(sent[0].appCalls).toEqual([DETAILS_CALL]);
  });

  it("keeps the form answer of a message whose path the app added before its turn failed", async () => {
    let turn: ReturnType<typeof turnWith>;
    const { carryOut } = noting(() => turn);
    const sent: TutorTurn[] = [];
    let attempt = 0;
    turn = turnWith(async (asked, listener) => {
      attempt += 1;
      if (attempt === 1) {
        listener.onActions?.([ADD]);
        throw new ApiError("Failed", 0);
      }
      sent.push(asked);
      return { ...REPLY, cards: [] };
    }, carryOut);

    await turn.run(PATH_ANSWER, undefined, {
      calls: [PATH_CALL, DETAILS_CALL],
    });
    await turn.run("Hello?");

    expect(sent[0].unanswered).toEqual([]);
    expect(sent[0].appCalls).toEqual([DETAILS_CALL]);
  });

  it("tells the tutor what the cards keep in its context, with this message only", async () => {
    const sent: TutorTurn[] = [];
    const turn = turnWith(async (asked) => {
      sent.push(asked);
      return { ...REPLY, cards: [] };
    });

    await turn.run("Next", undefined, { modelContext: "On question 3 of 5." });
    await turn.run("And now?");

    expect(sent.map((asked) => asked.modelContext)).toEqual([
      "On question 3 of 5.",
      undefined,
    ]);
  });

  it("still tells the tutor of a question that no note followed", async () => {
    let turn: ReturnType<typeof turnWith>;
    const { carryOut } = noting(() => turn);
    let sent: string[] | undefined;
    let attempt = 0;
    turn = turnWith(async (asked) => {
      attempt += 1;
      if (attempt === 1) throw new ApiError("Failed", 0);
      sent = asked.unanswered;
      return { ...REPLY, cards: [] };
    }, carryOut);

    await turn.run("What is a fraction?");
    await turn.run("Hello?");

    expect(sent).toEqual(["What is a fraction?"]);
  });

  it("shows the tutor's words without waiting for ever for a plan write that stalls", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    const turn = turnWith(
      async (_, listener) => {
        listener.onActions?.([ADD]);
        listener.onDelta?.("Starting.");
        return { ...REPLY, text: "Starting.", actions: [ADD], cards: [] };
      },
      () => new Promise<void>(() => {}),
    );

    const running = turn.run(PATH_ANSWER);
    await vi.advanceTimersByTimeAsync(PLAN_HOLD_MS + 1);
    await running;

    expect(turn.shown().map((m) => [m.type, m.content])).toEqual([
      ["user", PATH_ANSWER],
      ["system", "Starting."],
      ["error", en.chat.planChangeUnconfirmed],
    ]);
  });
});

const PATH_ANSWER = "Add to my plan (1)";
const PATH_CALL = appCall("answer_path", {
  courses: [
    {
      subject: "Artificial Intelligence",
      steps: [{ title: "Introduction", level: "SS 3" }],
    },
  ],
});
const DETAILS_CALL = appCall("answer_details", {
  country: "NG",
  className: "SS 3",
});
