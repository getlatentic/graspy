import { useMemo } from "react";
import { Navigate, useLocation, useNavigate, useParams } from "react-router";
import { ChatView } from "@/features/learn/components/chat-view";
import { ChatContextBar } from "@/features/learn/components/chat-context-bar";
import type { DraftSeed } from "@/features/learn/components/chat-composer";
import type { ChatOpening } from "@/features/learn/hooks/use-open-chat";
import {
  ASK_HUB,
  scopeOf,
  targetFromParams,
  type ChatTarget,
} from "@/features/learn/lib/chat-targets";
import { usePlan } from "@/features/learn/learner-context";

/** The conversation named by the address, or `target` where the address names none. */
export default function ChatPage({ target: fixed }: { target?: ChatTarget }) {
  const params = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const { curriculum, isLoaded } = usePlan();

  const target = fixed ?? targetFromParams(params);
  const scope = target ? scopeOf(target, curriculum) : null;

  const opening = location.state as ChatOpening | null;
  const draft = opening?.draft;
  const seed = useMemo<DraftSeed | null>(
    () => (draft ? { text: draft, id: location.key } : null),
    [draft, location.key],
  );

  // Before the plan has loaded there is nothing to name a topic by. A plan with no subjects
  // yet, as the try link's, still holds the general conversation.
  if (!isLoaded || !curriculum?.planId) return null;
  if (!scope) return <Navigate to={ASK_HUB} replace />;

  return (
    <ChatView
      key={location.pathname}
      scope={scope}
      seed={seed}
      header={(welcoming) => (
        <ChatContextBar
          scope={scope}
          changeable
          welcoming={welcoming}
          // Going back returns to the lesson at the slide the learner left.
          onBackToLesson={opening?.fromLesson ? () => navigate(-1) : undefined}
        />
      )}
    />
  );
}
