import type { TutorCard } from "@/lib/a2a/reply-data";
import type { ChatMessage } from "@/lib/chat-db";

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

const holdsForm = (message: ChatMessage) =>
  message.sender === "ai" && message.metadata?.card?.resourceUri === DETAILS_UI;

/** The forms the learner has answered, by the message that holds the form: the learner's next
 * message after it is the form's answer. The conversation says so, so a form still shows what was
 * chosen where the view kept nothing, after a reload and on another device. */
export function answeredForms(
  messages: readonly ChatMessage[],
): ReadonlyMap<string, FormAnswer> {
  const answered = new Map<string, FormAnswer>();
  let open: string[] = [];
  for (const message of messages) {
    if (message.sender === "user") {
      const answer = formAnswerOf(message.content);
      if (answer) for (const id of open) answered.set(id, answer);
      open = [];
    } else if (holdsForm(message)) {
      open.push(message.id);
    }
  }
  return answered;
}

/** The card as a view is shown it once its form was answered: the choice rides in the result's
 * `_meta`, beside what the server put there. */
export function withAnswer(card: TutorCard, answer: FormAnswer): TutorCard {
  const { code, className, course } = answer;
  return {
    ...card,
    toolResult: {
      ...card.toolResult,
      _meta: {
        ...card.toolResult._meta,
        answered: { country: code, className, course },
      },
    },
  };
}
