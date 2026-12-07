import type { ChatMessage } from "@/lib/chat-db";
import type { AnsweredMeta } from "./answers-to";

// Before the form and the path card answered by a tools/call, their views wrote the answer as the
// learner's message. Conversations kept from then still hold those messages: they are read here
// only to show their card answered and to hide the message, never to save anything or to tell the
// tutor. A message that carries a call is read from its call instead.

const hasCalls = (message: ChatMessage): boolean =>
  (message.metadata?.appCalls?.length ?? 0) > 0;

/** "Country: Nigeria (NG). Language: Yoruba (yo). Class: SS 3." and, after school,
 * "... Class: Undergraduate. Course: Law."; the language was left out by a form that offered none,
 * and a changed one read "(ha, was yo)". */
const FORM_ANSWER =
  /^Country: .+? \((?<code>[A-Z]{2})\)\. (?:Language: .+? \((?<language>[^(),]{2,80})(?:, was [^()]{2,80})?\)\. )?Class: (?<className>.+?)(?:\. Course: (?<course>.+))?\.$/;

/** The form's answer a message kept from before the form answered by a call wrote. */
export function legacyFormAnswerOf(message: ChatMessage): AnsweredMeta | null {
  if (hasCalls(message)) return null;
  const found = FORM_ANSWER.exec(message.content.trim())?.groups;
  if (!found) return null;
  return {
    country: found.code,
    className: found.className,
    course: found.course ?? "",
    ...(found.language ? { language: found.language } : {}),
  };
}

const PATH_HEAD = "Add to my plan:";
const COURSE = "Course: ";
const TOPIC = "- ";
const LEVEL = " | ";

export interface LegacyCourse {
  subject: string;
  steps: { title: string; level: string }[];
}

/** "- Fractions | JSS 1", or "- Fractions |" for a topic with no level, which the host trimmed. */
function stepOf(line: string): { title: string; level: string } {
  const topic = line.slice(TOPIC.length).trimEnd();
  if (topic.endsWith(LEVEL.trimEnd())) {
    return { title: topic.slice(0, -LEVEL.trimEnd().length), level: "" };
  }
  const at = topic.lastIndexOf(LEVEL);
  return at < 0
    ? { title: topic, level: "" }
    : { title: topic.slice(0, at), level: topic.slice(at + LEVEL.length) };
}

/** The courses a message kept from before the path card answered by a call chose:
 * "Add to my plan:", then a "Course: <name>" line and "- <topic> | <level>" lines for each. Null for
 * any other message. */
export function legacyPathCoursesOf(
  message: ChatMessage,
): LegacyCourse[] | null {
  if (hasCalls(message) || !message.content.startsWith(PATH_HEAD)) return null;
  const courses: LegacyCourse[] = [];
  for (const line of message.content.split("\n")) {
    if (line.startsWith(COURSE)) {
      courses.push({ subject: line.slice(COURSE.length), steps: [] });
    } else if (line.startsWith(TOPIC) && courses.length > 0) {
      courses[courses.length - 1].steps.push(stepOf(line));
    }
  }
  return courses.length > 0 ? courses : null;
}
