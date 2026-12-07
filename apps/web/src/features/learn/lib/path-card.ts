import type { ChatMessage } from "@/lib/chat-db";
import { ANSWER_PATH, lastAnswerOf } from "./answering-calls";
import type { AnsweredMeta } from "./answers-to";
import { legacyPathCoursesOf } from "./legacy-answers";

/** The card that proposes a path, whose topics the learner chooses among. */
export const PATH_UI = "ui://graspy/path";

interface Step {
  title: string;
  level: string;
}

interface Course {
  subject: string;
  steps: Step[];
}

const isStep = (value: unknown): value is Step => {
  const step = value as Partial<Step> | null;
  return typeof step?.title === "string" && typeof step.level === "string";
};

const isCourse = (value: unknown): value is Course => {
  const course = value as Partial<Course> | null;
  return (
    typeof course?.subject === "string" &&
    Array.isArray(course.steps) &&
    course.steps.every(isStep)
  );
};

const coursesIn = (value: unknown): Course[] =>
  Array.isArray(value) && value.every(isCourse) ? value : [];

/** The courses of a path card, as far as they are well formed. */
const pathsOf = (card: ChatMessage): Course[] =>
  coursesIn(
    (card.metadata?.card?.toolResult.structuredContent as { paths?: unknown })
      ?.paths,
  );

/** A topic by its course and its place in it: the key the card's view keeps topics by
 * (apps/server/ui/src/path/answer.ts `stepKey`). */
const stepKey = (path: number, step: number) => `${path}:${step}`;

/** The topics of the card a chosen course keeps, each matched once by its title and level, in the
 * card's course of that name after the one matched before it. */
function keptOf(paths: Course[], chosen: Course[]): Set<string> {
  const kept = new Set<string>();
  let from = -1;
  for (const course of chosen) {
    const at = paths.findIndex(
      (path, index) => index > from && path.subject === course.subject,
    );
    if (at < 0) continue;
    from = at;
    for (const step of course.steps) {
      const found = paths[at].steps.findIndex(
        (shown, index) =>
          !kept.has(stepKey(at, index)) &&
          shown.title === step.title &&
          shown.level === step.level,
      );
      if (found >= 0) kept.add(stepKey(at, found));
    }
  }
  return kept;
}

/** The courses the learner's message chose on a path card: from the call it carries, else from
 * the words a message kept from before the card answered by a call wrote. */
function chosenIn(message: ChatMessage): Course[] | null {
  const answer = lastAnswerOf(message, ANSWER_PATH);
  return answer ? coursesIn(answer.courses) : legacyPathCoursesOf(message);
}

/** The learner's answer to a path card as its view is told it: the topics left out, by `stepKey`.
 * Null when the message chose nothing, or no topic of this card. */
export function pathAnswerOf(
  message: ChatMessage,
  card: ChatMessage,
): AnsweredMeta | null {
  const chosen = chosenIn(message);
  if (!chosen) return null;
  const paths = pathsOf(card);
  const kept = keptOf(paths, chosen);
  if (kept.size === 0) return null;
  const off = paths.flatMap((path, at) =>
    path.steps
      .map((_, step) => stepKey(at, step))
      .filter((key) => !kept.has(key)),
  );
  return { off };
}

const holdsPath = (message: ChatMessage) =>
  message.sender === "ai" && message.metadata?.card?.resourceUri === PATH_UI;

/** The messages whose path card has been replaced by a newer one, so that two are never live: a
 * card the learner answered keeps its place, showing what they chose, but one they asked to have
 * changed gives way to the card that came of it. */
export function replacedPathCards(
  messages: readonly ChatMessage[],
): ReadonlySet<string> {
  const replaced = new Set<string>();
  let laterCard = false;
  // The learner's message nearest after the message in hand.
  let reply: ChatMessage | undefined;
  for (let at = messages.length - 1; at >= 0; at--) {
    const message = messages[at];
    if (message.sender === "user") reply = message;
    if (!holdsPath(message)) continue;
    if (laterCard && !(reply && chosenIn(reply))) {
      replaced.add(message.id);
    }
    laterCard = true;
  }
  return replaced;
}
