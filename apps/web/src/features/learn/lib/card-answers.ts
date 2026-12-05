import type { TutorCard } from "@/lib/a2a/reply-data";
import type { ChatMessage } from "@/lib/chat-db";
import type { AnsweredMeta } from "./answers-to";
import { answeredForms, formAnswerMeta } from "./form-answer";
import { answeredSubjects, subjectAnswerMeta } from "./subject-answer";

/** Every card the learner has answered, by the message that holds it, as its view reads the
 * choice. */
export function answeredCards(
  messages: readonly ChatMessage[],
): ReadonlyMap<string, AnsweredMeta> {
  const answered = new Map<string, AnsweredMeta>();
  for (const [id, answer] of answeredForms(messages)) {
    answered.set(id, formAnswerMeta(answer));
  }
  for (const [id, answer] of answeredSubjects(messages)) {
    answered.set(id, subjectAnswerMeta(answer));
  }
  return answered;
}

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
