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
};
const app: Created = {
  getHostContext: () => ({ theme: "light", locale: "en" }),
  sendMessage: vi.fn(),
};
vi.mock("@modelcontextprotocol/ext-apps/react", () => ({
  useApp: ({ onAppCreated }: { onAppCreated: (created: Created) => void }) => {
    onAppCreated(app);
    return { app, error: null };
  },
}));

const { SubjectsView } = await import("./subjects-view");

const SUBJECTS = ["Mathematics", "English Language", "Biology"];
const CARD = {
  content: [{ type: "text", text: "Subjects" }],
  structuredContent: { subjects: SUBJECTS },
  _meta: { viewUUID: "b".repeat(32) },
};

function open(result: unknown = CARD, locale = "en") {
  app.getHostContext = () => ({ theme: "light", locale });
  render(<SubjectsView />);
  act(() => app.ontoolresult?.(result));
}

const withAnswer = (goal: string) => ({
  ...CARD,
  _meta: { ...CARD._meta, answered: { goal } },
});
const pressed = (name: string) =>
  screen.getByRole("button", { name }).getAttribute("aria-pressed");
const field = () => screen.getByRole("textbox") as HTMLInputElement;
const go = () =>
  screen.getByRole("button", { name: "Go" }) as HTMLButtonElement;
const unusable = (button: HTMLElement) =>
  button.getAttribute("aria-disabled") === "true";

async function type(text: string) {
  await act(async () => {
    fireEvent.change(field(), { target: { value: text } });
  });
}

beforeEach(() => {
  localStorage.clear();
  app.sendMessage = vi.fn().mockResolvedValue({});
});
afterEach(cleanup);

