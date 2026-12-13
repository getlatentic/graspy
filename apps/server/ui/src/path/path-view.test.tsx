// @vitest-environment jsdom
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import contract from "@/lib/card-contract.json";

type Created = {
  ontoolresult?: (params: unknown) => void;
  onhostcontextchanged?: (changed: object) => void;
  getHostContext: () => object;
  sendMessage: ReturnType<typeof vi.fn>;
  callServerTool: ReturnType<typeof vi.fn>;
};
const app: Created = {
  getHostContext: () => ({ theme: "light", locale: "en" }),
  sendMessage: vi.fn(),
  callServerTool: vi.fn(),
};
vi.mock("@modelcontextprotocol/ext-apps/react", () => ({
  useApp: ({ onAppCreated }: { onAppCreated: (created: Created) => void }) => {
    onAppCreated(app);
    return { app, error: null };
  },
}));

const { PathView } = await import("./path-view");

const PATH = contract.content["ui://graspy/path"];
const TWO_COURSES = {
  paths: [
    {
      subject: "Real analysis",
      goal: "Real analysis",
      steps: [
        { title: "Limits", level: "SS 3" },
        { title: "Sequences", level: "Undergraduate" },
        { title: "Series", level: "Undergraduate" },
      ],
    },
    {
      subject: "Quantum computing",
      goal: "Quantum computing",
      steps: [{ title: "Qubits", level: "Undergraduate" }],
    },
  ],
};

const card = (content: object = PATH) => ({
  content: [{ type: "text", text: "A learning path" }],
  structuredContent: content,
  _meta: { viewUUID: "c".repeat(32) },
});

/** The two-course card as the host shows it once the conversation holds the learner's answer. */
const answeredAs = (off: string[]) => ({
  ...card(TWO_COURSES),
  _meta: { viewUUID: "c".repeat(32), answered: { off } },
});

function open(result: unknown = card()) {
  render(<PathView />);
  act(() => app.ontoolresult?.(result));
}

