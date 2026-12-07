import type { AboutYou } from "@/lib/content";

/** The tool the form answers with: the server checks the answer against the catalogue and returns
 * it as the form shows it (agent/details_answer.py). */
export const ANSWER_DETAILS = "answer_details";

export interface Answers {
  country: string;
  /** The language's code; empty on a form that offers none. */
  language: string;
  className: string;
  course: string;
}

/** The language the form starts on; none when the form offers none or does not list it. */
export const startingLanguage = (form: AboutYou): string =>
  form.language && form.languages?.some(({ code }) => code === form.language)
    ? form.language
    : "";

/** The form's answer as the tool takes it: the country by its code, and the language as the option
 * chosen with the one the form started on, so the server never works out again what the learner
 * saw. A form that offers no language sends none. */
export function answerArguments(
  form: AboutYou,
  answers: Answers,
): Record<string, unknown> {
  const option = form.languages?.find(({ code }) => code === answers.language);
  const started = startingLanguage(form);
  return {
    country: answers.country,
    className: answers.className,
    course: answers.course,
    ...(option ? { language: { code: option.code, name: option.name } } : {}),
    ...(option && started ? { startedOn: started } : {}),
  };
}