describe("a subjects card", () => {
  it("shows nothing for a result that is not a list of subjects", () => {
    open({ ...CARD, structuredContent: { subjects: [] } });

    expect(screen.queryByRole("button")).toBeNull();
  });

  it("shows the contract's subjects as they are sent", () => {
    open({
      ...CARD,
      structuredContent: contract.content["ui://graspy/subjects"],
    });

    expect(screen.getAllByRole("button").length).toBeGreaterThan(1);
  });

  it("asks what to learn, then each subject as a button, then a field with its button", () => {
    open();

    expect(screen.getByText("What do you want to learn?")).toBeTruthy();
    expect(
      screen.getAllByRole("button").map((button) => button.textContent),
    ).toEqual([...SUBJECTS, "Go"]);
    expect(screen.getByLabelText("Something else")).toBe(field());
  });

  it("sends the tapped subject to the chat as the learner's message", async () => {
    open();

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Biology" }));
    });

    expect(app.sendMessage).toHaveBeenCalledWith({
      role: "user",
      content: [{ type: "text", text: "I want to learn: Biology." }],
    });
    expect(pressed("Biology")).toBe("true");
  });

  it("sends the typed goal as one line, once", async () => {
    open();
    await type("  quantum   computing. ");

    await act(async () => {
      fireEvent.click(go());
      fireEvent.click(go());
    });

    expect(app.sendMessage).toHaveBeenCalledOnce();
    expect(app.sendMessage).toHaveBeenCalledWith({
      role: "user",
      content: [{ type: "text", text: "I want to learn: quantum computing." }],
    });
  });

  it("sends the typed goal when the learner presses Enter in the field", async () => {
    open();
    await type("AI");

    await act(async () => {
      fireEvent.submit(field().closest("form") as HTMLFormElement);
    });

    expect(app.sendMessage).toHaveBeenCalledWith({
      role: "user",
      content: [{ type: "text", text: "I want to learn: AI." }],
    });
  });

  it("cannot send a goal that is blank, and holds a goal to 80 characters", async () => {
    open();

    await type("   ");
    expect(go().disabled).toBe(true);
    await type("x".repeat(120));

    expect(field().value).toHaveLength(80);
    expect(go().disabled).toBe(false);
  });

  it("sends one message for a double tap, in the same frame or after", async () => {
    open();
    const maths = screen.getByRole("button", { name: "Mathematics" });
    const biology = screen.getByRole("button", { name: "Biology" });

    await act(async () => {
      fireEvent.click(maths);
      fireEvent.click(maths);
      fireEvent.click(biology);
    });
    await act(async () => {
      fireEvent.click(biology);
    });

    expect(app.sendMessage).toHaveBeenCalledOnce();
    expect(pressed("Mathematics")).toBe("true");
  });

  it("stays answered after a tap: the subject chosen shows, and nothing can be sent", async () => {
    open();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Biology" }));
    });
    cleanup();

    open();

    expect(pressed("Biology")).toBe("true");
    for (const button of screen.getAllByRole("button")) {
      expect(unusable(button)).toBe(true);
    }
    expect(screen.queryByRole("textbox")).toBeNull();
  });

  it("stays answered after a typed goal, showing the goal in its field with no button", async () => {
    open();
    await type("AI");
    await act(async () => {
      fireEvent.click(go());
    });
    cleanup();

    open();

    expect(field().value).toBe("AI");
    expect(field().readOnly).toBe(true);
    expect(screen.queryByRole("button", { name: "Go" })).toBeNull();
    for (const subject of SUBJECTS) expect(pressed(subject)).toBe("false");
  });

  it("shows the answer the host reads from the conversation, though the view kept nothing", () => {
    open(withAnswer("English Language"));

    expect(pressed("English Language")).toBe("true");
    expect(unusable(screen.getByRole("button", { name: "Biology" }))).toBe(
      true,
    );
  });

  it("shows the subject the learner typed the words of, which the host tells it after the card opened", () => {
    open();
    expect(pressed("Biology")).toBe("false");

    act(() => app.ontoolresult?.(withAnswer("Biology")));

    expect(pressed("Biology")).toBe("true");
    expect(unusable(screen.getByRole("button", { name: "Mathematics" }))).toBe(
      true,
    );
  });

  it("shows a typed goal the host reads from the conversation, on another device", () => {
    open(withAnswer("quantum computing"));

    expect(field().value).toBe("quantum computing");
    expect(field().readOnly).toBe(true);
  });

  it("is told to wait while graspy is still answering, and can be used again", async () => {
    app.sendMessage = vi.fn().mockResolvedValue({ isError: true });
    open();

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Biology" }));
    });

    expect(screen.getByRole("status").textContent).toContain("Not now");
    expect(pressed("Biology")).toBe("false");
    expect(unusable(screen.getByRole("button", { name: "Biology" }))).toBe(
      false,
    );
  });

  it("keeps the focus on a subject while its answer is sent, and after", async () => {
    let finish: (value: object) => void = () => {};
    app.sendMessage = vi.fn(
      () => new Promise<object>((resolve) => (finish = resolve)),
    );
    open();
    const button = screen.getByRole("button", { name: "Mathematics" });
    button.focus();

    await act(async () => {
      fireEvent.click(button);
    });
    expect(document.activeElement).toBe(button);
    expect(unusable(button)).toBe(true);
    await act(async () => finish({}));

    expect(document.activeElement).toBe(button);
  });

  it("does nothing when a subject is pressed that cannot be used now", async () => {
    open(withAnswer("Biology"));

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Mathematics" }));
    });

    expect(app.sendMessage).not.toHaveBeenCalled();
  });

  it("keeps the focus in the card when the typed goal is sent from the button", async () => {
    open();
    await type("AI");
    go().focus();

    await act(async () => {
      fireEvent.click(go());
    });

    expect(document.activeElement).toBe(field());
  });

  it("keeps the focus in the field while the goal is sent", async () => {
    let finish: (value: object) => void = () => {};
    app.sendMessage = vi.fn(
      () => new Promise<object>((resolve) => (finish = resolve)),
    );
    open();
    await type("AI");
    field().focus();

    await act(async () => {
      fireEvent.submit(field().closest("form") as HTMLFormElement);
    });

    expect(document.activeElement).toBe(field());
    expect(field().readOnly).toBe(true);
    await act(async () => finish({}));
  });

  it("groups the subjects under the question, which is read once", () => {
    open();

    expect(
      screen.getByRole("group", { name: "What do you want to learn?" }),
    ).toBeTruthy();
    expect(screen.getAllByText("What do you want to learn?")).toHaveLength(1);
  });

  it("shows a subject as chosen by the goal that was sent for it, which is cleaned", async () => {
    open({
      ...CARD,
      structuredContent: { subjects: ["Agric. Sci.", "Biology"] },
    });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Agric. Sci." }));
    });
    expect(app.sendMessage).toHaveBeenCalledWith({
      role: "user",
      content: [{ type: "text", text: "I want to learn: Agric. Sci." }],
    });
    cleanup();

    open({
      ...CARD,
      structuredContent: { subjects: ["Agric. Sci.", "Biology"] },
      _meta: { ...CARD._meta, answered: { goal: "Agric. Sci" } },
    });

    expect(pressed("Agric. Sci.")).toBe("true");
    expect(screen.queryByRole("textbox")).toBeNull();
  });

  it("holds a typed goal to 80 whole characters, never half of one", async () => {
    open();

    await type("a".repeat(79) + "\u{1F600}\u{1F600}");

    expect(Array.from(field().value)).toHaveLength(80);
    expect(field().value.endsWith("\u{1F600}")).toBe(true);
    expect(field().value.at(-1)).not.toBe("\ud83d");
  });

  // The focus ring, the 2.75rem touch target and the wrapping are CSS, which jsdom does not lay
  // out: they are looked at in the screenshots of the pull request, not asserted on class names.
  it("is written in the learner's language, right to left in Arabic", () => {
    open(CARD, "ar");

    expect(screen.getByText("ماذا تريد أن تتعلم؟")).toBeTruthy();
    expect(document.documentElement.dir).toBe("rtl");
  });
});
