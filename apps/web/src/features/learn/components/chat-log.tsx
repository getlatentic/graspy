import { useMemo, useRef, useState } from "react";
import { ArrowDown } from "lucide-react";
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import type { TutorCard } from "@/lib/a2a/reply-data";
import type { ChatMessage } from "@/lib/chat-db";
import { cn } from "@/lib/cn";
import { useI18n } from "@/lib/i18n-context";
import { Spinner } from "@/components/ui/spinner";
import type { Turn } from "@/features/learn/lib/chat-turns";
import { withAnswered } from "@/features/learn/lib/card-answers";
import type {
  AnsweredMeta,
  CardAnswers,
} from "@/features/learn/lib/answers-to";
import { replacedPathCards } from "@/features/learn/lib/path-card";
import type { ConversationScroll } from "@/features/learn/hooks/use-conversation-scroll";
import { useRevealBlocks } from "@/features/learn/hooks/use-reveal-blocks";
import {
  ChatMessageItem,
  FailureNote,
} from "@/features/learn/components/chat-message";
import { AppFrame } from "@/features/learn/ui-apps/app-frame";
import type { ViewHost } from "@/features/learn/ui-apps/view-bridge";
import { TutorActivity } from "@/features/learn/components/tutor-activity";

interface ChatLogProps {
  scroll: ConversationScroll;
  /** Whether the conversation's stored messages have been read. */
  ready: boolean;
  turns: Turn[];
  /** The cards the learner has answered, and the messages that were those answers: a card shows
   * its answer, so the message is not shown. */
  answers: CardAnswers;
  welcome: string;
  /** A quiet line under the welcome of a conversation with nothing said yet. */
  note?: string;
  /** Nothing has been said: the welcome is the title of the screen, centred above the composer. */
  welcoming?: boolean;
  /** Beside a lesson, which has a heading of its own: the welcome is a smaller one. */
  compact?: boolean;
  hostFor: (message: ChatMessage) => ViewHost;
  /** The tool in use before the answer starts; undefined while nothing is awaited. */
  activity: string | null | undefined;
  changingPlan: boolean;
  /** Asks again a question the tutor never read. */
  onRetry: (message: ChatMessage) => void;
}

export function ChatLog({
  scroll,
  ready,
  turns,
  answers,
  welcome,
  note,
  welcoming = false,
  compact = false,
  hostFor,
  activity,
  changingPlan,
  onRetry,
}: ChatLogProps) {
  const { t } = useI18n();
  const lastTurn = turns[turns.length - 1];
  const lastMessage = lastTurn?.messages.at(-1);
  const arriving = useArriving(ready, turns);
  const unreadAtOpen = useUnreadAtOpen(ready, turns);
  const replaced = useMemo(
    () => replacedPathCards(turns.flatMap((turn) => turn.messages)),
    [turns],
  );

  return (
    <div
      className={cn(
        "relative flex flex-col",
        welcoming ? "mt-auto" : "min-h-0 flex-1",
      )}
    >
      {welcoming && (
        <WelcomeTitle welcome={welcome} note={note} compact={compact} />
      )}
      <div
        ref={scroll.listRef}
        role="log"
        aria-live="polite"
        aria-label={t("chat.aiTutorTitle")}
        className={cn(
          "relative px-4 sm:px-5",
          !welcoming &&
            "min-h-0 flex-1 overflow-y-auto overscroll-contain py-5",
        )}
      >
        <div ref={scroll.contentRef} className="mx-auto max-w-3xl space-y-6">
          {ready && !welcoming && turns.length === 0 && (
            <p className="rounded-card bg-accent-soft p-4 text-sm text-ink">
              {welcome}
            </p>
          )}
          {ready && !welcoming && turns.length === 0 && note && (
            <p className="px-1 text-xs text-muted">{note}</p>
          )}
          {turns.map((turn) => (
            <TurnSection
              key={turn.id}
              turn={turn}
              reserve={turn.id === scroll.liveTurn ? scroll.reserve : null}
              hostFor={hostFor}
              activity={turn === lastTurn ? activity : undefined}
              arriving={arriving}
              replaced={replaced}
              answers={answers}
            />
          ))}
          {activity === undefined &&
            lastMessage !== undefined &&
            (unreadAtOpen === lastMessage.id ||
              stoppedAnswer(lastMessage, answers)) && (
              <Unanswered message={lastMessage} onRetry={onRetry} />
            )}
          {changingPlan && (
            <p className="flex items-center gap-2 text-sm text-muted motion-safe:animate-enter">
              <Spinner />
              {t("chat.changingPlan")}
            </p>
          )}
        </div>
      </div>
      {!scroll.atEnd && (
        <JumpToLatest
          onJump={scroll.jumpToEnd}
          waiting={
            activity === undefined &&
            lastMessage?.metadata?.card !== undefined &&
            !answers.answered.has(lastMessage.id)
          }
        />
      )}
    </div>
  );
}

/** The welcome of an empty chat is the title of the screen, outside the live region of the log so
 * it is not announced as if it were a reply. */
function WelcomeTitle({
  welcome,
  note,
  compact,
}: {
  welcome: string;
  note?: string;
  compact: boolean;
}) {
  const Heading = compact ? "h2" : "h1";
  return (
    <div className="mx-auto max-w-3xl space-y-6 px-4 pt-5 text-center sm:px-5">
      <Heading
        className={cn(
          "text-balance font-display font-semibold text-ink motion-safe:animate-enter",
          compact ? "text-xl" : "text-3xl lg:text-4xl",
        )}
      >
        {welcome}
      </Heading>
      {note && <p className="px-1 text-xs text-muted">{note}</p>}
    </div>
  );
}

