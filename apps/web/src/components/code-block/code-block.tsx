// A fenced block: plain monospace text that takes token colours once the
// highlighter is loaded. The text is the same before and after, so nothing
// moves and a selection stays. Twin: apps/server/ui/src/shared/code-block/code-block.tsx.
import { useRef, type ReactNode } from "react";
import type { Tokens } from "./code-highlighter";
import { useHighlightedCode } from "./use-highlighted-code";

function tokenNodes(tokens: Tokens): ReactNode[] {
  return tokens.map((token, index) => {
    if (token.type === "text") return token.value;
    if (token.type !== "element") return null;
    const className = token.properties.className;
    return (
      <span
        key={index}
        className={Array.isArray(className) ? className.join(" ") : undefined}
      >
        {tokenNodes(token.children)}
      </span>
    );
  });
}

export function CodeBlock({
  code,
  language,
  className,
}: {
  code: string;
  language: string | null;
  className: string;
}) {
  const codeRef = useRef<HTMLElement>(null);
  const tokens = useHighlightedCode(codeRef, code, language);
  return (
    <pre dir="ltr" className={`code-block ${className}`}>
      <code ref={codeRef}>{tokens ? tokenNodes(tokens) : code}</code>
    </pre>
  );
}
