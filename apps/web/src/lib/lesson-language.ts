import type { CurriculumData } from "./curriculum-record";

type Written = Pick<
  CurriculumData,
  "language" | "languageName" | "lessonLanguage"
>;

interface LessonLanguage {
  code: string;
  name: string;
  aliases: string[];
}

/** The languages a lesson can be written in, as the server lists them (lesson-language.test.ts
 * holds this list to the server's). */
export const LESSON_LANGUAGES: readonly LessonLanguage[] = [
  { code: "en", name: "English", aliases: [] },
  { code: "yo", name: "Yoruba", aliases: ["Yorùbá", "Èdè Yorùbá"] },
  { code: "ha", name: "Hausa", aliases: [] },
  { code: "ig", name: "Igbo", aliases: ["Ibo"] },
  {
    code: "pcm",
    name: "Nigerian Pidgin",
    aliases: ["Pidgin", "Naija Pidgin"],
  },
];

/** Languages a plan or profile can name that lessons cannot be asked in, so each is told apart from
 * English when filed (lesson-language.test.ts holds this list to the server's). */
export const OTHER_LANGUAGES: readonly LessonLanguage[] = [
  { code: "es", name: "Spanish", aliases: ["Español"] },
  { code: "fr", name: "French", aliases: ["Français"] },
  { code: "ar", name: "Arabic", aliases: ["العربية"] },
  { code: "pt", name: "Portuguese", aliases: ["Português"] },
  { code: "de", name: "German", aliases: ["Deutsch"] },
  { code: "it", name: "Italian", aliases: ["Italiano"] },
  { code: "zh", name: "Chinese", aliases: ["Mandarin", "中文"] },
  { code: "hi", name: "Hindi", aliases: [] },
  { code: "sw", name: "Swahili", aliases: ["Kiswahili"] },
  { code: "am", name: "Amharic", aliases: [] },
  { code: "ru", name: "Russian", aliases: [] },
  { code: "ja", name: "Japanese", aliases: [] },
  { code: "ko", name: "Korean", aliases: [] },
  { code: "tr", name: "Turkish", aliases: [] },
  { code: "nl", name: "Dutch", aliases: [] },
];
const KNOWN_LANGUAGES = [...LESSON_LANGUAGES, ...OTHER_LANGUAGES];

export const DEFAULT_LESSON_LANGUAGE = "English";
const LONGEST_NAME = 80;
const REGION = /\s*\(.*\)\s*$|[-_][a-z]{2,4}$/;

const plain = (text: string) =>
  text
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean)
    .join(" ");

function languageNamed(
  text: unknown,
  pool: readonly LessonLanguage[],
): LessonLanguage | null {
  if (typeof text !== "string" || text.length > LONGEST_NAME) return null;
  const wanted = plain(text);
  for (const candidate of [wanted, plain(wanted.replace(REGION, ""))]) {
    const found = pool.find(
      (language) =>
        language.code === candidate ||
        [language.name, ...language.aliases].some(
          (spelling) => plain(spelling) === candidate,
        ),
    );
    if (found) return found;
  }
  return null;
}

/** The language a plan or profile names, as it is passed on: any short single-line name, supported
 * or not, since lessons and courses are written in the plan's own language. */
function cleaned(text: unknown): string | null {
  if (typeof text !== "string") return null;
  const name = text.trim();
  return name && name.length <= LONGEST_NAME && !/\p{Cc}/u.test(name)
    ? name
    : null;
}

/** The English name of a language lessons can be asked in, as anyone writes it; null for another. */
export const supportedLessonLanguage = (text: unknown): string | null =>
  languageNamed(text, LESSON_LANGUAGES)?.name ?? null;

/** What a language is filed under: its code when this app knows it, else its name in plain lower
 * case, so two writings of one language share it and Spanish is never English. */
export const lessonLanguageKey = (text: unknown): string =>
  languageNamed(text, KNOWN_LANGUAGES)?.code ??
  (plain(cleaned(text) ?? "")
    .replace(REGION, "")
    .trim() ||
    "en");

/** The language the plan itself is written for: what its lessons were written in before a learner
 * could ask for another. */
export const planLanguageOf = (plan: Written): string =>
  cleaned(plan.languageName) ??
  cleaned(plan.language) ??
  DEFAULT_LESSON_LANGUAGE;

/** The language the learner asked for this plan, by name, or null when they asked for none. It is
 * one lessons can be asked in, or the plan's own language, which they may ask for back. */
export function askedLanguageOf(plan: Written): string | null {
  const supported = supportedLessonLanguage(plan.lessonLanguage);
  if (supported) return supported;
  const own = planLanguageOf(plan);
  return cleaned(plan.lessonLanguage) &&
    lessonLanguageKey(plan.lessonLanguage) === lessonLanguageKey(own)
    ? own
    : null;
}

/** The language the learner saved for themselves, as their plan holds it, or null when it holds none. */
export const savedLanguageOf = (plan: Written): string | null =>
  cleaned(plan.languageName) ?? cleaned(plan.language);

/** The language the plan's lessons, courses and tutor are written in, by name: the one the learner
 * asked the tutor for, else the plan's own whatever it is. The app's language follows the profile
 * and is not this. */
export const lessonLanguageOf = (plan: Written): string =>
  askedLanguageOf(plan) ?? planLanguageOf(plan);

/** The plan with the language its lessons are written in taken from the plan it was made again
 * from: a plan made again is written for the learner's details, which hold no such language. */
export function keepingLessonLanguage(
  plan: CurriculumData,
  from: Pick<CurriculumData, "lessonLanguage"> | null,
): CurriculumData {
  return from?.lessonLanguage && !plan.lessonLanguage
    ? { ...plan, lessonLanguage: from.lessonLanguage }
    : plan;
}
