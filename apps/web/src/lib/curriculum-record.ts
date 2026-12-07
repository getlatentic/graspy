import type { Names } from "./education-api";

export interface CurriculumData {
  id: string;
  // Changes only when the plan is made again.
  planId: string;
  country: string;
  countryName?: string;
  language: string;
  languageName?: string;
  gradeLevel: string;
  // The learner's details as their profile keeps them; plans from earlier versions lack them.
  countryCode?: string;
  languageCode?: string;
  /** The language the learner asked the tutor to write their lessons in, by its English name.
   * Without it the plan's own language applies. It is not the app's language. */
  lessonLanguage?: string;
  /** Made by the try link's chat, for a learner with no class or subject yet. It travels with
   * the plan to the learner's other devices, and is no longer in force once a subject is. */
  startedInChat?: boolean;
  system?: string;
  level?: string;
  levelNames?: Names | null;
  course?: string;
  subjects: CurriculumSubject[];
  topics?: Record<string, string[]>;
  // By subject slug: the official curriculum its topics come from. A subject without one was planned by a model.
  sources?: Record<string, CurriculumSource>;
  // Path topics' levels by subject slug, then topic; others are at gradeLevel.
  levels?: Record<string, Record<string, string>>;
  // By path subject slug: the topic the learner asked to learn.
  goals?: Record<string, string>;
  activeSession?: LearningSession;
  assessment?: {
    nextSubject: string | null;
  };
  createdAt: number;
  updatedAt: number;
}

/** An official curriculum edition graspy holds, as the server names it. */
export interface CurriculumSource {
  packageId: string;
  packageRevision: number;
  authority: string;
  title: string;
  edition: string;
}

export interface LearningSession {
  subject: string;
  topic: string;
  topicIndex: number;
  phase: "explanation" | "practice" | "feedback" | "complete";
}

export interface CurriculumSubject {
  name: string;
  slug: string;
}

export function topicsOf(
  curriculum: CurriculumData | null,
  subjectSlug: string,
): string[] {
  return curriculum?.topics?.[subjectSlug] ?? [];
}

export function planIdFor(createdAt: number): string {
  return `plan-${createdAt}`;
}
