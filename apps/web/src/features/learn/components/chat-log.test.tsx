// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { appCall } from "@/lib/a2a/request-data";
import type { ChatMessage } from "@/lib/chat-db";
import { I18nContext } from "@/lib/i18n-context";
import { answersIn } from "../lib/card-answers";
import { groupTurns } from "../lib/chat-turns";
import { PATH_UI } from "../lib/path-card";
import { FORM_SHOWN } from "../lib/form-shown.fixture";

vi.mock("../ui-apps/app-frame", () => ({
  AppFrame: ({
    card,
  }: {
    card: {
      resourceUri: string;
      toolResult: { _meta?: { answered?: unknown } };
    };
  }) => (
    <div
      data-testid="card"
      data-answered={JSON.stringify(card.toolResult._meta?.answered ?? null)}
    >
      {card.resourceUri}
    </div>
  ),
}));
vi.mock("./chat-message", () => ({
  ChatMessageItem: ({ message }: { message: { content: string } }) => (
    <p>{message.content}</p>
  ),
  FailureNote: ({ text }: { text: string }) => <p role="alert">{text}</p>,
}));
vi.mock("./tutor-activity", () => ({
  TutorActivity: ({ tool }: { tool: string | null }) => (
    <p role="status">{tool}</p>
  ),
}));

const { ChatLog } = await import("./chat-log");

/** The learner's message from a card's button, carrying the answer its view had checked. */
const answering = (
  text: string,
  tool: string,
  args: Record<string, unknown>,
): ChatMessage => ({
  ...message("user", text),
  metadata: { appCalls: [appCall(tool, args)] },
});
const formAnswer = (className: string, course = "") =>
  answering("Continue", "answer_details", {
    country: "NG",
    className,
    course,
  });
const pathAnswer = () =>
  answering("Add to my plan (1)", "answer_path", {
    courses: [{ subject: "X", steps: [{ title: "Y", level: "Z" }] }],
  });

let n = 0;
const DETAILS_UI = "ui://graspy/details";

const message = (
  sender: "ai" | "user",
  content: string,
  resourceUri?: string,
): ChatMessage => ({
  id: `m${n++}`,
  threadId: "t",
  type: sender === "user" ? "user" : "system",
  content,
  timestamp: n,
  sender,
  ...(resourceUri
    ? {
        metadata: {
          card: {
            resourceUri,
            toolName: "x",
            toolInput: {},
            toolResult: {
              content: [],
              ...(resourceUri === PATH_UI
                ? {
                    structuredContent: {
                      paths: [
                        { subject: "X", steps: [{ title: "Y", level: "Z" }] },
                      ],
                    },
                  }
                : {}),
              ...(resourceUri === DETAILS_UI
                ? { structuredContent: FORM_SHOWN }
                : {}),
            },
          },
        },
      }
    : {}),
});

function shown(
  messages: ChatMessage[],
  note?: string,
  welcoming = false,
  compact = false,
  activity?: string | null,
) {
  const onRetry = vi.fn();
  const view = (now: ChatMessage[]) =>
    chatLog(now, onRetry, note, welcoming, compact, activity);
  const { rerender } = render(view(messages));
  return { onRetry, update: (now: ChatMessage[]) => rerender(view(now)) };
}

function chatLog(
  messages: ChatMessage[],
  onRetry: (message: ChatMessage) => void,
  note: string | undefined,
  welcoming: boolean,
  compact: boolean,
  activity: string | null | undefined,
) {
  const scroll = {
    listRef: { current: null },
    contentRef: { current: null },
    atEnd: true,
    liveTurn: null,
    reserve: 0,
    jumpToEnd: vi.fn(),
  };
  return (
    <I18nContext.Provider
      value={
        {
          t: (key: string) => key,
        } as unknown as React.ContextType<typeof I18nContext>
      }
    >
      <ChatLog
        scroll={scroll as never}
        ready
        turns={groupTurns(messages)}
        answers={answersIn(messages)}
        welcome="Welcome"
        note={note}
        welcoming={welcoming}
        compact={compact}
        hostFor={() => ({ toolCalled: vi.fn(), message: () => false })}
        activity={activity}
        changingPlan={false}
        onRetry={onRetry}
      />
    </I18nContext.Provider>
  );
}

