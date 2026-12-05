import { useId } from "react";
import {
  isSubjectAnswer,
  isSubjectPick,
  type SubjectPick,
} from "@/lib/content";
import { cn } from "@/shared/cn";
import { useToolResult, type Shown } from "@/shared/use-tool-result";
import { MAX_GOAL } from "./answer-text";
import { useSubjectPick } from "./use-subject-pick";

const FOCUS =
  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent";
const CHIP = `inline-flex min-h-11 items-center rounded-full border-2 px-4 py-2 text-start text-sm font-semibold transition-colors disabled:cursor-default ${FOCUS}`;
const FIELD = `min-h-11 min-w-0 flex-1 rounded-full border-2 border-line bg-surface px-4 py-2 text-sm font-semibold text-ink transition-colors placeholder:font-normal placeholder:text-muted hover:border-accent disabled:cursor-default disabled:opacity-50 disabled:hover:border-line ${FOCUS}`;
const SEND = `min-h-11 rounded-full border-2 border-accent bg-accent px-5 py-2 text-sm font-semibold text-on-accent transition-colors hover:bg-accent-strong disabled:cursor-default disabled:opacity-50 disabled:hover:bg-accent ${FOCUS}`;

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
  const tapped = pick.goal !== null && subjects.includes(pick.goal);
  const typedGoal = pick.goal !== null && !tapped;

  return (
    <section
      aria-label={words.subjects.label}
      className="space-y-4 rounded-card border border-line bg-surface p-4"
    >
      <p className="font-semibold text-ink">{words.subjects.label}</p>
      <div className="flex flex-wrap gap-2 p-1">
        {subjects.map((subject) => (
          <button
            key={subject}
            type="button"
            dir="auto"
            disabled={pick.locked}
            aria-pressed={pick.goal === subject}
            onClick={() => void pick.choose(subject)}
            className={cn(
              CHIP,
              pick.goal === subject
                ? "border-accent bg-accent text-on-accent"
                : "border-line bg-surface text-ink hover:border-accent disabled:opacity-50 disabled:hover:border-line",
            )}
          >
            {subject}
          </button>
        ))}
      </div>
      {!tapped && (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void pick.submit();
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
              id={fieldId}
              type="text"
              dir="auto"
              maxLength={MAX_GOAL}
              value={typedGoal ? (pick.goal ?? "") : pick.typed}
              disabled={pick.locked}
              placeholder={words.subjects.placeholder}
              onChange={(event) => pick.write(event.target.value)}
              className={FIELD}
            />
            {!pick.answered && (
              <button
                type="submit"
                disabled={!pick.canSend || pick.locked}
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
    </section>
  );
}
