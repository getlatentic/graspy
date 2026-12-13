import { useCallback, useEffect, useRef, useState } from "react";
import { useStickToBottom } from "use-stick-to-bottom";

// Previous reply left visible above the live question, for context.
const PEEK_PX = 48;

/** Where the newest turn starts, with a little of what is above it. */
function startOfNewestTurn(content: HTMLElement): number {
  const turn = content.querySelector<HTMLElement>(
    ":scope > section[data-turn]:last-of-type",
  );
  return turn ? Math.max(0, turn.offsetTop - PEEK_PX) : 0;
}

/** Room the live turn needs, so that the bottom of the list is the question at the top. Following
 * the bottom then keeps the question in place while a short answer grows, and moves with the
 * answer once it is longer. */
function reserveFor(list: HTMLElement): number {
  const paddingBottom = parseFloat(getComputedStyle(list).paddingBottom) || 0;
  return Math.max(0, list.clientHeight - PEEK_PX - paddingBottom);
}

const NEAR_END_PX = 48;

/** Whether the list shows its end. The library's own answer counts a scroll held at the start of
 * a long reply as the end, so this reads the distance. */
function useShowsEnd(list: HTMLElement | null, content: HTMLElement | null) {
  const [shows, setShows] = useState(true);
  useEffect(() => {
    if (!list || !content) return;
    const measure = () =>
      setShows(
        list.scrollHeight - list.scrollTop - list.clientHeight < NEAR_END_PX,
      );
    measure();
    list.addEventListener("scroll", measure, { passive: true });
    const observer = new ResizeObserver(measure);
    observer.observe(list);
    observer.observe(content);
    return () => {
      list.removeEventListener("scroll", measure);
      observer.disconnect();
    };
  }, [list, content]);
  return shows;
}

function useReserve(list: HTMLElement | null): number {
  const [reserve, setReserve] = useState(0);
  useEffect(() => {
    if (!list) return;
    const measure = () => setReserve(reserveFor(list));
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(list);
    return () => observer.disconnect();
  }, [list]);
  return reserve;
}

/** Following the newest text is use-stick-to-bottom's: it eases as content grows and lets go the
 * moment the learner scrolls up. The refs go on the scrolling list and the column inside it.
 *
 * A reply arrives whole and is longer than the screen, so following its end would carry the
 * learner past all of it. After `toNewestTurn` the scroll stops at the start of the newest turn,
 * until the learner scrolls or asks for the latest with `jumpToEnd`. */
export function useChatScroll() {
  const holdAtStart = useRef(false);
  const stick = useStickToBottom({
    initial: "instant",
    resize: "smooth",
    targetScrollTop: (bottom, { contentElement }) =>
      holdAtStart.current
        ? Math.min(bottom, startOfNewestTurn(contentElement))
        : bottom,
  });
  const { scrollRef, scrollToBottom } = stick;
  const [list, setList] = useState<HTMLElement | null>(null);
  const [content, setContent] = useState<HTMLElement | null>(null);
  const listRef = useCallback(
    (element: HTMLElement | null) => {
      scrollRef(element);
      setList(element);
    },
    [scrollRef],
  );
  const { contentRef: stickContentRef } = stick;
  const contentRef = useCallback(
    (element: HTMLElement | null) => {
      stickContentRef(element);
      setContent(element);
    },
    [stickContentRef],
  );
  const toBottom = useRef(scrollToBottom);
  useEffect(() => {
    toBottom.current = scrollToBottom;
  });
  const toNewestTurn = useCallback(() => {
    holdAtStart.current = true;
    void toBottom.current();
  }, []);
  const jumpToEnd = useCallback(() => {
    holdAtStart.current = false;
    void toBottom.current();
  }, []);

  useEffect(() => {
    if (!list) return;
    const release = () => {
      holdAtStart.current = false;
    };
    const events = ["wheel", "touchmove", "keydown"] as const;
    for (const name of events)
      list.addEventListener(name, release, { passive: true });
    return () => {
      for (const name of events) list.removeEventListener(name, release);
    };
  }, [list]);

  return {
    listRef,
    contentRef,
    atEnd: useShowsEnd(list, content),
    reserve: useReserve(list),
    toNewestTurn,
    jumpToEnd,
  };
}
