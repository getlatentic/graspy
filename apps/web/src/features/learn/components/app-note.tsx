import { Link } from "react-router";
import { ArrowRight, CheckCircle2 } from "lucide-react";
import type { ChatMessage } from "@/lib/chat-db";
import { useI18n } from "@/lib/i18n-context";
import { buttonStyles } from "@/components/ui/button-styles";
import { SignInNudge } from "@/features/account/components/sign-in-nudge";

/** The app speaking quietly, in the tutor's column: one line saying what changed, a link to where
 * it shows when the change has one, and the offer to sign in when a visitor would lose it. The
 * conversation never leaves on its own. */
export function AppNote({ message }: { message: ChatMessage }) {
  const { t } = useI18n();
  const link = message.metadata?.link;
  return (
    <div className="flex flex-col items-start gap-2">
      <p className="flex items-start gap-1.5 text-sm text-muted">
        <CheckCircle2
          className="mt-0.5 size-4 shrink-0 text-success"
          aria-hidden="true"
        />
        <span dir="auto">{message.content}</span>
      </p>
      {link && (
        <Link to={link.to} className={buttonStyles("primary", "sm")}>
          {link.label}
          <ArrowRight className="size-4 rtl:rotate-180" aria-hidden="true" />
        </Link>
      )}
      {message.metadata?.signInOffer === "keep" && (
        <SignInNudge message={t("chat.signInKeep")} />
      )}
    </div>
  );
}
