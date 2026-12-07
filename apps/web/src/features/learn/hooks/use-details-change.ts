import { useCallback } from "react";
import { saveDetails } from "@/features/onboarding/lib/details-save";
import { currentAccount } from "@/lib/account/account-store";
import type { CurriculumData } from "@/lib/curriculum-record";
import { formLanguageOf } from "@/lib/form-language";
import { useI18n } from "@/lib/i18n-context";
import { detectLocale } from "@/lib/locale-detector";
import { getUserProfile } from "@/lib/user-storage";
import { confirmedLanguage } from "../lib/confirmed-language";
import { detailsSaid } from "../lib/said-details";
import type { ActionOf } from "./use-chat-plan-edits";
import type { LearnerPlan } from "./use-learner-plan";

interface DetailsChangeDeps extends Pick<LearnerPlan, "applyCurriculum"> {
  /** The plan as it is now. */
  read: () => CurriculumData | null;
  onFailure: (message: string) => void | Promise<void>;
}

/** What the learner tells the tutor of their school is kept as the details page keeps it, so
 * the subjects added after it are written for their class. It fills in the details of a learner
 * with no class or subject yet, and never changes anyone else's. The language the form confirmed
 * is the plan's language for its course, and the learner's saved one only when they changed it. */
export function useDetailsChange({
  read,
  applyCurriculum,
  onFailure,
}: DetailsChangeDeps) {
  const { t } = useI18n();

  return useCallback(
    async (said: ActionOf<"set_details">) => {
      const profile = getUserProfile();
      // The server refuses a learner who has a class or a subject; what the model sends is not
      // trusted to: only a learner with neither is filled in.
      if (profile?.gradeLevel || (read()?.subjects.length ?? 0) > 0) return;
      const language = confirmedLanguage(
        said,
        formLanguageOf({
          plan: read(),
          signedIn: currentAccount() !== null,
          deviceLanguage: detectLocale().language,
        }),
      );
      const kept = await detailsSaid(
        said,
        profile,
        undefined,
        language?.replaces ? language.code : undefined,
      ).catch(() => null);
      const result = kept
        ? await saveDetails(kept.details, kept.voiceOnly, (plan) =>
            applyCurriculum(
              language ? { ...plan, lessonLanguage: language.name } : plan,
            ),
          )
        : "failed";
      if (result === "failed") await onFailure(t("chat.detailsNotKept"));
    },
    [applyCurriculum, onFailure, read, t],
  );
}