/** An answered card is each course with the topics added under it, and nothing to press. */
function expectAdded(added: Record<string, string[]>) {
  for (const [course, topics] of Object.entries(added)) {
    const term = screen.getByText(course);
    expect(term.tagName).toBe("DT");
    const lines: string[] = [];
    for (
      let line = term.nextElementSibling;
      line?.tagName === "DD";
      line = line.nextElementSibling
    )
      lines.push(line.textContent ?? "");
    expect(lines).toEqual(topics);
  }
  expect(screen.queryByRole("checkbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
}

const row = (title: string) =>
  screen.getByRole("checkbox", { name: new RegExp(title) }) as HTMLInputElement;
const add = () =>
  screen.getByRole("button", { name: /Add to my plan/ }) as HTMLButtonElement;
/** A press, with the microtasks of the host's answer settled before it returns. */
const press = (element: HTMLElement) =>
  act(async () => {
    fireEvent.click(element);
  });
const sent = () => app.sendMessage.mock.calls[0][0].content[0].text as string;
/** The courses the card sent the server as its answer. */
const answered = () => app.callServerTool.mock.calls[0][0];

beforeEach(() => {
  localStorage.clear();
  app.sendMessage = vi.fn().mockResolvedValue({});
  app.callServerTool = vi.fn().mockResolvedValue({
    content: [{ type: "text", text: "They chose on the path card." }],
  });
});
afterEach(cleanup);

describe("the path card", () => {
  it("shows nothing for a result that is not a path", () => {
    open(card({ paths: [] }));

    expect(screen.queryByRole("form")).toBeNull();
  });

  it("lists each course with every topic on, and says how many will be added", () => {
    open(card(TWO_COURSES));

    expect(screen.getAllByRole("checkbox")).toHaveLength(4);
    expect(
      screen
        .getAllByRole("checkbox")
        .every((box) => (box as HTMLInputElement).checked),
    ).toBe(true);
    expect(add().textContent).toBe("Add to my plan (4)");
    expect(screen.getByText("Real analysis")).toBeTruthy();
    expect(screen.getByText("Quantum computing")).toBeTruthy();
  });

  it("sends only the topics left on, each course with its levels, when the learner adds", async () => {
    open(card(TWO_COURSES));

    fireEvent.click(row("Sequences"));
    expect(add().textContent).toBe("Add to my plan (3)");
    await press(add());

    expect(answered()).toEqual({
      name: "answer_path",
      arguments: {
        courses: [
          {
            subject: "Real analysis",
            steps: [
              { title: "Limits", level: "SS 3" },
              { title: "Series", level: "Undergraduate" },
            ],
          },
          {
            subject: "Quantum computing",
            steps: [{ title: "Qubits", level: "Undergraduate" }],
          },
        ],
      },
    });
    expect(app.sendMessage).toHaveBeenCalledOnce();
    expect(sent()).toBe("Add to my plan (3)");
  });

  it("sends no message when the server refuses the answer, and can be pressed again", async () => {
    app.callServerTool = vi
      .fn()
      .mockResolvedValue({ isError: true, content: [] });
    open(card(TWO_COURSES));

    await press(add());

    expect(app.sendMessage).not.toHaveBeenCalled();
    expect(screen.getByRole("status")).toBeTruthy();
    expect(add().disabled).toBe(false);
  });

  it("leaves a course out of the answer when none of its topics is kept", async () => {
    open(card(TWO_COURSES));

    fireEvent.click(row("Qubits"));
    await press(add());

    expect(app.sendMessage).toHaveBeenCalledOnce();
    expect(
      answered().arguments.courses.map((c: { subject: string }) => c.subject),
    ).toEqual(["Real analysis"]);
  });

  it("cannot add with no topic chosen", () => {
    open(card(TWO_COURSES));

    for (const box of screen.getAllByRole("checkbox")) fireEvent.click(box);

    expect(add().disabled).toBe(true);
    fireEvent.click(add());
    expect(app.sendMessage).not.toHaveBeenCalled();
  });

  it("sends the answer once, and then shows what was chosen and cannot be changed", async () => {
    open(card(TWO_COURSES));
    fireEvent.click(row("Series"));

    await act(async () => {
      fireEvent.click(add());
      fireEvent.click(add());
    });

    expect(app.callServerTool).toHaveBeenCalledOnce();
    expect(app.sendMessage).toHaveBeenCalledOnce();
    expectAdded({
      "Real analysis": ["Limits", "Sequences"],
      "Quantum computing": ["Qubits"],
    });
  });

  it("stays as it was, with a word, when the host does not take the message", async () => {
    app.sendMessage = vi.fn().mockResolvedValue({ isError: true });
    open(card(TWO_COURSES));

    await press(add());

    expect(screen.getByRole("status")).toBeTruthy();
    expect(add().disabled).toBe(false);
    expect(row("Limits").disabled).toBe(false);
  });

  it("asks what is missing in a field, and sends it as the learner's message", async () => {
    open(card(TWO_COURSES));

    fireEvent.click(screen.getByRole("button", { name: "Something missing?" }));
    const field = screen.getByRole("textbox") as HTMLTextAreaElement;
    expect(
      (screen.getByRole("button", { name: "Send" }) as HTMLButtonElement)
        .disabled,
    ).toBe(true);
    fireEvent.change(field, { target: { value: "  Black holes  " } });
    await press(screen.getByRole("button", { name: "Send" }));

    expect(app.sendMessage).toHaveBeenCalledOnce();
    expect(sent()).toBe("Please change the path: Black holes");
    // The card stays the learner's until a new one comes of it: if the tutor makes none, it is
    // still there to use, and nothing of it is kept as answered.
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(add().disabled).toBe(false);
    expect(row("Limits").disabled).toBe(false);
    expect(
      localStorage.getItem(`graspy.path.${"c".repeat(32)}`) ?? "",
    ).not.toContain('"sent":true');
  });

  it("can still be added after what was missing was said and no new card came", async () => {
    open(card(TWO_COURSES));
    fireEvent.click(screen.getByRole("button", { name: "Something missing?" }));
    fireEvent.change(screen.getByRole("textbox"), {
      target: { value: "more" },
    });
    await press(screen.getByRole("button", { name: "Send" }));

    await press(add());

    expect(app.sendMessage).toHaveBeenCalledTimes(2);
    expect(app.sendMessage.mock.calls[1][0].content[0].text).toBe(
      "Add to my plan (4)",
    );
    expect(app.callServerTool).toHaveBeenCalledOnce();
  });

  it("limits what can be said to a sentence or two", () => {
    open(card(TWO_COURSES));

    fireEvent.click(screen.getByRole("button", { name: "Something missing?" }));
    fireEvent.change(screen.getByRole("textbox"), {
      target: { value: "x".repeat(900) },
    });

    expect(
      (screen.getByRole("textbox") as HTMLTextAreaElement).value,
    ).toHaveLength(300);
  });

  it("shows the topics the conversation says were added, though the view kept nothing", () => {
    open(answeredAs(["0:1"]));

    expectAdded({
      "Real analysis": ["Limits", "Series"],
      "Quantum computing": ["Qubits"],
    });
  });

  it("shows the answer the conversation holds when it arrives after the card opened, as when the learner typed it", () => {
    open(card(TWO_COURSES));
    expect(add().disabled).toBe(false);

    act(() => app.ontoolresult?.(answeredAs(["0:1", "0:2"])));

    expectAdded({
      "Real analysis": ["Limits"],
      "Quantum computing": ["Qubits"],
    });
  });

  it("leaves a course out of the answer when none of its topics was added", () => {
    open(answeredAs(["0:0", "0:1", "0:2"]));

    expectAdded({ "Quantum computing": ["Qubits"] });
    expect(screen.queryByText("Real analysis")).toBeNull();
  });

  it("moves the focus to the answer when the card is answered, and takes none when opened answered", async () => {
    open(card(TWO_COURSES));
    add().focus();

    await act(async () => {
      fireEvent.click(add());
    });

    expect(document.activeElement).toBe(
      screen.getAllByRole("term")[0].closest("dl"),
    );
    cleanup();
    open(answeredAs([]));
    expect(document.activeElement).toBe(document.body);
  });

  it("shows an answered card as answered when it is opened again", () => {
    localStorage.setItem(
      `graspy.path.${"c".repeat(32)}`,
      JSON.stringify({ off: ["0:1"], sent: true }),
    );

    open(card(TWO_COURSES));

    expectAdded({
      "Real analysis": ["Limits", "Series"],
      "Quantum computing": ["Qubits"],
    });
  });
});
