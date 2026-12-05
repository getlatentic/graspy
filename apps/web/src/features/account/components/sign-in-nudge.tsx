import { useLocation } from "react-router";
import { rememberChat } from "@/lib/account/chat-return";
import { cn } from "@/lib/cn";
import { useSignInOffered } from "../hooks/use-sign-in-offered";
import { SignInLink } from "./sign-in-link";

/** Sign in, from wherever the visitor is: a chat or a lesson is where they come back to. */
export function SignInHere({ className }: { className?: string }) {
  const { pathname, search } = useLocation();
  return (
    <SignInLink
      className={className}
      onClick={() => rememberChat(`${pathname}${search}`)}
    />
  );
}

/** A way to sign in at a moment it pays off, for someone who has not: one quiet line, the words
 * that say why, if any, then the link. Nothing is blocked by it, and nothing shows once signed in. */
export function SignInNudge({
  message,
  className,
}: {
  message?: string;
  className?: string;
}) {
  if (!useSignInOffered()) return null;
  return (
    <p className={cn("text-sm text-muted", className)}>
      {message && <span dir="auto">{message} </span>}
      <SignInHere className="rounded-control underline underline-offset-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent" />
    </p>
  );
}
