import { useId, useRef } from "react";
import {
  isSubjectAnswer,
  isSubjectPick,
  type SubjectPick,
} from "@/lib/content";
import { Answers, useSummaryFocus } from "@/shared/answers";
import { cn } from "@/shared/cn";
import { useToolResult, type Shown } from "@/shared/use-tool-result";
import { cleanGoal } from "./answer-text";
import { useSubjectPick } from "./use-subject-pick";

const FOCUS =
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent";
// A control the learner has used stays focusable (aria-disabled, read-only) so the focus is not
// dropped from under them while the answer is sent; the press does nothing then.
const CHIP = `inline-flex min-h-11 items-center rounded-full border-2 px-4 py-2 text-start text-sm font-semibold transition-colors aria-disabled:cursor-default ${FOCUS}`;
const FIELD = `min-h-11 min-w-0 flex-1 rounded-full border-2 border-line bg-surface px-4 py-2 text-sm font-semibold text-ink transition-colors placeholder:font-normal placeholder:text-muted hover:border-accent read-only:cursor-default read-only:opacity-50 read-only:hover:border-line ${FOCUS}`;
// A goal the learner typed is their answer, so it reads as a chosen chip does, not as a dimmed field.
const TYPED =
  "border-accent bg-accent-soft read-only:opacity-100 read-only:hover:border-accent";
const SEND = `min-h-11 rounded-full border-2 border-accent bg-accent px-5 py-2 text-sm font-semibold text-on-accent transition-colors hover:bg-accent-strong disabled:cursor-default disabled:opacity-50 disabled:hover:bg-accent aria-disabled:cursor-default aria-disabled:opacity-50 aria-disabled:hover:bg-accent ${FOCUS}`;

export function SubjectsView() {
  const shown = useToolResult("graspy subjects", (value) =>
    isSubjectPick(value) ? value : null,
  );
  return shown && <Subjects shown={shown} />;
}

function Subjects({ shown }: { shown: Shown<SubjectPick> }) {
  const { app, result, words } = shown;
  const { subjects } = result.structuredContent;
  const pick = useSubjectPick(
    app,
    result._meta.viewUUID,
    isSubjectAnswer(result._meta.answered) ? result._meta.answered : null,
  );
  const fieldId = useId();
  const questionId = useId();
  const field = useRef<HTMLInputElement>(null);
  const tapped =
    pick.goal !== null && subjects.some((s) => cleanGoal(s) === pick.goal);
  const typedGoal = pick.goal !== null && !tapped;

  const summary = useSummaryFocus(pick.answered);

  if (pick.answered) {
    return (
      <Answers
        focusRef={summary}
        label={words.subjects.label}
        answers={[
          { question: words.subjects.label, chosen: [pick.goal ?? ""] },
        ]}
      />
    );
  }

  return (
    <div className="space-y-4 rounded-card border border-line bg-surface p-4">
      <p id={questionId} className="font-semibold text-ink">
        {words.subjects.label}
      </p>
      <div
        role="group"
        aria-labelledby={questionId}
        className="flex flex-wrap gap-2 p-1"
      >
        {subjects.map((subject) => {
          const chosen = pick.goal === cleanGoal(subject);
          return (
            <button
              key={subject}
              type="button"
              dir="auto"
              aria-disabled={pick.locked}
              aria-pressed={chosen}
              onClick={() => void pick.choose(subject)}
              className={cn(
                CHIP,
                chosen
                  ? "border-accent bg-accent text-on-accent"
                  : cn(
                      "border-line bg-surface text-ink",
                      pick.locked ? "opacity-50" : "hover:border-accent",
                    ),
              )}
            >
              {subject}
            </button>
          );
        })}
      </div>
      {!tapped && (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void pick.submit().then(() => field.current?.focus());
          }}
          className="space-y-1"
        >
          <label
            htmlFor={fieldId}
            className="block text-sm font-semibold text-muted"
          >
            {words.subjects.other}
          </label>
          <div className="flex gap-2">
            <input
              ref={field}
              id={fieldId}
              type="text"
              dir="auto"
              value={typedGoal ? (pick.goal ?? "") : pick.typed}
              readOnly={pick.locked}
              placeholder={words.subjects.placeholder}
              onChange={(event) => pick.write(event.target.value)}
              className={cn(FIELD, typedGoal && TYPED)}
            />
            {!pick.answered && (
              <button
                type="submit"
                disabled={!pick.canSend}
                aria-disabled={pick.locked}
                className={SEND}
              >
                {words.subjects.send}
              </button>
            )}
          </div>
        </form>
      )}
      {pick.refused && (
        <p role="status" className="text-sm text-muted">
          {words.subjects.busy}
        </p>
      )}
    </div>
  );
}
