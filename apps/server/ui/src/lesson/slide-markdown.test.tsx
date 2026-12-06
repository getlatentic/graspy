// @vitest-environment jsdom
import { cleanup, render, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { SlideMarkdown } from "./slide-markdown";

const PYTHON = "```python\na = 5\nb = 7\nprint(a + b)\n```";

function slide(source: string) {
  return render(
    <SlideMarkdown source={source} diagramSource="Diagram source" />,
  ).container;
}

afterEach(cleanup);

describe("code in a slide", () => {
  it("colours a fenced block that names a language, and its text stays the source", async () => {
    const code = slide(PYTHON).querySelector("pre > code") as HTMLElement;

    await waitFor(() =>
      expect(code.querySelector(".hljs-number")).not.toBeNull(),
    );
    expect(code.textContent).toBe("a = 5\nb = 7\nprint(a + b)\n");
    expect(code.closest("pre")?.className).toContain("font-mono");
    expect(code.closest("pre")?.getAttribute("dir")).toBe("ltr");
  });

  it("leaves a block with no language, or one the highlighter lacks, plain", async () => {
    const root = slide(
      `${PYTHON}\n\n\`\`\`\nx = 1\n\`\`\`\n\n\`\`\`brainfuck\n+[-]\n\`\`\``,
    );

    const blocks = [...root.querySelectorAll("pre > code")];
    expect(blocks).toHaveLength(3);
    await waitFor(() =>
      expect(blocks[0].querySelector(".hljs-number")).not.toBeNull(),
    );
    expect(blocks[1].querySelector("span")).toBeNull();
    expect(blocks[2].querySelector("span")).toBeNull();
    expect(blocks[2].textContent).toBe("+[-]\n");
  });

  it("marks code inside a sentence with the pill", () => {
    const code = slide("Call `print()` to show it.").querySelector("code");

    expect(code?.className).toContain("bg-accent-soft");
    expect(code?.closest("pre")).toBeNull();
    expect(code?.querySelector("span")).toBeNull();
  });

  it("shows TikZ as source under its caption, in one block", () => {
    const root = slide("```tikz\n\\draw (0,0) -- (1,1);\n```");

    expect(root.querySelectorAll("pre")).toHaveLength(1);
    expect(root.querySelector("pre")?.textContent).toBe(
      "\\draw (0,0) -- (1,1);\n",
    );
    expect(root.querySelector("pre span")).toBeNull();
    expect(root.querySelector("figcaption")?.textContent).toBe(
      "Diagram source",
    );
  });
});