/** Only messages that arrive after the conversation opened animate in. */
function useArriving(ready: boolean, turns: Turn[]) {
  const [opened, setOpened] = useState<ReadonlySet<string> | null>(null);
  if (ready && opened === null) {
    setOpened(new Set(turns.flatMap((turn) => turn.messages.map((m) => m.id))));
  }
  return (id: string) => opened !== null && !opened.has(id);
}

/** The question a conversation opens on with no answer to it: its turn ended before the tutor
 * replied, and a failure shown then is not kept, so the learner is told again. A turn the learner
 * stopped is not a failure. */
function useUnreadAtOpen(ready: boolean, turns: Turn[]) {
  const [unread, setUnread] = useState<string | null | undefined>(undefined);
  if (ready && unread === undefined) {
    const last = turns.at(-1)?.messages.at(-1);
    const unanswered = last?.sender === "user" && !last.metadata?.stopped;
    setUnread(unanswered ? last.id : null);
  }
  return unread ?? null;
}

/** A card's answer whose turn the learner stopped: the card is locked and the answer is not
 * shown, so the learner is told it was not read and can send it again. */
const stoppedAnswer = (message: ChatMessage, answers: CardAnswers) =>
  answers.answerIds.has(message.id) && message.metadata?.stopped === true;

function Unanswered({
  message,
  onRetry,
}: {
  message: ChatMessage;
  onRetry: (message: ChatMessage) => void;
}) {
  const { t } = useI18n();
  return (
    <div className="space-y-2">
      <FailureNote text={t("chat.notAnswered")} />
      <button
        type="button"
        onClick={() => onRetry(message)}
        className="min-h-11 rounded-full border-2 border-line bg-surface px-4 py-2 text-sm font-semibold text-ink hover:border-accent focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
      >
        {t("chat.retry")}
      </button>
    </div>
  );
}

interface TurnSectionProps {
  turn: Turn;
  arriving: (id: string) => boolean;
  /** The height kept for the live turn; null for any other. */
  reserve: number | null;
  hostFor: (message: ChatMessage) => ViewHost;
  activity: string | null | undefined;
  /** The messages whose path card a newer one has replaced. */
  replaced: ReadonlySet<string>;
  answers: CardAnswers;
}

function TurnSection({
  turn,
  reserve,
  hostFor,
  activity,
  arriving,
  replaced,
  answers,
}: TurnSectionProps) {
  const { t } = useI18n();
  const messages = turn.messages.filter(
    (message) => !answers.answerIds.has(message.id),
  );
  // A card's answer shows in the card, so a turn that is only that has nothing to put in the
  // column until the tutor's activity or reply arrives.
  if (messages.length === 0 && activity === undefined) return null;
  return (
    <section
      data-turn={turn.id}
      className="space-y-4"
      style={reserve === null ? undefined : { minHeight: reserve }}
    >
      {messages.map((message) => (
        <MessageBlock
          key={message.id}
          message={message}
          arriving={arriving(message.id)}
          replaced={replaced.has(message.id)}
          answer={answers.answered.get(message.id)}
          host={hostFor(message)}
        />
      ))}
      {activity !== undefined && <TutorActivity tool={activity} />}
    </section>
  );
}

interface MessageBlockProps {
  message: ChatMessage;
  arriving: boolean;
  replaced: boolean;
  answer: AnsweredMeta | undefined;
  host: ViewHost;
}

/** One message and its card. The tutor's reply rises in block by block as it arrives; the
 * learner's own message fades in. */
function MessageBlock({
  message,
  arriving,
  replaced,
  answer,
  host,
}: MessageBlockProps) {
  const { t } = useI18n();
  const block = useRef<HTMLDivElement>(null);
  const fromTutor = message.sender !== "user";
  useRevealBlocks(
    block,
    arriving && fromTutor,
    `${message.content.length}:${message.metadata?.card ? 1 : 0}`,
  );
  return (
    <div
      ref={block}
      className={cn(
        "space-y-4",
        arriving && !fromTutor && "motion-safe:animate-enter",
      )}
    >
      <ChatMessageItem message={message} />
      {message.metadata?.card &&
        (replaced ? (
          <p className="text-sm text-muted">{t("chat.pathReplaced")}</p>
        ) : (
          <div data-reveal-item>
            <AppFrame
              card={cardOf(message.metadata.card, answer)}
              host={host}
            />
          </div>
        ))}
    </div>
  );
}

const cardOf = (card: TutorCard, answer: AnsweredMeta | undefined) =>
  answer ? withAnswered(card, answer) : card;

/** The way down to the latest message. While a question waits below, the button beats three
 * times, so a learner reading a long answer knows there is something to answer. */
function JumpToLatest({
  onJump,
  waiting,
}: {
  onJump: () => void;
  waiting: boolean;
}) {
  const { t } = useI18n();
  const button = useRef<HTMLButtonElement>(null);
  useGSAP(
    () => {
      if (!waiting) return;
      const motion = gsap.matchMedia();
      motion.add("(prefers-reduced-motion: no-preference)", () => {
        gsap.fromTo(
          button.current,
          { scale: 1 },
          {
            scale: 1.3,
            duration: 0.35,
            ease: "power2.inOut",
            yoyo: true,
            repeat: 5,
            clearProps: "transform",
          },
        );
      });
      return () => motion.revert();
    },
    { dependencies: [waiting], scope: button },
  );
  return (
    <div className="pointer-events-none absolute inset-x-0 bottom-3 flex justify-center">
      <button
        ref={button}
        type="button"
        onClick={onJump}
        aria-label={t("chat.jumpToLatest")}
        className="pointer-events-auto flex size-9 items-center justify-center rounded-full border border-line bg-surface text-ink shadow-md hover:border-accent"
      >
        <ArrowDown className="size-4" aria-hidden="true" />
      </button>
    </div>
  );
}
