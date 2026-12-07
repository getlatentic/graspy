// The only file that imports highlight.js. use-highlighted-code.ts loads it on
// demand, so a page with no code never fetches the grammars or their colours. Twin:
// apps/server/ui/src/shared/code-block/code-highlighter.ts.
import { createLowlight } from "lowlight";
import bash from "highlight.js/lib/languages/bash";
import c from "highlight.js/lib/languages/c";
import cpp from "highlight.js/lib/languages/cpp";
import csharp from "highlight.js/lib/languages/csharp";
import css from "highlight.js/lib/languages/css";
import go from "highlight.js/lib/languages/go";
import java from "highlight.js/lib/languages/java";
import javascript from "highlight.js/lib/languages/javascript";
import json from "highlight.js/lib/languages/json";
import kotlin from "highlight.js/lib/languages/kotlin";
import markdown from "highlight.js/lib/languages/markdown";
import php from "highlight.js/lib/languages/php";
import python from "highlight.js/lib/languages/python";
import ruby from "highlight.js/lib/languages/ruby";
import rust from "highlight.js/lib/languages/rust";
import sql from "highlight.js/lib/languages/sql";
import typescript from "highlight.js/lib/languages/typescript";
import xml from "highlight.js/lib/languages/xml";
import yaml from "highlight.js/lib/languages/yaml";
import { installCodeTheme } from "./code-theme";

installCodeTheme();

// Each grammar brings its own aliases: py, js, ts, sh, zsh, html, cs, c++, rs,
// golang, yml, md, kt, rb and the like. A language not registered here is never
// guessed.
const lowlight = createLowlight({
  bash,
  c,
  cpp,
  csharp,
  css,
  go,
  java,
  javascript,
  json,
  kotlin,
  markdown,
  php,
  python,
  ruby,
  rust,
  sql,
  typescript,
  xml,
  yaml,
});
lowlight.registerAlias({ bash: ["shell"] });

export type Tokens = ReturnType<typeof lowlight.highlight>["children"];

/**
 * The block as tokens, or null when the language is not one of those registered
 * or its grammar fails on this text: the caller then shows the plain text.
 */
export function highlightCode(code: string, language: string): Tokens | null {
  const name = language.toLowerCase();
  if (!lowlight.registered(name)) return null;
  try {
    return lowlight.highlight(name, code).children;
  } catch {
    return null;
  }
}
