// A highlighted block replaces the block's text node with spans, which drops a
// selection that was inside it. The selection's ends are kept as character
// offsets into the block's text and put back on the new nodes. Twin:
// apps/server/ui/src/shared/code-block/code-selection.ts.

export type SelectionEnds = {
  start: number | null;
  end: number | null;
  // The selection's range when captured: a selection made since is another range.
  range: Range;
};

function offsetOf(root: Node, node: Node, offset: number): number | null {
  if (!root.contains(node)) return null;
  const upToPoint = document.createRange();
  upToPoint.selectNodeContents(root);
  upToPoint.setEnd(node, offset);
  return upToPoint.toString().length;
}

/** Where the selection starts and ends inside `root`; null for an end outside it. */
export function captureSelection(root: Node): SelectionEnds | null {
  const selection = document.getSelection();
  if (!selection || selection.rangeCount === 0) return null;
  const range = selection.getRangeAt(0);
  const start = offsetOf(root, range.startContainer, range.startOffset);
  const end = offsetOf(root, range.endContainer, range.endOffset);
  return start === null && end === null ? null : { start, end, range };
}

function pointAt(root: Node, offset: number): [Node, number] {
  const texts = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  let left = offset;
  for (let text = texts.nextNode(); text; text = texts.nextNode()) {
    const length = text.textContent?.length ?? 0;
    if (left <= length) return [text, left];
    left -= length;
  }
  return [root, root.childNodes.length];
}

/**
 * Puts the ends `captureSelection` found back on the nodes now in `root`, when
 * the selection is still the one it captured: a selection the learner made
 * since is left alone.
 */
export function restoreSelection(root: Node, ends: SelectionEnds): void {
  const selection = document.getSelection();
  if (!selection || selection.rangeCount === 0) return;
  const range = selection.getRangeAt(0);
  if (range !== ends.range) return;
  if (ends.start !== null) range.setStart(...pointAt(root, ends.start));
  if (ends.end !== null) range.setEnd(...pointAt(root, ends.end));
}
