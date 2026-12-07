import type { PlannedPath } from "@/lib/content";

/** The tool the card answers with: the server checks the topics kept, and the turn the card's
 * message starts adds them to the plan (agent/path_answer.py). */
export const ANSWER_PATH = "answer_path";

/** What the learner may say is missing or wrong, at most (agent/path_card.py's MAX_CHANGES). */
export const MAX_CHANGES = 300;

/** A topic by its course and its place in it. */
export const stepKey = (path: number, step: number) => `${path}:${step}`;

/** The answer as the tool takes it: each course with a topic kept, in the card's order, and the
 * topics kept, each with its level. */
export function answerArguments(
  paths: PlannedPath[],
  off: ReadonlySet<string>,
): {
  courses: { subject: string; steps: { title: string; level: string }[] }[];
} {
  const courses = paths.map((path, at) => ({
    subject: path.subject,
    steps: path.steps
      .filter((_, step) => !off.has(stepKey(at, step)))
      .map(({ title, level }) => ({ title, level })),
  }));
  return { courses: courses.filter((course) => course.steps.length > 0) };
}
