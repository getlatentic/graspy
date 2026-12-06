// @vitest-environment jsdom
import { cleanup, render } from "@testing-library/react";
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
  it("sets a fenced block as one block of plain monospace lines", () => {
    const code = slide(PYTHON).querySelector("pre > code");

    expect(code?.textContent).toBe("a = 5\nb = 7\nprint(a + b)\n");
    expect(code?.className).toBe("");
    expect(code?.closest("pre")?.className).toContain("font-mono");
  });

  it("sets a fenced block with no language the same way", () => {
    const code = slide("```\nx = 1\ny = 2\n```").querySelector("pre > code");

    expect(code?.className).toBe("");
  });

  it("marks code inside a sentence with the pill", () => {
    const code = slide("Call `print()` to show it.").querySelector("code");

    expect(code?.className).toContain("bg-accent-soft");
    expect(code?.closest("pre")).toBeNull();
  });

  it("shows TikZ as source under its caption, in one block", () => {
    const root = slide("```tikz\n\\draw (0,0) -- (1,1);\n```");

    expect(root.querySelectorAll("pre")).toHaveLength(1);
    expect(root.querySelector("figcaption")?.textContent).toBe(
      "Diagram source",
    );
  });
});
