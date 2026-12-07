import type { CurriculumRequest } from "@/lib/curriculum-api";
import type { CurriculumData } from "@/lib/curriculum-record";
import { lessonLanguageOf } from "@/lib/lesson-language";
import { getLanguageName } from "@/lib/locale";
import { getUserProfile, type UserProfile } from "@/lib/user-storage";
import { pathsOf } from "./curriculum-edit";

/** The language is the one topics are written in, by the English name the server reads: the
 * profile's, unless the learner asked the tutor for another for their lessons. */
export function curriculumRequest(
  profile: UserProfile,
  subjects: string[] = profile.preferredSubjects,
  language: string = getLanguageName(profile.language),
): CurriculumRequest {
  return {
    country: profile.country,
    language,
    gradeLevel: profile.gradeLevel,
    subjects,
    system: profile.system,
    level: profile.level,
  };
}

/** Whether a plan is still to be made: the learner has no subjects, and the server has said
 * their class learns by slides and voice. */
export const planWanted = (
  curriculum: CurriculumData | null,
  voiceOnly: boolean | null,
): boolean => !curriculum?.subjects.length && voiceOnly === false;

/** Paths are left out: they stay as the learner accepted them. */
export function rebuildRequest(
  curriculum: CurriculumData,
): CurriculumRequest | null {
  const profile = getUserProfile();
  const paths = new Set(pathsOf(curriculum));
  const names = curriculum.subjects
    .filter((subject) => !paths.has(subject))
    .map((subject) => subject.name);
  // An empty list asks the server to invent a whole curriculum.
  return profile && names.length > 0
    ? curriculumRequest(profile, names, lessonLanguageOf(curriculum))
    : null;
}
