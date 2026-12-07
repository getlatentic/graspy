import type { AnsweredMeta } from "./answers-to";

/** The card that asks the learner their country and class. */
export const DETAILS_UI = "ui://graspy/details";

/** What the learner chose on the About you form. `code` finds the country on the card. */
export type FormAnswer = {
  country: string;
  code: string;
  /** The code of the language the learner chose for the course; empty when the form offered none. */
  language: string;
  className: string;
  course: string;
};

/** The form's answer as the server reads it back (agent/app_written.py ANSWER), whatever the
 * learner's language: "Country: Nigeria (NG). Language: Yoruba (yo). Class: SS 3." and, after
 * school, "... Class: Undergraduate. Course: Law." The language is left out by a form that offers
 * none. */
const ANSWER =
  /^Country: (?<country>.+?) \((?<code>[A-Z]{2})\)\. (?:Language: .+? \((?<language>[^(),]{2,80})(?:, was [^()]{2,80})?\)\. )?Class: (?<className>.+?)(?:\. Course: (?<course>.+))?\.$/;

/** What an answer of the form says, or null for any other message. */
export function formAnswerOf(content: string): FormAnswer | null {
  const found = ANSWER.exec(content.trim())?.groups;
  if (!found) return null;
  return {
    country: found.country,
    code: found.code,
    language: found.language ?? "",
    className: found.className,
    course: found.course ?? "",
  };
}

/** The choice as the form's view reads it from the result's `_meta`: the country by its code. */
export const formAnswerMeta = ({
  code,
  language,
  className,
  course,
}: FormAnswer): AnsweredMeta => ({
  country: code,
  className,
  course,
  ...(language ? { language } : {}),
});
