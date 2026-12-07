// Twin: apps/server/ui/src/shared/code-block/use-highlighted-code.ts.
import {
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type RefObject,
} from "react";
import {
  captureSelection,
  restoreSelection,
  type SelectionEnds,
} from "./code-selection";
import type { Tokens } from "./code-highlighter";

type Highlighter = typeof import("./code-highlighter");

// A block longer than this stays plain: highlighting runs on the page's thread.
const MAX_HIGHLIGHTED_CHARS = 20_000;

let loaded: Highlighter | undefined;
let loading: Promise<Highlighter> | undefined;

/**
 * True while the highlighter chunk is being fetched. A failed fetch of it is
 * the block's own business (it stays plain), so the page must not reload for it.
 */
export function highlighterLoading(): boolean {
  return loading !== undefined && loaded === undefined;
}

function loadHighlighter(): Promise<Highlighter> {
  if (!loading) {
    const attempt = import("./code-highlighter").then((module) => {
      // Vite's preload helper settles with undefined when its error event was handled.
      if (!module) throw new Error("The code highlighter did not load.");
      return (loaded = module);
    });
    // A failed fetch is tried again by the next block that asks.
    attempt.catch(() => {
      loading = undefined;
    });
    loading = attempt;
  }
  return loading;
}

/**
 * The block's tokens, or null while the highlighter loads, when the fence names
 * no language, and when the language is not one the highlighter knows. The
 * caller shows the plain text in all three, so the block never changes size.
 */
export function useHighlightedCode(
  codeRef: RefObject<HTMLElement | null>,
  code: string,
  language: string | null,
): Tokens | null {
  const [highlighter, setHighlighter] = useState(loaded);
  const selection = useRef<SelectionEnds | null>(null);
  const wanted = language !== null && code.length <= MAX_HIGHLIGHTED_CHARS;

  useEffect(() => {
    if (!wanted || highlighter) return;
    let mounted = true;
    loadHighlighter().then(
      (module) => {
        if (!mounted) return;
        selection.current = codeRef.current
          ? captureSelection(codeRef.current)
          : null;
        setHighlighter(module);
      },
      // The chunk could not be fetched (offline): the block stays plain.
      () => undefined,
    );
    return () => {
      mounted = false;
    };
  }, [wanted, highlighter, codeRef]);

  useLayoutEffect(() => {
    if (selection.current && codeRef.current) {
      restoreSelection(codeRef.current, selection.current);
    }
    selection.current = null;
  });

  return useMemo(
    () =>
      wanted && highlighter && language
        ? highlighter.highlightCode(code, language)
        : null,
    [wanted, highlighter, code, language],
  );
}
