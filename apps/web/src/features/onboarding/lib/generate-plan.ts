import { CurriculumAccumulator } from "@/features/learn/lib/curriculum-accumulator";
import { streamCurriculum, type CurriculumRequest } from "@/lib/curriculum-api";
import {
  deleteCurriculum,
  getCurriculum,
  saveCurriculum,
} from "@/lib/curriculum-db";
import type { CurriculumData } from "@/lib/curriculum-record";
import { canonicalLessonLanguage } from "@/lib/lesson-language";
import { planDetails } from "@/lib/plan-details";
import type { LearnerDetails } from "@/lib/user-storage";

/** The plan asked for, and the learner it is for. */
export interface PlanOrder {
  request: CurriculumRequest;
  learner: LearnerDetails;
}

export interface GenerationStats {
  subjectCount: number;
  topicCount: number;
}

/** Returns the last error the stream sent. */
async function followStream(
  request: CurriculumRequest,
  accumulator: CurriculumAccumulator,
): Promise<string | undefined> {
  let failure: string | undefined;
  for await (const event of streamCurriculum(request)) {
    if (event.type === "error") failure = event.message;
    else if (event.type !== "status") accumulator.apply(event);
  }
  return failure;
}

/** The language the plan the learner has now is written in, when they asked the tutor for one:
 * a plan made again is written in it too. */
async function askedLanguage(): Promise<{ lessonLanguage?: string }> {
  const previous = await getCurriculum().catch(() => null);
  return previous?.lessonLanguage
    ? { lessonLanguage: canonicalLessonLanguage(previous.lessonLanguage) }
    : {};
}

/** The plan of a class that learns by voice alone: who it is for, which the learner's
 * devices share, and no subjects, so the model is not asked. Replaces any plan they had, and keeps
 * the language they asked for. */
export async function keepVoiceOnlyPlan(
  learner: LearnerDetails,
): Promise<CurriculumData> {
  return saveCurriculum({
    ...planDetails(learner),
    ...(await askedLanguage()),
    subjects: [],
    topics: {},
    assessment: { nextSubject: null },
  });
}

/** Replaces any plan the learner had, in the language they asked the tutor for when they did. The
 * server is sent English names. */
export async function generatePlan({
  request,
  learner,
}: PlanOrder): Promise<GenerationStats> {
  const details = planDetails(learner);
  const asked = await askedLanguage();
  const country = details.country;
  const language = asked.lessonLanguage ?? details.language;
  try {
    await deleteCurriculum();
  } catch (e) {
    console.warn("Failed to clear previous curriculum:", e);
  }

  const accumulator = new CurriculumAccumulator();
  const failure = await followStream(
    { ...request, country, language },
    accumulator,
  );
  if (failure) throw new Error(failure);

  const { subjects, topics, sources } = accumulator;
  await saveCurriculum({
    ...details,
    ...asked,
    gradeLevel: details.gradeLevel || "middle school",
    subjects,
    topics,
    sources,
    assessment: { nextSubject: accumulator.firstSubject?.slug || null },
  });
  return {
    subjectCount: subjects.length,
    topicCount: Object.values(topics).reduce((n, list) => n + list.length, 0),
  };
}
