import type { ChatMessage } from "@/lib/chat-db";
import type { AnsweredMeta } from "./answers-to";

/** The card that proposes a path, whose topics the learner chooses among. */
export const PATH_UI = "ui://graspy/path";

/** How the card's answer begins, and so how the learner's reply to it reads (the server's
 * agent/path_answer.py, and the card's own words). */
const ANSWER_HEAD = "Add to my plan:";

/** Whether a message is worded as the answer of a path card, whichever card it follows. */
export const isPathAnswerText = (content: string): boolean =>
  content.startsWith(ANSWER_HEAD) &&
  content.split("\n").some((line) => line.startsWith("Course: "));

interface ShownPath {
  subject: string;
  steps: { title: string; level: string }[];
}

/** The courses of a path card, as far as they are well formed. */
function pathsOf(card: ChatMessage): ShownPath[] {
  const shown: { paths?: unknown } =
    card.metadata?.card?.toolResult.structuredContent ?? {};
  return Array.isArray(shown.paths) ? (shown.paths as ShownPath[]) : [];
}

/** A topic by its course and its place in it: the key the card's view keeps topics by
 * (apps/server/ui/src/path/answer-text.ts `stepKey`). */
const stepKey = (path: number, step: number) => `${path}:${step}`;

/** The learner's answer to a path card, as the card is told it: the topics it left out, by
 * `stepKey`. A topic is kept when a line of its course names its title and level, once. The host
 * trims what is sent, so a topic with no level ends in "|". Null when the message names no topic
 * of this card, which is then the learner's own words. */
export function pathAnswerOf(
  content: string,
  card: ChatMessage,
): AnsweredMeta | null {
  if (!isPathAnswerText(content)) return null;
  const paths = pathsOf(card);
  const kept = new Set<string>();
  let course = -1;
  for (const line of content.split("\n")) {
    if (line.startsWith("Course: ")) {
      const subject = line.slice("Course: ".length);
      const from = course;
      course = paths.findIndex(
        (path, at) => at > from && path.subject === subject,
      );
    } else if (course >= 0 && line.startsWith("- ")) {
      const topic = line.slice("- ".length).trimEnd();
      const found = paths[course].steps.findIndex(
        (step, at) =>
          !kept.has(stepKey(course, at)) &&
          `${step.title} | ${step.level}`.trimEnd() === topic,
      );
      if (found >= 0) kept.add(stepKey(course, found));
    }
  }
  if (kept.size === 0) return null;
  const off: string[] = [];
  paths.forEach((path, at) =>
    path.steps.forEach((_, step) => {
      if (!kept.has(stepKey(at, step))) off.push(stepKey(at, step));
    }),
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
    if (laterCard && !reply?.content.startsWith(ANSWER_HEAD)) {
      replaced.add(message.id);
    }
    laterCard = true;
  }
  return replaced;
}
