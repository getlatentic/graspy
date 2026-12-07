import type { TutorAction } from "@/lib/a2a/reply-data";
import { replacesSavedLanguage } from "@/lib/form-language";

type SetDetails = Extract<TutorAction, { type: "set_details" }>;

/** The language the About you form confirmed. */
export interface ConfirmedLanguage {
  name: string;
  code: string;
  /** Whether it becomes the learner's saved language, as opposed to the language of this plan alone. */
  replaces: boolean;
}

/** The language an answer of the form confirmed, or null when it names none, as from a server that
 * does not ask for one. `startedOn` is the language the form started on. */
export function confirmedLanguage(
  said: SetDetails,
  startedOn: string,
): ConfirmedLanguage | null {
  const name = said.language?.trim();
  const code = said.languageCode?.trim();
  if (!name || !code) return null;
  return { name, code, replaces: replacesSavedLanguage(name, startedOn) };
}
