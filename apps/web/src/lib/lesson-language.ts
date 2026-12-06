import type { CurriculumData } from "./curriculum-record";

type Written = Pick<
  CurriculumData,
  "language" | "languageName" | "lessonLanguage"
>;

/** The language the plan's lessons and courses are written in, by its English name: the one the
 * learner asked the tutor for, else the plan's own. The app's language follows the profile and is
 * not this. */
export const lessonLanguageOf = (plan: Written): string =>
  plan.lessonLanguage || plan.languageName || plan.language;

/** The plan with the language its lessons are written in taken from the plan it was made again
 * from: a plan made again is written for the learner's details, which hold no such language. */
export function keepingLessonLanguage(
  plan: CurriculumData,
  from: Pick<CurriculumData, "lessonLanguage">,
): CurriculumData {
  return from.lessonLanguage && !plan.lessonLanguage
    ? { ...plan, lessonLanguage: from.lessonLanguage }
    : plan;
}
