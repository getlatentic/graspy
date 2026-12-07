import type { ChatMessage } from "@/lib/chat-db";
import { ANSWER_DETAILS, lastAnswerOf } from "./answering-calls";
import type { AnsweredMeta } from "./answers-to";

/** The card that asks the learner their country and class. */
export const DETAILS_UI = "ui://graspy/details";

const isText = (value: unknown): value is string => typeof value === "string";

/** The code of the language the form's call chose; empty from a form that offered none. */
function languageCode(language: unknown): string | null {
  if (language === undefined) return "";
  const code = (language as { code?: unknown } | null)?.code;
  return isText(code) && code !== "" ? code : null;
}

/** The form's answer as its view shows it once answered, read from the call the learner's message
 * carries: the country by its code, and the language by its code when the form offered one. Null
 * for a message that carries no answer of the form. */
export function formAnswerOf(message: ChatMessage): AnsweredMeta | null {
  const answer = lastAnswerOf(message, ANSWER_DETAILS);
  if (!answer) return null;
  const { country, className, course = "" } = answer;
  const language = languageCode(answer.language);
  if (
    !isText(country) ||
    country.length !== 2 ||
    !isText(className) ||
    className === "" ||
    !isText(course) ||
    language === null
  ) {
    return null;
  }
  return {
    country: country.toUpperCase(),
    className,
    course,
    ...(language ? { language } : {}),
  };
}
