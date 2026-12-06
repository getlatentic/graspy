import type { PlannedPath } from "@/lib/content";

/** The first line of the answer, which the server reads back (agent/path_answer.py). */
export const ANSWER_HEAD = "Add to my plan:";

/** What the learner may say is missing or wrong, at most (agent/path_card.py's MAX_CHANGES). */
export const MAX_CHANGES = 300;

/** A topic by its course and its place in it. */
export const stepKey = (path: number, step: number) => `${path}:${step}`;

/** The answer: each course with a topic kept, and the topics kept, one to a line, each with its
 * level. The server reads the same words whatever language the card is shown in. */
export function answerText(
  paths: PlannedPath[],
  off: ReadonlySet<string>,
): string {
  const lines = [ANSWER_HEAD];
  paths.forEach((path, at) => {
    const kept = path.steps.filter((_, step) => !off.has(stepKey(at, step)));
    if (kept.length === 0) return;
    lines.push(`Course: ${path.subject}`);
    for (const step of kept) lines.push(`- ${step.title} | ${step.level}`);
  });
  return lines.join("\n");
}

/** The topics a sent answer left out, by `stepKey`: the inverse of `answerText`. A topic is kept
 * when a line of its course names its title and level, once. Null when the answer names none of
 * the card's topics, so it is not this card's. */
export function offIn(
  paths: PlannedPath[],
  answer: string,
): ReadonlySet<string> | null {
  const kept = new Set<string>();
  let course = -1;
  for (const line of answer.split("\n")) {
    if (line.startsWith("Course: ")) {
      const subject = line.slice("Course: ".length);
      const from = course;
      course = paths.findIndex(
        (path, at) => at > from && path.subject === subject,
      );
    } else if (course >= 0 && line.startsWith("- ")) {
      const topic = line.slice("- ".length);
      const found = paths[course].steps.findIndex(
        (step, at) =>
          !kept.has(stepKey(course, at)) &&
          `${step.title} | ${step.level}` === topic,
      );
      if (found >= 0) kept.add(stepKey(course, found));
    }
  }
  if (kept.size === 0) return null;
  const off = new Set<string>();
  paths.forEach((path, at) =>
    path.steps.forEach((_, step) => {
      if (!kept.has(stepKey(at, step))) off.add(stepKey(at, step));
    }),
  );
  return off;
}
