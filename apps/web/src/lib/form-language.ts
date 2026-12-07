import type { CurriculumData } from "./curriculum-record";
import {
  askedLanguageOf,
  lessonLanguageKey,
  planLanguageOf,
  savedLanguageOf,
  supportedLessonLanguage,
} from "./lesson-language";
import { getLanguageName } from "./locale";

/** What the About you form's language can start from, and what the app knows of each. */
export interface FormLanguageSources {
  /** The plan the form is for; null when the learner has none yet. */
  plan: CurriculumData | null;
  /** Whether the learner is signed in: only then is the plan's language one they saved. */
  signedIn: boolean;
  /** The language code of the device's locale, such as "es"; empty when it has none. */
  deviceLanguage: string;
}

/** The language of the device, named as a plan names a language: a locale lessons cannot be asked in
 * passes through, and English stands in only when the device has no locale. */
function deviceLanguageName(code: string): string {
  const name = code ? getLanguageName(code) : "";
  return planLanguageOf({ language: name, languageName: name });
}

/** The language the About you form starts on, and the course is written in unless the learner
 * changes it: the one they asked for in the chat, else the one they saved when signed in, else the
 * device's. A language mentioned in the chat is for this plan and is never the saved one. */
export function formLanguageOf({
  plan,
  signedIn,
  deviceLanguage,
}: FormLanguageSources): string {
  return (
    (plan && askedLanguageOf(plan)) ||
    (signedIn && plan && savedLanguageOf(plan)) ||
    deviceLanguageName(deviceLanguage)
  );
}

/** Whether the language the learner confirmed becomes their saved one: when they changed it from
 * the one the form started on, and when it is a language lessons cannot be asked in, which a plan
 * can hold only as its own. A language left as the chat or the device gave it is for this course
 * alone. */
export function replacesSavedLanguage(
  confirmed: string,
  startedOn: string,
): boolean {
  return (
    lessonLanguageKey(confirmed) !== lessonLanguageKey(startedOn) ||
    supportedLessonLanguage(confirmed) === null
  );
}
