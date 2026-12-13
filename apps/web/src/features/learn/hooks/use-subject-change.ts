import { useCallback, useState } from "react";
import type { ChatLink } from "@/lib/chat-db";
import type { CurriculumData } from "@/lib/curriculum-record";
import { useI18n } from "@/lib/i18n-context";
import { SUBJECTS_PATH, subjectPath } from "@/lib/learn-paths";
import { changeSubjects } from "../lib/change-subjects";
import { namesAfter } from "../lib/curriculum-edit";
import { safeNote } from "../lib/safe-note";
import type { ActionOf } from "./use-chat-plan-edits";
import type { LearnerPlan } from "./use-learner-plan";

interface SubjectChangeDeps extends Pick<LearnerPlan, "applyCurriculum"> {
  /** The plan as it is now, after the edits made before this one. */
  read: () => CurriculumData | null;
  onDone: (message: string, link?: ChatLink) => void | Promise<void>;
  onFailure: (message: string) => void | Promise<void>;
  confirmDrop: (change: {
    type: "change_subjects";
    names: string[];
    removed: string[];
  }) => void;
}

/** What the chat says after the plan changed: a single new subject opens its own learning path,
 * and any other change points to the subjects. */
function noteAfter(
  before: CurriculumData,
  after: CurriculumData,
  t: ReturnType<typeof useI18n>["t"],
): [string, ChatLink] {
  const had = new Set(before.subjects.map((subject) => subject.slug));
  const added = after.subjects.filter((subject) => !had.has(subject.slug));
  if (added.length === 1) {
    const [subject] = added;
    return [
      t("chat.subjectReady", { subject: subject.name }),
      { label: t("chat.openSubject"), to: subjectPath(subject.slug) },
    ];
  }
  return [
    t("chat.subjectsChanged"),
    { label: t("chat.seeSubjects"), to: SUBJECTS_PATH },
  ];
}

/** Dropping a subject clears its progress, so it waits for the learner. */
export function useSubjectChange({
  read,
  applyCurriculum,
  onDone,
  onFailure,
  confirmDrop,
}: SubjectChangeDeps) {
  const { t } = useI18n();
  const [changing, setChanging] = useState(false);

  const setSubjects = useCallback(
    async (names: string[]) => {
      const current = read();
      if (!current) return;
      setChanging(true);
      let next: CurriculumData;
      try {
        next = await changeSubjects(current, names);
        await applyCurriculum(next);
      } catch (error) {
        console.error("Changing subjects from the chat failed:", error);
        await safeNote(onFailure)(t("chat.planChangeFailed"));
        setChanging(false);
        return;
      }
      try {
        await safeNote(onDone)(...noteAfter(current, next, t));
      } finally {
        setChanging(false);
      }
    },
    [applyCurriculum, onDone, onFailure, read, t],
  );

  const askToChange = useCallback(
    async ({ add, remove }: ActionOf<"change_subjects">) => {
      const current = read();
      if (!current) return;
      const names = namesAfter(current.subjects, add, remove);
      const removed = current.subjects
        .map((subject) => subject.name)
        .filter((name) => !names.includes(name));
      if (removed.length > 0) {
        confirmDrop({ type: "change_subjects", names, removed });
      } else {
        await setSubjects(names);
      }
    },
    [confirmDrop, read, setSubjects],
  );

  return { setSubjects, askToChange, changing };
}
