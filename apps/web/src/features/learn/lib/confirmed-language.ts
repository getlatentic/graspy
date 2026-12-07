import type { TutorAction } from "@/lib/a2a/reply-data";
import { isSupportedLanguage } from "@/lib/locale";

type SetDetails = Extract<TutorAction, { type: "set_details" }>;

/** The language the About you form confirmed. */
export interface ConfirmedLanguage {
  /** The English name, which becomes the language of the plan's course. */
  name: string;
  /** The interface locale code that becomes the learner's saved language, or null when the
   * language stays this plan's alone: it was left as the chat or the device gave it, or the app
   * has no locale of that code. */
  saves: string | null;
}

/** The language an answer of the form confirmed, or null when it names none, as from a server that
 * does not ask for one. Whether the learner changed it is the server's reading of the card they
 * answered (`languageChanged`): it is never worked out again from what the app knows now. */
export function confirmedLanguage(said: SetDetails): ConfirmedLanguage | null {
  const name = said.language?.trim();
  const code = said.languageCode?.trim();
  if (!name || !code) return null;
  const saves = said.languageChanged === true && isSupportedLanguage(code);
  return { name, saves: saves ? code : null };
}
