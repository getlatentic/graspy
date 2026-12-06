import { describe, expect, it } from "vitest";

type ReadFile = (path: URL, encoding: "utf8") => string;
type Palette = Record<string, { value: string; dark?: string }>;

// Vitest turns every CSS import into "", so the files are read from disk. The module name is a
// variable so the browser tsconfig needs no node types.
async function read(relativePath: string): Promise<string> {
  const fsModule = "node:fs";
  const { readFileSync }: { readFileSync: ReadFile } = await import(
    /* @vite-ignore */ fsModule
  );
  return readFileSync(new URL(relativePath, import.meta.url), "utf8");
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5]
    .map((start) => parseInt(hex.slice(start, start + 2), 16) / 255)
    .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [light, dark] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (light + 0.05) / (dark + 0.05);
}

const WEB_CSS = "./code-tokens.css";
const VIEW_CSS = "../../../server/ui/src/shared/code-tokens.css";
const TOKENS = "../../../../content/design/tokens.json";

async function colorsUsedByCode() {
  const [css, tokens] = await Promise.all([read(WEB_CSS), read(TOKENS)]);
  const palette = (JSON.parse(tokens) as { color: Palette }).color;
  const names = [...new Set(css.match(/(?<=var\(--color-)[a-z-]+/g))];
  return { palette, names };
}

describe("the colours of a highlighted block", () => {
  it("are the same in the web app and in the lesson views", async () => {
    const [web, view] = await Promise.all([read(WEB_CSS), read(VIEW_CSS)]);
    const body = (css: string) => css.slice(css.indexOf(".code-block"));

    expect(body(view)).toBe(body(web));
  });

  it("use only the palette", async () => {
    const { palette, names } = await colorsUsedByCode();

    expect(names.length).toBeGreaterThan(2);
    for (const name of names) expect(palette[name], name).toBeDefined();
  });

  it.each([
    ["light", "value"],
    ["dark", "dark"],
  ] as const)(
    "reach WCAG AA (4.5:1) on bg-raised in the %s set",
    async (_theme, key) => {
      const { palette, names } = await colorsUsedByCode();
      const pick = (name: string) => palette[name][key] ?? palette[name].value;

      for (const name of names) {
        expect(
          contrast(pick(name), pick("raised")),
          `${name} on raised`,
        ).toBeGreaterThanOrEqual(4.5);
      }
    },
  );

  it("never use the green that means right or finished", async () => {
    const { names } = await colorsUsedByCode();

    expect(names.filter((name) => /success|green/.test(name))).toEqual([]);
  });
});
