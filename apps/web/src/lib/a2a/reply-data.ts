// Everything here arrives from the network, so each field is checked before it is trusted.
// The server exports its shape to reply-contract.json, which the tests hold this file to.
import type { CallToolResult } from "@modelcontextprotocol/client";

export const ROLE_AGENT = 2;

/** Each has its own chat.activity message in every locale. */
export const TUTOR_TOOLS = [
  "calculate",
  "open_subject",
  "open_topic",
  "add_topic",
  "propose_path",
  "change_subjects",
  "rebuild_plan",
  "give_practice",
  "give_passage",
  "give_choice",
  "ask_about_you",
  "offer_subjects",
  "set_details",
  "set_language",
  "start_lesson",
  "load_skill",
] as const;

interface Part {
  content?: { $case: string; value: unknown };
}

interface AgentMessage {
  role?: number;
  parts?: Part[];
}

interface OpenTopicAction {
  type: "open_topic";
  subjectSlug: string;
  topicIndex: number;
  topic: string;
}

interface AddTopicAction {
  type: "add_topic";
  subjectSlug: string;
  subject: string;
  topic: string;
}

interface ChangeSubjectsAction {
  type: "change_subjects";
  add: string[];
  remove: string[];
}

interface RebuildPlanAction {
  type: "rebuild_plan";
}

interface SetDetailsAction {
  type: "set_details";
  /** What the learner said; empty when they did not say it. */
  className: string;
  country: string;
  course: string;
  /** The catalogue's code for the country, empty when the server could not place it: the app
   * saves by it, and by the name only without it. */
  countryCode?: string;
  /** The language the form confirmed for the course, by name and code; absent when the answer
   * names none. */
  language?: string;
  languageCode?: string;
  /** Whether the learner changed it from the language the form showed. */
  languageChanged?: boolean;
}

interface SetLanguageAction {
  type: "set_language";
  /** The English name lessons are made with, e.g. "Yoruba". */
  language: string;
  /** The code the apps keep, e.g. "yo". */
  languageCode: string;
}

interface OpenSubjectAction {
  type: "open_subject";
  subjectSlug: string;
  subject: string;
}

/** A topic the learner kept of a course, and the level it is taught at. */
export interface AddedStep {
  title: string;
  level: string;
}

/** A course the learner chose topics of on a path card, to join their plan as a subject of its
 * own. The slug is the subject's place in the plan, kept by the app when it is free. */
export interface AddedPath {
  subject: string;
  goal: string;
  slug: string;
  steps: AddedStep[];
}

interface AddPathsAction {
  type: "add_paths";
  paths: AddedPath[];
}

/** A tool result shown as an MCP Apps view; the app hosts it without reading it. */
export interface TutorCard {
  resourceUri: string;
  toolName: string;
  toolInput: Record<string, unknown>;
  toolResult: CallToolResult;
}

export type TutorAction =
  | OpenTopicAction
  | OpenSubjectAction
  | AddTopicAction
  | ChangeSubjectsAction
  | RebuildPlanAction
  | AddPathsAction
  | SetDetailsAction
  | SetLanguageAction;

export interface ReplyData {
  followUps: string[];
  actions: TutorAction[];
  cards: TutorCard[];
}

export const NO_DATA: ReplyData = { followUps: [], actions: [], cards: [] };

function isOpenTopic(value: unknown): value is OpenTopicAction {
  const action = value as Partial<OpenTopicAction> | null;
  return (
    action?.type === "open_topic" &&
    typeof action.subjectSlug === "string" &&
    Number.isInteger(action.topicIndex) &&
    typeof action.topic === "string"
  );
}

function isAddTopic(value: unknown): value is AddTopicAction {
  const action = value as Partial<AddTopicAction> | null;
  return (
    action?.type === "add_topic" &&
    typeof action.subjectSlug === "string" &&
    typeof action.subject === "string" &&
    typeof action.topic === "string" &&
    action.topic.trim().length > 0
  );
}

const isNames = (value: unknown): value is string[] =>
  Array.isArray(value) && value.every((item) => typeof item === "string");

function isChangeSubjects(value: unknown): value is ChangeSubjectsAction {
  const action = value as Partial<ChangeSubjectsAction> | null;
  return (
    action?.type === "change_subjects" &&
    isNames(action.add) &&
    isNames(action.remove) &&
    action.add.length + action.remove.length > 0
  );
}

const isRebuildPlan = (value: unknown): value is RebuildPlanAction =>
  (value as Partial<RebuildPlanAction> | null)?.type === "rebuild_plan";

function isOpenSubject(value: unknown): value is OpenSubjectAction {
  const action = value as Partial<OpenSubjectAction> | null;
  return (
    action?.type === "open_subject" &&
    typeof action.subjectSlug === "string" &&
    typeof action.subject === "string"
  );
}

