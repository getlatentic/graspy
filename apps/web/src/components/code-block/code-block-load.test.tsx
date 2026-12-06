// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// The highlighter's chunk, as a test controls it: held, then loaded or failed.
const chunk = vi.hoisted(() => ({
  imports: 0,
  settle: undefined as ((outcome: "load" | "fail") => void) | undefined,
}));

const release = (outcome: "load" | "fail") => chunk.settle?.(outcome);

const PYTHON = 'name = "Ada"\nif name:\n    print(name, 3)  # greet\n';

// Each test starts with the highlighter not loaded: its state lives in the
// module, so the modules (React with them) are loaded afresh.
async function fresh() {
  vi.resetModules();
  vi.doMock("./code-highlighter", async (importOriginal) => {
    chunk.imports += 1;
    const outcome = await new Promise<"load" | "fail">((settle) => {
      chunk.settle = settle;
    });
    if (outcome === "fail") throw new Error("Failed to fetch the chunk");
    return importOriginal();
  });
  const testing = await import("@testing-library/react");
  const { CodeBlock } = await import("./code-block");
  const { highlighterLoading } = await import("./use-highlighted-code");
  const show = (code: string, language: string | null = "python") => (
    <CodeBlock code={code} language={language} className="font-mono" />
  );
  return { ...testing, show, highlighterLoading };
}

beforeEach(() => {
  chunk.imports = 0;
  chunk.settle = undefined;
});

afterEach(() => {
  document.getSelection()?.removeAllRanges();
  vi.restoreAllMocks();
});

describe("a block while the highlighter loads", () => {
  it("shows its plain text, then the same text in token spans under the same selection", async () => {
    const { render, waitFor, show } = await fresh();
    const { container } = render(show(PYTHON));
    const code = container.querySelector("code") as HTMLElement;
    const text = code.firstChild as Text;
    const selected = document.createRange();
    selected.setStart(text, 5);
    selected.setEnd(text, 19);
    document.getSelection()?.addRange(selected);

    await waitFor(() => expect(chunk.settle).toBeDefined());
    expect(code.textContent).toBe(PYTHON);
    expect(code.querySelector("span")).toBeNull();

    chunk.settle?.("load");
    await waitFor(() => expect(code.querySelector("span")).not.toBeNull());
    expect(code.textContent).toBe(PYTHON);
    expect(code.querySelector(".hljs-keyword")?.textContent).toBe("if");
    expect(document.getSelection()?.toString()).toBe('= "Ada"\nif nam');
  });

  it("leaves a selection the learner made meanwhile alone", async () => {
    const { render, waitFor, show } = await fresh();
    const { container } = render(show(PYTHON));
    const code = container.querySelector("code") as HTMLElement;
    const text = code.firstChild as Text;
    const first = document.createRange();
    first.setStart(text, 5);
    first.setEnd(text, 19);
    document.getSelection()?.addRange(first);
    await waitFor(() => expect(chunk.settle).toBeDefined());

    const second = document.createRange();
    second.setStart(text, 0);
    second.setEnd(text, 4);
    document.getSelection()?.removeAllRanges();
    document.getSelection()?.addRange(second);
    chunk.settle?.("load");
    await waitFor(() => expect(code.querySelector("span")).not.toBeNull());

    expect(document.getSelection()?.getRangeAt(0)).toBe(second);
  });

  it("does nothing when it is unmounted before the chunk arrives", async () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => {});
    const { render, waitFor, show } = await fresh();
    const { unmount } = render(show(PYTHON));
    await waitFor(() => expect(chunk.settle).toBeDefined());

    unmount();
    chunk.settle?.("load");
    await new Promise((resolve) => setTimeout(resolve, 20));

    expect(error).not.toHaveBeenCalled();
  });
});

describe("a highlighter that cannot be fetched", () => {
  it("leaves the block as plain text, throws nothing and holds the page's reload back", async () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => {});
    const { render, waitFor, show, highlighterLoading } = await fresh();
    const { recoverFromStaleChunk } = await import("@/app/page-chunks");
    const { container } = render(show(PYTHON));
    const code = container.querySelector("code") as HTMLElement;
    await waitFor(() => expect(chunk.settle).toBeDefined());

    const event = new Event("vite:preloadError", { cancelable: true });
    expect(highlighterLoading()).toBe(true);
    expect(recoverFromStaleChunk(event, 1_000_000)).toBe(false);
    expect(event.defaultPrevented).toBe(false);

    chunk.settle?.("fail");
    await waitFor(() => expect(highlighterLoading()).toBe(false));
    await new Promise((resolve) => setTimeout(resolve, 20));

    expect(code.textContent).toBe(PYTHON);
    expect(code.querySelector("span")).toBeNull();
    expect(error).not.toHaveBeenCalled();
  });

  it("is fetched again by the next block", async () => {
    const { render, waitFor, show, highlighterLoading } = await fresh();
    const first = render(show(PYTHON));
    await waitFor(() => expect(chunk.settle).toBeDefined());
    chunk.settle?.("fail");
    await waitFor(() => expect(highlighterLoading()).toBe(false));
    first.unmount();

    chunk.settle = undefined;
    const second = render(show(PYTHON));
    await waitFor(() => expect(chunk.settle).toBeDefined());
    release("load");
    const code = second.container.querySelector("code") as HTMLElement;

    await waitFor(() => expect(code.querySelector("span")).not.toBeNull());
    expect(chunk.imports).toBe(2);
  });
});

describe("a block that grows as the reply streams", () => {
  it("always shows exactly the text so far, and is coloured once the chunk is in", async () => {
    const { render, waitFor, show } = await fresh();
    const { container, rerender } = render(show(PYTHON.slice(0, 1)));
    const code = container.querySelector("code") as HTMLElement;
    await waitFor(() => expect(chunk.settle).toBeDefined());
    chunk.settle?.("load");

    for (let end = 2; end <= PYTHON.length; end += 1) {
      const sofar = PYTHON.slice(0, end);
      rerender(show(sofar));
      expect(code.textContent).toBe(sofar);
    }
    await waitFor(() =>
      expect(code.querySelector(".hljs-comment")).not.toBeNull(),
    );
    expect(code.textContent).toBe(PYTHON);
  });
});
