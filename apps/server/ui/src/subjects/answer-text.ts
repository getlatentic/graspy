/** How the learner's answer begins, which the tutor's rules name (agent/subject_offer.py). */
export const ANSWER_HEAD = "I want to learn:";

/** The longest goal a learner may type, in characters as the server counts them: whole code
 * points (agent/title.py's MAX_GOAL). */
export const MAX_GOAL = 80;

/** At most `limit` whole characters of `text`: never half of one that takes two UTF-16 units. */
export const cutTo = (text: string, limit: number): string =>
  Array.from(text).slice(0, limit).join("");

/** A goal as one line: spaces collapsed, no closing full stop, cut to MAX_GOAL. */
export const cleanGoal = (typed: string): string =>
  cutTo(
    typed
      .replace(/\s+/g, " ")
      .trim()
      .replace(/[.\s]+$/, ""),
    MAX_GOAL,
  ).trim();

/** The message a tapped subject or a typed goal sends, in the same words whatever language the
 * learner reads the card in. */
export const answerText = (goal: string): string =>
  `${ANSWER_HEAD} ${cleanGoal(goal)}.`;
