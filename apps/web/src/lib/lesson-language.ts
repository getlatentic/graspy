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

function languageNamed(text: unknown): LessonLanguage | null {
  if (typeof text !== "string" || text.length > LONGEST_NAME) return null;
  const wanted = plain(text);
  for (const candidate of [wanted, plain(wanted.replace(REGION, ""))]) {
    const found = LESSON_LANGUAGES.find(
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

/** The English name lessons are made with for a language as anyone writes it, or English when
 * lessons cannot be written in it. */
export const canonicalLessonLanguage = (text: unknown): string =>
  languageNamed(text)?.name ?? DEFAULT_LESSON_LANGUAGE;

/** What a language is filed under: two writings of one language share it. */
export const lessonLanguageKey = (text: unknown): string =>
  languageNamed(text)?.code ?? "en";

/** The language the plan's lessons and courses are written in, by its English name: the one the
 * learner asked the tutor for, else the plan's own. The app's language follows the profile and is
 * not this. */
export const lessonLanguageOf = (plan: Written): string =>
  canonicalLessonLanguage(
    plan.lessonLanguage || plan.languageName || plan.language,
  );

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
