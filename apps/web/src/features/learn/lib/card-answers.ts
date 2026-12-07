import type { TutorCard } from "@/lib/a2a/reply-data";
import type { ChatMessage } from "@/lib/chat-db";
import {
  cardAnswers,
  type AnsweredMeta,
  type CardAnswers,
  type CardReader,
} from "./answers-to";
import { CHOICE_UI, choiceAnswerOf } from "./choice-card";
import { DETAILS_UI, formAnswerOf } from "./form-answer";
import { legacyFormAnswerOf } from "./legacy-answers";
import { PATH_UI, pathAnswerOf } from "./path-card";
import {
  SUBJECTS_UI,
  subjectAnswerMeta,
  subjectAnswerOf,
} from "./subject-answer";

const READERS: Readonly<Record<string, CardReader>> = {
  [DETAILS_UI]: (message, card) =>
    formAnswerOf(message) ?? legacyFormAnswerOf(message, card),
  [SUBJECTS_UI]: ({ content }) => {
    const goal = subjectAnswerOf(content);
    return goal ? subjectAnswerMeta(goal) : null;
  },
  [PATH_UI]: pathAnswerOf,
  [CHOICE_UI]: ({ content }, card) => choiceAnswerOf(content, card),
};

/** The cards of a conversation the learner has answered, as their views read the choice, and the
 * learner's messages that were those answers. The one place that says whether a message is a
 * card's answer or the learner's own words. */
export const answersIn = (messages: readonly ChatMessage[]): CardAnswers =>
  cardAnswers(messages, READERS);

/** The card as a view is shown it once answered: the choice rides in the result's `_meta`, beside
 * what the server put there. */
export function withAnswered(
  card: TutorCard,
  answered: AnsweredMeta,
): TutorCard {
  return {
    ...card,
    toolResult: {
      ...card.toolResult,
      _meta: { ...card.toolResult._meta, answered },
    },
  };
}