function isAddedPath(value: unknown): value is AddedPath {
  const path = value as Partial<AddedPath> | null;
  return (
    typeof path?.subject === "string" &&
    path.subject.trim().length > 0 &&
    typeof path.goal === "string" &&
    typeof path.slug === "string" &&
    path.slug.length > 0 &&
    Array.isArray(path.steps) &&
    path.steps.length > 0 &&
    path.steps.every(
      (step) =>
        typeof step?.title === "string" &&
        step.title.trim().length > 0 &&
        typeof step.level === "string",
    )
  );
}

function isAddPaths(value: unknown): value is AddPathsAction {
  const action = value as Partial<AddPathsAction> | null;
  return (
    action?.type === "add_paths" &&
    Array.isArray(action.paths) &&
    action.paths.length > 0 &&
    action.paths.every(isAddedPath)
  );
}

function isSetDetails(value: unknown): value is SetDetailsAction {
  const action = value as Partial<SetDetailsAction> | null;
  return (
    action?.type === "set_details" &&
    typeof action.className === "string" &&
    typeof action.country === "string" &&
    typeof action.course === "string" &&
    (action.language === undefined || typeof action.language === "string") &&
    (action.languageCode === undefined ||
      typeof action.languageCode === "string") &&
    (action.languageChanged === undefined ||
      typeof action.languageChanged === "boolean") &&
    (action.className.trim() !== "" || action.country.trim() !== "")
  );
}

function isSetLanguage(value: unknown): value is SetLanguageAction {
  const action = value as Partial<SetLanguageAction> | null;
  return (
    action?.type === "set_language" &&
    typeof action.language === "string" &&
    action.language.trim() !== "" &&
    typeof action.languageCode === "string"
  );
}

type ActionOf<K extends TutorAction["type"]> = Extract<
  TutorAction,
  { type: K }
>;

const ACTION_CHECKS: {
  [K in TutorAction["type"]]: (value: unknown) => value is ActionOf<K>;
} = {
  open_topic: isOpenTopic,
  open_subject: isOpenSubject,
  add_topic: isAddTopic,
  change_subjects: isChangeSubjects,
  rebuild_plan: isRebuildPlan,
  add_paths: isAddPaths,
  set_details: isSetDetails,
  set_language: isSetLanguage,
};

function isTutorAction(value: unknown): value is TutorAction {
  const type = (value as { type?: unknown } | null)?.type;
  return (
    typeof type === "string" &&
    Object.hasOwn(ACTION_CHECKS, type) &&
    ACTION_CHECKS[type as TutorAction["type"]](value)
  );
}

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

export function isTutorCard(value: unknown): value is TutorCard {
  const card = value as Partial<TutorCard> | null;
  const result = card?.toolResult;
  return (
    typeof card?.resourceUri === "string" &&
    card.resourceUri.startsWith("ui://") &&
    typeof card.toolName === "string" &&
    isObject(card.toolInput) &&
    isObject(result) &&
    Array.isArray(result.content) &&
    (result.structuredContent === undefined ||
      isObject(result.structuredContent))
  );
}

const listOf = <T>(value: unknown, check: (item: unknown) => item is T) =>
  Array.isArray(value) ? value.filter(check) : [];

const isText = (value: unknown): value is string => typeof value === "string";

/** The actions of a list the server sent, each checked: what is not one is left out. */
export const actionsOf = (value: unknown): TutorAction[] =>
  listOf(value, isTutorAction);

/** Checked field by field: a malformed part must cost the extras, not the answer. */
export function replyDataOf(value: unknown): ReplyData {
  if (!isObject(value)) return NO_DATA;
  return {
    followUps: listOf(value.followUps, isText),
    actions: actionsOf(value.actions),
    cards: listOf(value.cards, isTutorCard),
  };
}

export function agentData(message: AgentMessage | undefined): ReplyData {
  if (!message || message.role !== ROLE_AGENT) return NO_DATA;
  const part = (message.parts ?? []).find((p) => p.content?.$case === "data");
  return replyDataOf(part?.content?.value);
}

/** The plan changes sent ahead of the reply, in their own data part: never the reply's `actions`. */
export function earlyActionsOf(
  message: AgentMessage | undefined,
): TutorAction[] {
  if (!message || message.role !== ROLE_AGENT) return [];
  for (const part of message.parts ?? []) {
    const value = part.content?.value as { earlyActions?: unknown } | undefined;
    if (part.content?.$case === "data" && value?.earlyActions !== undefined) {
      return actionsOf(value.earlyActions);
    }
  }
  return [];
}

export function agentText(message: AgentMessage | undefined): string {
  if (!message || message.role !== ROLE_AGENT) return "";
  return (message.parts ?? [])
    .filter((p) => p.content?.$case === "text")
    .map((p) => String(p.content?.value ?? ""))
    .join("");
}

export function activityOf(message: AgentMessage | undefined): string | null {
  if (!message || message.role !== ROLE_AGENT) return null;
  for (const part of message.parts ?? []) {
    const value = part.content?.value as { activity?: unknown } | undefined;
    if (part.content?.$case === "data" && typeof value?.activity === "string") {
      return value.activity;
    }
  }
  return null;
}
