import { useLayoutEffect, useRef, type RefObject } from "react";
import { gsap } from "gsap";
import { useGSAP } from "@gsap/react";

const GLIDE_SECONDS = 0.45;
const MOVED_PX = 1;

/** When `layout` changes, the element has jumped to its new place in one frame. This slides it
 * from where it was shown to where it now is. */
export function useGlideOnLayoutChange(
  element: RefObject<HTMLElement | null>,
  layout: string,
) {
  const shown = useRef<{ layout: string; top: number } | null>(null);

  // Declared first: it reads the position of the render before, which the effect below replaces.
  useGSAP(
    () => {
      const target = element.current;
      const before = shown.current;
      if (!target || !before || before.layout === layout) return;
      const moved = before.top - target.getBoundingClientRect().top;
      if (Math.abs(moved) < MOVED_PX) return;
      gsap.matchMedia().add("(prefers-reduced-motion: no-preference)", () => {
        gsap.fromTo(
          target,
          { y: moved },
          {
            y: 0,
            duration: GLIDE_SECONDS,
            ease: "power3.out",
            clearProps: "transform",
          },
        );
      });
    },
    { dependencies: [layout] },
  );

  useLayoutEffect(() => {
    const target = element.current;
    if (target) {
      shown.current = { layout, top: target.getBoundingClientRect().top };
    }
  });
}
