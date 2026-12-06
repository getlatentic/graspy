import { useCallback } from "react";
import type { CurriculumData } from "@/lib/curriculum-record";
import { useI18n } from "@/lib/i18n-context";
import type { ActionOf } from "./use-chat-plan-edits";
import type { LearnerPlan } from "./use-learner-plan";

interface LanguageChangeDeps extends Pick<LearnerPlan, "applyCurriculum"> {
  /** The plan as it is now. */
  read: () => CurriculumData | null;
  onFailure: (message: string) => void | Promise<void>;
}

/** The language the learner asked for in the chat is kept on their plan, where the lessons and
 * courses made for them read it. The app's own language and the learner's details are left as
 * they are, since the interface follows the profile. */
export function useLanguageChange({
  read,
  applyCurriculum,
  onFailure,
}: LanguageChangeDeps) {
  const { t } = useI18n();

  return useCallback(
    async (said: ActionOf<"set_language">) => {
      const plan = read();
      try {
        if (!plan) throw new Error("No plan to keep the language on");
        await applyCurriculum({ ...plan, lessonLanguage: said.language });
      } catch (error) {
        console.error("Keeping the lesson language failed:", error);
        await onFailure(t("chat.languageNotKept"));
      }
    },
    [applyCurriculum, onFailure, read, t],
  );
}
