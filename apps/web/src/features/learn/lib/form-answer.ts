import type { ChatMessage } from "@/lib/chat-db";
import { answersTo, type AnsweredMeta } from "./answers-to";

/** The card that asks the learner their country and class. */
export const DETAILS_UI = "ui://graspy/details";

/** What the learner chose on the About you form. `code` finds the country on the card. */
export type FormAnswer = {
  country: string;
  code: string;
  className: string;
  course: string;
};

/** The form's answer as the server reads it back (agent/app_written.py ANSWER), whatever the
 * learner's language: "Country: Nigeria (NG). Class: SS 3." and, after school, "... Class:
 * Undergraduate. Course: Law." */
const ANSWER =
  /^Country: (?<country>.+?) \((?<code>[A-Z]{2})\)\. Class: (?<className>.+?)(?:\. Course: (?<course>.+))?\.$/;

/** What an answer of the form says, or null for any other message. */
export function formAnswerOf(content: string): FormAnswer | null {
  const found = ANSWER.exec(content.trim())?.groups;
  if (!found) return null;
  return {
    country: found.country,
    code: found.code,
    className: found.className,
    course: found.course ?? "",
  };
}

/** The forms the learner has answered, by the message that holds the form, and what they chose. */
export const answeredForms = (
  messages: readonly ChatMessage[],
): ReadonlyMap<string, FormAnswer> =>
  answersTo(messages, DETAILS_UI, formAnswerOf);

/** The choice as the form's view reads it from the result's `_meta`: the country by its code. */
export const formAnswerMeta = ({
  code,
  className,
  course,
}: FormAnswer): AnsweredMeta => ({ country: code, className, course });
