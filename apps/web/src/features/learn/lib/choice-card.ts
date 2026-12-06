import type { ChatMessage } from "@/lib/chat-db";
import type { AnsweredMeta } from "./answers-to";
import { DETAILS_UI } from "./form-answer";
import { PATH_UI } from "./path-card";
import { SUBJECTS_UI } from "./subject-answer";

/** A question to answer by a tap, which only the latest message may still be answered. */
export const CHOICE_UI = "ui://graspy/choice";

/** Whether a card asks the learner something to answer: a choice, the form, the subjects of their
 * class, or the topics of a path to choose among. */
export const asksLearner = (resourceUri: string | undefined): boolean =>
  resourceUri === CHOICE_UI ||
  resourceUri === DETAILS_UI ||
  resourceUri === SUBJECTS_UI ||
  resourceUri === PATH_UI;

/** Whether the conversation waits on a question the learner has not answered: one decision at a
 * time, so nothing else asks them to decide meanwhile. */
export function awaitsChoice(last: ChatMessage | undefined): boolean {
  return last?.sender === "ai" && asksLearner(last.metadata?.card?.resourceUri);
}

/** The answer of a choice card is the words of the option tapped, so a message answers the card
 * when it is exactly one of the card's options. */
export function choiceAnswerOf(
  content: string,
  card: ChatMessage,
): AnsweredMeta | null {
  const shown: { options?: unknown } =
    card.metadata?.card?.toolResult.structuredContent ?? {};
  const chosen =
    Array.isArray(shown.options) && shown.options.includes(content);
  return chosen ? { option: content } : null;
}
