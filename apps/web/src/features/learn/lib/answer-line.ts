import type { Translate } from "@/lib/i18n-context";
import { formAnswerOf } from "./form-answer";
import { pathAnswerSummary } from "./path-card";
import { subjectAnswerOf } from "./subject-answer";

const FIRST_STRONG_ISOLATE = "\u2068";
const POP_ISOLATE = "\u2069";

/** A subject in the learner's sentence reads in its own direction, whichever way the sentence runs. */
const isolated = (text: string) =>
  `${FIRST_STRONG_ISOLATE}${text}${POP_ISOLATE}`;

/** What the learner's bubble says for a message a card wrote for them, in the learner's language:
 * the words the server reads stay on the wire, and the learner reads a line of their own. Null for
 * a message they typed. */
export function answerLine(content: string, t: Translate): string | null {
  const path = pathAnswerSummary(content);
  if (path) return t("chat.pathAnswer", path);
  const subject = subjectAnswerOf(content);
  if (subject) return t("chat.subjectAnswer", { subject: isolated(subject) });
  const form = formAnswerOf(content);
  if (!form) return null;
  return form.course
    ? t("chat.formAnswerCourse", form)
    : t("chat.formAnswer", form);
}
