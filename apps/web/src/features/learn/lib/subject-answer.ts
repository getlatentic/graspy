import type { AnsweredMeta } from "./answers-to";

/** The card of a class's subjects, to tap or to type another goal beside. */
export const SUBJECTS_UI = "ui://graspy/subjects";

/** What the learner's answer to the card says: the subject tapped or the goal typed. The card's
 * own words (apps/server/ui/src/subjects/answer-text.ts) and the tutor's rules name the same
 * ones. */
const ANSWER = /^I want to learn: (?<goal>.+)\.$/;

/** The subject or goal an answer of the subjects card names, or null for any other message. */
export function subjectAnswerOf(content: string): string | null {
  const goal = ANSWER.exec(content.trim())?.groups?.goal.trim();
  return goal ? goal : null;
}

export const subjectAnswerMeta = (goal: string): AnsweredMeta => ({ goal });