afterEach(cleanup);

describe("the path cards in the chat", () => {
  it("shows a card the learner asked to change as replaced by the new one, and only the new one live", () => {
    shown([
      message("user", "real analysis"),
      message("ai", "Here is a path.", PATH_UI),
      message("user", "black holes are missing"),
      message("ai", "Here is the new path.", PATH_UI),
    ]);

    expect(screen.getAllByTestId("card")).toHaveLength(1);
    expect(screen.getByText("chat.pathReplaced")).toBeTruthy();
  });

  it("keeps every card of other kinds, and a path the learner answered", () => {
    shown([
      message("ai", "A path.", PATH_UI),
      pathAnswer(),
      message("ai", "A lesson.", "ui://graspy/start"),
      message("ai", "Another path.", PATH_UI),
    ]);

    expect(screen.getAllByTestId("card")).toHaveLength(3);
    expect(screen.queryByText("chat.pathReplaced")).toBeNull();
  });
});

describe("the About you form in the chat", () => {
  const FORM = "ui://graspy/details";

  it("is shown what the learner chose once their next message answers it", () => {
    shown([
      message("ai", "Tell me about you.", FORM),
      formAnswer("Undergraduate", "Law"),
    ]);

    expect(
      JSON.parse(screen.getByTestId("card").dataset.answered ?? "null"),
    ).toEqual({ country: "NG", className: "Undergraduate", course: "Law" });
  });

  it("is shown nothing chosen while the learner has not answered it", () => {
    shown([
      message("ai", "Tell me about you.", FORM),
      message("user", "Why do you ask?"),
    ]);

    expect(screen.getByTestId("card").dataset.answered).toBe("null");
  });
});

describe("the subjects card in the chat", () => {
  const SUBJECTS = "ui://graspy/subjects";

  it("is shown the subject the learner tapped once their next message answers it", () => {
    shown([
      message("ai", "I've saved your details.", SUBJECTS),
      message("user", "I want to learn: Biology."),
    ]);

    expect(
      JSON.parse(screen.getByTestId("card").dataset.answered ?? "null"),
    ).toEqual({ goal: "Biology" });
  });

  it("is shown the goal the learner typed, whatever it is", () => {
    shown([
      message("ai", "I've saved your details.", SUBJECTS),
      message("user", "I want to learn: quantum computing."),
    ]);

    expect(
      JSON.parse(screen.getByTestId("card").dataset.answered ?? "null"),
    ).toEqual({ goal: "quantum computing" });
  });

  it("is shown nothing chosen while the learner has not answered it", () => {
    shown([
      message("ai", "I've saved your details.", SUBJECTS),
      message("user", "Why do you ask?"),
    ]);

    expect(screen.getByTestId("card").dataset.answered).toBe("null");
  });

  it("keeps a form and a subjects card each with its own answer", () => {
    shown([
      message("ai", "Tell me about you.", "ui://graspy/details"),
      formAnswer("SS 1"),
      message("ai", "Saved.", SUBJECTS),
      message("user", "I want to learn: Biology."),
    ]);

    expect(
      screen
        .getAllByTestId("card")
        .map((card) => JSON.parse(card.dataset.answered ?? "null")),
    ).toEqual([
      { country: "NG", className: "SS 1", course: "" },
      { goal: "Biology" },
    ]);
  });
});

