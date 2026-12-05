import { useRef, useState } from "react";
import { BackLink } from "@/components/ui/back-link";
import { useLocation, useNavigate } from "react-router";
import {
  chatToReturnTo,
  hasEarlierEntry,
  lessonMadeInChat,
} from "@/features/learn/lib/lesson-opening";
import { useI18n } from "@/lib/i18n-context";
import { useLessonTopic } from "@/features/learn/hooks/use-lesson-topic";
import { useLessonCard } from "@/features/learn/hooks/use-lesson-card";
import { objectivesOf, openLesson } from "@/features/learn/lib/lesson-app";
import { lessonHost } from "@/features/learn/lib/lesson-host";
import { lessonProblem } from "@/features/learn/lib/lesson-problem";
import { LessonFinished } from "@/features/learn/components/lesson-finished";
import {
  LessonLoading,
  LessonProblemCard,
} from "@/features/learn/components/lesson-status";
import { AppFrame } from "@/features/learn/ui-apps/app-frame";
import { lessonPath, subjectPath } from "@/lib/learn-paths";
import { usePlan, useProgress } from "@/features/learn/learner-context";

type LessonTopic = ReturnType<typeof useLessonTopic>;

// The server's lesson view, framed as an MCP Apps host frames one.
export default function LessonPage() {
  const navigate = useNavigate();
  const { t } = useI18n();
  const lesson = useLessonTopic();
  // Opened from a card in the chat: the way back is that chat, as it was left.
  const { state } = useLocation();
  const { backToChat } = chatToReturnTo(state);
  const toSubject = subjectPath(lesson.slug);
  const back = () => navigate(toSubject);
  const leaving = useRef(false);
  // The card pushed this page onto the chat, so going back is the browser's own Back; a page
  // opened directly has no chat behind it, so it goes to the chat's address. Once is enough.
  const backFromChat = () => {
    if (!backToChat || leaving.current) return;
    leaving.current = true;
    if (hasEarlierEntry(window.history.state)) navigate(-1);
    else navigate(backToChat);
  };
  const openSubject = (url: string) => {
    if (url === toSubject) navigate(url);
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <nav>
        {backToChat ? (
          <BackLink onClick={backFromChat}>{t("lesson.backToChat")}</BackLink>
        ) : (
          <BackLink onClick={back}>
            {t("lesson.backTo", { subject: lesson.subjectName })}
          </BackLink>
        )}
      </nav>
      <LessonBody
        lesson={lesson}
        onBack={back}
        onOpen={openSubject}
        madeInChat={lessonMadeInChat(state)}
      />
    </div>
  );
}

function LessonBody({
  lesson: { slug, subject, subjectName, target, next },
  onBack,
  onOpen,
  madeInChat,
}: {
  lesson: LessonTopic;
  onBack: () => void;
  onOpen: (url: string) => void;
  madeInChat: string | undefined;
}) {
  const navigate = useNavigate();
  const { isLoaded } = usePlan();
  const progress = useProgress();
  const { key, card, failure, retry } = useLessonCard(target, madeInChat);
  const [finished, setFinished] = useState("");
  const [objectives, setObjectives] = useState<string[]>([]);

  const problem = lessonProblem({
    loaded: isLoaded,
    hasSubject: subject !== null,
    hasTarget: target !== null,
    failure,
    online: navigator.onLine,
  });
  if (problem) {
    return (
      <LessonProblemCard problem={problem} onRetry={retry} onBack={onBack} />
    );
  }
  if (!card || !target) return <LessonLoading topic={target?.topic} />;
  if (finished === key) {
    return (
      <LessonFinished
        topic={target.topic}
        subject={subjectName}
        objectives={
          objectives.length > 0 ? objectives : objectivesOf(card.toolResult)
        }
        next={next?.topic ?? null}
        onNext={() => next && navigate(lessonPath(slug, next.index))}
        onBack={onBack}
      />
    );
  }
  const host = lessonHost({
    target,
    card,
    marks: progress,
    onFinish: () => {
      setFinished(key);
      // Made while the learner reads this, so it is ready when they go on.
      if (next?.target) void openLesson(next.target).catch(() => undefined);
    },
    onObjectives: setObjectives,
    onOpen,
  });
  return <AppFrame card={card} host={host} />;
}
