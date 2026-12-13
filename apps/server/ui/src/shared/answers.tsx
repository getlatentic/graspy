import { useEffect, useRef, type RefObject } from "react";

export interface Answer {
  /** What was asked, in muted text. */
  question: string;
  /** What the learner chose: one line each. */
  chosen: string[];
}

/** A card once it is answered: the same card, each question with the answer under it. */
export function Answers({
  label,
  answers,
  focusRef,
}: {
  label: string;
  answers: Answer[];
  focusRef: RefObject<HTMLDListElement | null>;
}) {
  return (
    <dl
      ref={focusRef}
      tabIndex={-1}
      aria-label={label}
      className="space-y-3 rounded-card border border-line bg-surface p-4 outline-none"
    >
      {answers.map(({ question, chosen }) => (
        <div key={question}>
          <dt dir="auto" className="text-sm text-muted">
            {question}
          </dt>
          {chosen.map((line, index) => (
            <dd
              key={index}
              dir="auto"
              className="text-base font-semibold text-ink"
            >
              {line}
            </dd>
          ))}
        </div>
      ))}
    </dl>
  );
}

/** The summary takes the focus when its card is answered, so the press that answered it keeps its
 * place in the chat; a card that opens already answered takes none. */
export function useSummaryFocus(answered: boolean) {
  const summary = useRef<HTMLDListElement>(null);
  const wasAnswered = useRef(answered);
  useEffect(() => {
    if (answered && !wasAnswered.current) summary.current?.focus();
    wasAnswered.current = answered;
  }, [answered]);
  return summary;
}
