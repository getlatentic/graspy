// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import { codeThemeCss, installCodeTheme, scopeRules } from "./code-theme";

const SAMPLE = ".hljs-keyword { color: #015692 }";

type ReadFile = (path: URL, encoding: "utf8") => string;

// Vitest turns a CSS import into "", so the files are read from disk. The module name is a
// variable so the browser tsconfig needs no node types.
async function read(relativePath: string): Promise<string> {
  const fsModule = "node:fs";
  const { readFileSync }: { readFileSync: ReadFile } = await import(
    /* @vite-ignore */ fsModule
  );
  return readFileSync(new URL(relativePath, import.meta.url), "utf8");
}

const THEMES = "../../../../../node_modules/highlight.js/styles/";
const TOKENS = "../../../../../content/design/tokens.json";

function luminance(hex: string): number {
  const full =
    hex.length === 4 ? `#${[...hex.slice(1)].map((c) => c + c).join("")}` : hex;
  const [r, g, b] = [1, 3, 5]
    .map((start) => parseInt(full.slice(start, start + 2), 16) / 255)
    .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [light, dark] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (light + 0.05) / (dark + 0.05);
}

/** Every colour the theme gives a token class. */
function tokenColours(css: string): Array<[string, string]> {
  const rules = css
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .matchAll(/([^{}]+)\{([^}]*)\}/g);
  return [...rules].flatMap(([, selectors, body]) => {
    const colour = /(?<![-\w])color:\s*(#[0-9a-f]{3,6})/i.exec(body)?.[1];
    return colour && selectors.includes("hljs-")
      ? [[selectors.trim().split(",")[0], colour] as [string, string]]
      : [];
  });
}

describe("scoping a stock theme", () => {
  it("puts every selector of every rule under the scope", () => {
    const css =
      "/* Theme */\n.hljs-keyword,\n.hljs-doctag {\n  color: #015692\n}\n.hljs { color: #fff }";

    expect(scopeRules(css, ".code-block")).toBe(
      ".code-block .hljs-keyword,.code-block .hljs-doctag{\n  color: #015692\n}.code-block .hljs{ color: #fff }",
    );
  });

  it("gives the light theme always and the dark theme in the dark colour set", () => {
    const css = codeThemeCss(SAMPLE, SAMPLE);

    expect(css).toMatch(/^\.code-block \.hljs-keyword/);
    expect(css).toContain(
      "@media (prefers-color-scheme: dark) { .code-block .hljs-keyword",
    );
  });

  it("puts the theme in one style element", () => {
    installCodeTheme();

    expect(document.head.querySelectorAll("style")).toHaveLength(1);
  });
});

describe("the stock themes on the block's background (bg-raised)", () => {
  it.each([
    ["stackoverflow-light", "value"],
    ["stackoverflow-dark", "dark"],
  ] as const)("%s reaches WCAG AA (4.5:1)", async (theme, key) => {
    const [css, tokens] = await Promise.all([
      read(`${THEMES}${theme}.css`),
      read(TOKENS),
    ]);
    const raised = (
      JSON.parse(tokens) as { color: Record<string, Record<string, string>> }
    ).color.raised[key];
    const colours = tokenColours(css);

    expect(colours.length).toBeGreaterThan(10);
    for (const [selector, colour] of colours) {
      expect(
        contrast(colour, raised),
        `${selector} ${colour}`,
      ).toBeGreaterThanOrEqual(4.5);
    }
  });
});
