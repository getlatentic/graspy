// @vitest-environment jsdom
import { cleanup, render, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { CodeBlock } from "./code-block";
import { fenceLanguage } from "./fence-language";
import { highlightCode, type Tokens } from "./code-highlighter";

const PYTHON = 'name = "Ada"\nif name:\n    print(name, 3)  # greet\n';

function block(code: string, language: string | null) {
  const { container } = render(
    <CodeBlock code={code} language={language} className="font-mono" />,
  );
  return container.querySelector("pre > code") as HTMLElement;
}

function textOf(tokens: Tokens): string {
  return tokens
    .map((token) => {
      if (token.type === "text") return token.value;
      return token.type === "element" ? textOf(token.children) : "";
    })
    .join("");
}

afterEach(() => {
  cleanup();
  document.getSelection()?.removeAllRanges();
});

describe("a block that names a language", () => {
  it("stays left to right", () => {
    block(PYTHON, "python");

    expect(document.querySelector("pre")?.getAttribute("dir")).toBe("ltr");
  });
});

describe("a block that names no language the highlighter has", () => {
  it.each([null, "brainfuck", "text"])(
    "stays plain for %j, whatever else is highlighted",
    async (language) => {
      const plain = block("x = 1\n", language);
      const other = block("y = 2\n", "python");

      await waitFor(() => expect(other.querySelector("span")).not.toBeNull());
      expect(plain.querySelector("span")).toBeNull();
      expect(plain.textContent).toBe("x = 1\n");
    },
  );

  it("stays plain past the size the page highlights", () => {
    const long = "x = 1\n".repeat(5000);
    const code = block(long, "python");

    expect(code.querySelector("span")).toBeNull();
    expect(code.textContent).toBe(long);
  });
});

describe("the languages", () => {
  it.each([
    "python",
    "py",
    "javascript",
    "js",
    "typescript",
    "ts",
    "bash",
    "sh",
    "shell",
    "json",
    "html",
    "xml",
    "css",
    "sql",
    "java",
    "c",
    "cpp",
    "c++",
    "csharp",
    "cs",
    "go",
    "rust",
    "rs",
    "yaml",
    "yml",
    "markdown",
    "md",
    "kotlin",
    "kt",
    "php",
    "ruby",
    "rb",
  ])("%s is highlighted, and its text is the source", (name) => {
    const source = "x = 1\n// y\n";
    const tokens = highlightCode(source, name);

    expect(tokens).not.toBeNull();
    expect(textOf(tokens ?? [])).toBe(source);
  });

  it("is never guessed for a name that is not registered", () => {
    expect(highlightCode("print(1)", "swift")).toBeNull();
    expect(highlightCode("print(1)", "")).toBeNull();
  });

  it("is read from the fence's class, in any case", () => {
    expect(fenceLanguage("language-python")).toBe("python");
    expect(fenceLanguage("hljs language-Python")).toBe("Python");
    expect(highlightCode("a = 1", "Python")).not.toBeNull();
    expect(fenceLanguage("")).toBeNull();
    expect(fenceLanguage(undefined)).toBeNull();
  });
});
