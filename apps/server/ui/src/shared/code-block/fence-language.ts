// Twin: apps/web/src/components/code-block/fence-language.ts.
const FENCE_LANGUAGE = /(?:^|\s)language-(\S+)/;

/** The language a fence names (the `language-xxx` class of its code element), or null. */
export function fenceLanguage(className: string | undefined): string | null {
  return FENCE_LANGUAGE.exec(className ?? "")?.[1] ?? null;
}
