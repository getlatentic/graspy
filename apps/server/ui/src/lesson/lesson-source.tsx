import { Info } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { LessonGrounding } from "@/lib/lesson";
import { fill, type LessonWords } from "@/shared/words";

const ICON_BUTTON =
  "grid size-8 shrink-0 place-items-center rounded-full text-muted hover:bg-track hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent";

/** What the lesson was written from, behind a small icon beside its title: the curriculum's
 * objectives for the topic and the textbook passages given to the writer, with the textbook's
 * attribution. A topic with no passage says so. */
export function LessonSource({
  grounding,
  words,
}: {
  grounding: LessonGrounding;
  words: LessonWords;
}) {
  const { authority, edition, objectives, passages, textbook } = grounding;
  const [open, setOpen] = useState(false);
  const holder = useRef<HTMLDivElement>(null);
  const title = fill(words.source, { authority, edition });

  useEffect(() => {
    if (!open) return;
    const leave = (event: Event) => {
      const outside = !holder.current?.contains(event.target as Node);
      if (outside || (event as KeyboardEvent).key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", leave);
    document.addEventListener("keydown", leave);
    return () => {
      document.removeEventListener("pointerdown", leave);
      document.removeEventListener("keydown", leave);
    };
  }, [open]);

  return (
    <div ref={holder} className="relative shrink-0">
      <button
        type="button"
        aria-label={title}
        title={title}
        aria-expanded={open}
        onClick={() => setOpen((was) => !was)}
        className={ICON_BUTTON}
      >
        <Info className="size-5" aria-hidden="true" />
      </button>
      {open && (
        <div
          dir="auto"
          role="region"
          aria-label={title}
          className="absolute end-0 top-full z-10 mt-2 max-h-[60dvh] w-80 max-w-[85vw] space-y-3 overflow-auto rounded-card border border-line bg-surface p-4 text-sm text-muted shadow-lg"
        >
          <p className="font-medium text-ink">{title}</p>
          {objectives.length > 0 && (
            <section aria-label={words.objectives}>
              <h2 className="font-semibold text-ink">{words.objectives}</h2>
              <ul className="mt-1 list-disc space-y-1 ps-5">
                {objectives.map((objective, index) => (
                  <li key={index}>{objective}</li>
                ))}
              </ul>
            </section>
          )}
          {passages.length > 0 ? (
            <section aria-label={words.textbook}>
              <h2 className="font-semibold text-ink">
                {fill(words.textbook, { title: textbook?.title ?? "" })}
              </h2>
              <ul className="mt-1 list-disc space-y-1 ps-5">
                {passages.map((passage, index) => (
                  <li key={index}>{passage.title}</li>
                ))}
              </ul>
              {textbook && (
                <p className="mt-2 text-xs">{textbook.attribution}</p>
              )}
            </section>
          ) : (
            <p>{words.noPassages}</p>
          )}
        </div>
      )}
    </div>
  );
}
