import { useRef, type RefObject } from "react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";

const REVEAL_SELECTOR = "[data-reveal] > *, [data-reveal-item]";
const RISE_PX = 14;
const BLOCK_SECONDS = 0.6;
const STAGGER_SECONDS = 0.12;
// However many blocks arrive at once, the reveal as a whole takes about this long.
const TOTAL_STAGGER_SECONDS = 1.6;

const prefersReducedMotion = () =>
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Brings in each block of a reply as it first appears: the paragraphs and lists of its text, and
 * its card. A reply that arrives whole is read block by block as they rise one after another; a
 * reply that streams brings in each new block as it starts. Blocks already shown, and every block
 * of a message that is not `active` (one the chat opened on), stay as they are. `version` changes
 * whenever the message may have new blocks. */
export function useRevealBlocks(
  root: RefObject<HTMLElement | null>,
  active: boolean,
  version: string | number,
) {
  const shown = useRef(new WeakSet<Element>());

  useGSAP(
    () => {
      const element = root.current;
      if (!element) return;
      const blocks = [
        ...element.querySelectorAll<HTMLElement>(REVEAL_SELECTOR),
      ].filter((block) => !shown.current.has(block));
      for (const block of blocks) shown.current.add(block);
      if (!active || blocks.length === 0 || prefersReducedMotion()) return;
      gsap.fromTo(
        blocks,
        { opacity: 0, y: RISE_PX },
        {
          opacity: 1,
          y: 0,
          duration: BLOCK_SECONDS,
          ease: "power2.out",
          stagger: Math.min(
            STAGGER_SECONDS,
            TOTAL_STAGGER_SECONDS / blocks.length,
          ),
          clearProps: "opacity,transform",
        },
      );
    },
    { scope: root, dependencies: [active, version] },
  );
}
