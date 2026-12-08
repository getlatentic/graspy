/** The tool the form answers with: the server checks the answer against the catalogue and returns
 * it as the form shows it (agent/details_answer.py). */
export const ANSWER_DETAILS = "answer_details";

export interface Answers {
  country: string;
  className: string;
  /** What they study; empty for a school class and on a form that does not ask it. */
  course: string;
}

/** The form's answer as the tool takes it: the country by its code, and nothing the view keeps
 * for itself. */
export const answerArguments = ({
  country,
  className,
  course,
}: Answers): Record<string, unknown> => ({ country, className, course });