describe("the answer to a card", () => {
  const SUBJECTS = "ui://graspy/subjects";
  const FORM = "ui://graspy/details";
  const CHOICE = "ui://graspy/choice";

  it.each([
    ["the About you form", FORM, () => formAnswer("SS 3")],
    [
      "the subjects card",
      SUBJECTS,
      () => message("user", "I want to learn: Biology."),
    ],
    ["the path card", PATH_UI, pathAnswer],
  ])(
    "is not a message in the chat for %s, the card shows it",
    (_, uri, answer) => {
      const sent = answer();
      shown([message("ai", "Here.", uri), sent]);

      expect(screen.queryByText(sent.content)).toBeNull();
      expect(screen.getByTestId("card").dataset.answered).not.toBe("null");
    },
  );

  it.each([
    [
      "the About you form",
      FORM,
      "Country: Nigeria (NG). Class: SS 3.",
      { country: "NG", className: "SS 3", course: "" },
    ],
    [
      "the path card",
      PATH_UI,
      "Add to my plan:\nCourse: X\n- Y | Z",
      { off: [] },
    ],
  ])(
    "is read from the words a conversation kept from before %s answered by a call, only to show it",
    (_, uri, text, answered) => {
      shown([message("ai", "Here.", uri), message("user", text)]);

      expect(screen.queryByText(text, { normalizer: (t) => t })).toBeNull();
      expect(
        JSON.parse(screen.getByTestId("card").dataset.answered ?? "null"),
      ).toEqual(answered);
    },
  );

  it("is a message when its old words name nothing the path card showed", () => {
    const text = "Add to my plan:\nCourse: Chess\n- Openings | Beginner";

    shown([message("ai", "Here.", PATH_UI), message("user", text)]);

    expect(screen.getByText(text, { normalizer: (t) => t })).toBeTruthy();
    expect(screen.getByTestId("card").dataset.answered).toBe("null");
  });

  it("is not a message in the chat for a choice card, whose answer is an option", () => {
    const choice = message("ai", "Which?", CHOICE);
    choice.metadata!.card!.toolResult.structuredContent = {
      question: "Which?",
      options: ["JSS 1", "JSS 2"],
    };

    shown([choice, message("user", "JSS 2")]);

    expect(screen.queryByText("JSS 2")).toBeNull();
    expect(
      JSON.parse(screen.getByTestId("card").dataset.answered ?? "null"),
    ).toEqual({ option: "JSS 2" });
  });

  it("is a message when the learner typed the same words with no card to answer", () => {
    shown([message("ai", "Hello"), message("user", "I want to learn: AI.")]);

    expect(screen.getByText("I want to learn: AI.")).toBeTruthy();
  });

  it("leaves the learner's own words beside the card in the chat", () => {
    shown([
      message("ai", "Here.", SUBJECTS),
      message("user", "Something else, please"),
    ]);

    expect(screen.getByText("Something else, please")).toBeTruthy();
    expect(screen.getByTestId("card").dataset.answered).toBe("null");
  });

  it("leaves no empty turn where it was while the tutor has not yet begun", () => {
    shown([
      message("ai", "Here.", SUBJECTS),
      message("user", "I want to learn: Biology."),
    ]);

    expect(document.querySelectorAll("section[data-turn]")).toHaveLength(1);
  });

  it("is followed by the tutor's activity in a turn of its own", () => {
    shown(
      [
        message("ai", "Here.", SUBJECTS),
        message("user", "I want to learn: Biology."),
      ],
      undefined,
      false,
      false,
      "propose_path",
    );

    expect(screen.getByRole("status").textContent).toBe("propose_path");
    expect(document.querySelectorAll("section[data-turn]")).toHaveLength(2);
  });

  it("says it was not read and offers to send it again when the learner stopped its turn", () => {
    const answer = {
      ...message("user", "I want to learn: Biology."),
      metadata: { stopped: true },
    };
    const { onRetry } = shown([message("ai", "Here.", SUBJECTS), answer]);

    expect(screen.getByRole("alert").textContent).toBe("chat.notAnswered");
    fireEvent.click(screen.getByRole("button", { name: "chat.retry" }));
    expect(onRetry).toHaveBeenCalledWith(answer);
  });

  it("says nothing of a stopped turn once the tutor has said something", () => {
    shown([
      message("ai", "Here.", SUBJECTS),
      {
        ...message("user", "I want to learn: Biology."),
        metadata: { stopped: true },
      },
      message("ai", "Biology it"),
    ]);

    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("still offers to ask again when the tutor never read it", () => {
    const answer = message("user", "I want to learn: Biology.");
    const { onRetry } = shown([message("ai", "Here.", SUBJECTS), answer]);

    fireEvent.click(screen.getByRole("button", { name: "chat.retry" }));

    expect(screen.getByRole("alert").textContent).toBe("chat.notAnswered");
    expect(onRetry).toHaveBeenCalledWith(answer);
  });
});

describe("a conversation that opens on a question with no answer", () => {
  it("says the turn did not get through, which was shown once and not kept", () => {
    shown([
      message("ai", "Hello"),
      message("user", "I want to learn: Biology."),
    ]);

    expect(screen.getByRole("alert").textContent).toBe("chat.notAnswered");
  });

  it("offers to ask the question again as it was, without typing it", () => {
    const asked = message("user", "I want to learn: Biology.");
    const { onRetry } = shown([message("ai", "Hello"), asked]);

    fireEvent.click(screen.getByRole("button", { name: "chat.retry" }));

    expect(onRetry).toHaveBeenCalledWith(asked);
  });

  it("goes when the reply arrives", () => {
    const asked = message("user", "I want to learn: Biology.");
    const { update } = shown([message("ai", "Hello"), asked]);

    update([message("ai", "Hello"), asked, message("ai", "Biology it is.")]);

    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("button", { name: "chat.retry" })).toBeNull();
  });

  it("says nothing when the learner stopped the turn", () => {
    shown([
      message("ai", "Hello"),
      { ...message("user", "hi"), metadata: { stopped: true } },
    ]);

    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("button", { name: "chat.retry" })).toBeNull();
  });

  it("says nothing when the tutor answered", () => {
    shown([message("user", "hi"), message("ai", "Hello")]);

    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("the welcome", () => {
  it("is shown as a message only while nothing has been said, and never stays above what the learner sent", () => {
    const { update } = shown([]);
    expect(screen.getByText("Welcome")).toBeTruthy();

    update([message("user", "hi")]);

    expect(screen.queryByText("Welcome")).toBeNull();
  });
});

describe("the quiet line under the welcome", () => {
  it("is there while nothing has been said", () => {
    shown([], "Your chats stay on this device until you sign in.");

    expect(
      screen.getByText("Your chats stay on this device until you sign in."),
    ).toBeTruthy();
  });

  it("goes once the conversation has begun", () => {
    shown([message("user", "hi")], "Your chats stay on this device.");

    expect(screen.queryByText("Your chats stay on this device.")).toBeNull();
  });

  it("is not there when there is none to say", () => {
    shown([]);

    expect(screen.getByText("Welcome").nextElementSibling).toBeNull();
  });
});

describe("the welcome of an empty chat", () => {
  it("is the heading of the screen, not a bubble", () => {
    shown([], undefined, true);

    expect(screen.getByRole("heading", { name: "Welcome" })).toBeTruthy();
  });

  it("is outside the log, which announces replies", () => {
    shown([], "A note", true);

    const log = screen.getByRole("log");
    expect(log.contains(screen.getByRole("heading"))).toBe(false);
    expect(log.contains(screen.getByText("A note"))).toBe(false);
  });

  it("is a level 2 heading beside a lesson, which has its own level 1", () => {
    shown([], undefined, true, true);

    expect(screen.getByRole("heading", { level: 2 })).toBeTruthy();
    expect(screen.queryByRole("heading", { level: 1 })).toBeNull();
  });

  it("is no heading once there are messages", () => {
    shown([message("user", "hi")]);

    expect(screen.queryByRole("heading")).toBeNull();
  });
});
