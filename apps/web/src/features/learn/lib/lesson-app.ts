import type { CallToolResult } from "@modelcontextprotocol/client";
import type { TutorCard } from "@/lib/a2a/reply-data";
import {
  topicsOf,
  type CurriculumData,
  type CurriculumSubject,
} from "@/lib/curriculum-record";
import { lessonLanguageOf, planLanguageOf } from "@/lib/lesson-language";
import { callAppTool, openToolView, viewOf } from "@/lib/mcp/server";
import { goalIndex, topicLevel } from "./curriculum-edit";

const GIVE_LESSON = "give_lesson";
const LESSON_PROGRESS = "lesson_progress";
export const FINISH_LESSON = "finish_lesson";
const WATCH_MS = 2500;

/** Mirrors the server's lessons/making.LessonTarget. */
export interface LessonTarget {
  planId: string;
  subjectSlug: string;
  subject: string;
  topicIndex: number;
  topic: string;
  totalTopics: number;
  country: string;
  language: string;
  /** The plan's own language, which a lesson kept before languages could be asked for is in. */
  planLanguage?: string;
  gradeLevel: string;
  /** A path goal's unlearnt earlier steps, which its lesson recaps. */
  buildsOn?: string[];
}

interface LessonState {
  status: "making" | "ready" | "failed";
  whole: boolean;
  lesson: unknown;
  /** The record's id for the lesson once it is kept; older servers leave it out. */
  lessonId?: string | null;
}

export function lessonTarget(
  plan: CurriculumData,
  subject: CurriculumSubject,
  topicIndex: number,
  learnt: (index: number) => boolean = () => false,
): LessonTarget | null {
  const topics = topicsOf(plan, subject.slug);
  const topic = topics[topicIndex];
  if (!topic) return null;
  const buildsOn =
    topicIndex === goalIndex(plan, subject.slug)
      ? topics.slice(0, topicIndex).filter((_, index) => !learnt(index))
      : [];
  return {
    planId: plan.planId,
    subjectSlug: subject.slug,
    subject: subject.name,
    topicIndex,
    topic,
    totalTopics: topics.length,
    country: plan.country,
    language: lessonLanguageOf(plan),
    planLanguage: planLanguageOf(plan),
    gradeLevel: topicLevel(plan, subject, topic),
    ...(buildsOn.length ? { buildsOn } : {}),
  };
}

function nextTopicAfter(
  topics: string[],
  current: number,
  learnt: (index: number) => boolean,
): number {
  const open = (index: number) => index !== current && !learnt(index);
  const after = topics.findIndex((_, index) => index > current && open(index));
  return after >= 0 ? after : topics.findIndex((_, index) => open(index));
}

export function nextLesson(
  plan: CurriculumData,
  subject: CurriculumSubject,
  current: number,
  learnt: (index: number) => boolean,
): { index: number; topic: string; target: LessonTarget | null } | null {
  const topics = topicsOf(plan, subject.slug);
  const index = nextTopicAfter(topics, current, learnt);
  if (index < 0) return null;
  return {
    index,
    topic: topics[index],
    target: lessonTarget(plan, subject, index, learnt),
  };
}

/** `attempt` goes up only when the learner retries after a failure. `lessonId` names a lesson
 * the chat already made for this topic, which is then the one opened. */
export function openLesson(
  target: LessonTarget,
  attempt = 0,
  lessonId?: string,
): Promise<TutorCard> {
  return openToolView(GIVE_LESSON, {
    target,
    attempt,
    ...(lessonId ? { lessonId } : {}),
  });
}

/**
 * The lesson as `openLesson` would open it, asked with lesson_progress, which never starts one:
 * give_lesson would pay to make a lesson the learner has not opened.
 */
export async function keptLesson(target: LessonTarget): Promise<TutorCard> {
  const toolInput = { target, attempt: 0 };
  const resourceUri = await viewOf(GIVE_LESSON);
  const toolResult = await callAppTool(LESSON_PROGRESS, toolInput);
  if (toolResult.isError)
    throw new Error(`The lesson on ${target.topic} was refused`);
  return { resourceUri, toolName: GIVE_LESSON, toolInput, toolResult };
}

export function lessonStateOf(result: CallToolResult): LessonState | null {
  const state = result.structuredContent as Partial<LessonState> | undefined;
  return typeof state?.status === "string" ? (state as LessonState) : null;
}

export function objectivesOf(result: CallToolResult | undefined): string[] {
  const lesson = (result && lessonStateOf(result)?.lesson) as {
    objectives?: unknown;
  } | null;
  const objectives = lesson?.objectives;
  return Array.isArray(objectives)
    ? objectives.filter((item): item is string => typeof item === "string")
    : [];
}

export const isLessonTool = (name: string) =>
  name === GIVE_LESSON || name === LESSON_PROGRESS;

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

export class LessonTooSlow extends Error {
  constructor() {
    super("The lesson took too long to make");
    this.name = "LessonTooSlow";
  }
}

export class LessonWaitStopped extends Error {
  constructor() {
    super("Nobody is waiting for the lesson any more");
    this.name = "LessonWaitStopped";
  }
}

async function watchLesson(
  target: LessonTarget,
  stopped: () => boolean,
): Promise<LessonState> {
  let state = lessonStateOf((await openLesson(target)).toolResult);
  while (state?.status === "making" && !stopped()) {
    await wait(WATCH_MS);
    if (stopped()) break;
    state = lessonStateOf(await callAppTool(LESSON_PROGRESS, { target }));
  }
  if (state?.status !== "ready" || !state.lesson) {
    throw new Error("The lesson could not be made");
  }
  return state;
}

export interface LessonWait {
  /** The longest wait in all; one call that hangs counts. Unset, for ever. */
  limitMs?: number;
  /** Ends the wait, and its polling, when aborted. */
  signal?: AbortSignal;
}

/** Waits until the lesson is made. The server keeps making it however the wait ends. */
export async function lessonMade(
  target: LessonTarget,
  { limitMs, signal }: LessonWait = {},
): Promise<LessonState> {
  if (signal?.aborted) throw new LessonWaitStopped();
  if (limitMs === undefined && !signal) return watchLesson(target, () => false);
  let stopped = false;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let onAbort = () => {};
  const ended = new Promise<never>((_, reject) => {
    const end = (error: Error) => {
      stopped = true;
      reject(error);
    };
    onAbort = () => end(new LessonWaitStopped());
    if (limitMs !== undefined) {
      timer = setTimeout(() => end(new LessonTooSlow()), limitMs);
    }
    signal?.addEventListener("abort", onAbort, { once: true });
  });
  try {
    return await Promise.race([watchLesson(target, () => stopped), ended]);
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", onAbort);
  }
}
