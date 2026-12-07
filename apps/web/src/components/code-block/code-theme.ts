// highlight.js's own StackOverflow themes, light and dark, as they ship. They
// are scoped to `.code-block` here and put on the page by the highlighter's
// chunk, so a page with no code never fetches them. The block keeps its own
// background, border and radius: the themes' `.hljs` rules never match, because
// the block carries no `hljs` class. Twin: apps/server/ui/src/shared/code-block/code-theme.ts,
// which differs in `darkRules` only.
import dark from "highlight.js/styles/stackoverflow-dark.css?inline";
import light from "highlight.js/styles/stackoverflow-light.css?inline";

const SCOPE = ".code-block";

const COMMENTS = /\/\*[\s\S]*?\*\//g;
const RULE = /([^{}]+)\{([^{}]*)\}/g;

/** A flat theme with every selector under `scope`. */
export function scopeRules(css: string, scope: string): string {
  return css
    .replace(COMMENTS, "")
    .replace(RULE, (_rule, selectors: string, body: string) => {
      const scoped = selectors
        .split(",")
        .map((selector) => `${scope} ${selector.trim()}`)
        .join(",");
      return `${scoped}{${body}}`;
    });
}

/** The dark theme, where the page is in its dark colour set: the design tokens' condition. */
const darkRules = (css: string) =>
  `@media (prefers-color-scheme: dark) { ${scopeRules(css, SCOPE)} }`;

export function codeThemeCss(lightTheme: string, darkTheme: string): string {
  return `${scopeRules(lightTheme, SCOPE)}\n${darkRules(darkTheme)}`;
}

export function installCodeTheme(): void {
  const style = document.createElement("style");
  style.textContent = codeThemeCss(light, dark);
  document.head.append(style);
}
