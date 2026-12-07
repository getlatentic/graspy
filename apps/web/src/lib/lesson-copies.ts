import type { TutorCard } from "@/lib/a2a/reply-data";
import {
  BY_LESSON,
  committed,
  LESSON_COPY_STORE,
  openDB,
  promisify,
} from "@/lib/idb";
import type { TopicRef } from "@/lib/learner-record";
import { lessonLanguageKey } from "@/lib/lesson-language";

// The lesson view's card as the server last gave it, to open offline: one copy for each language
// a topic's lesson has been opened in, so a lesson in one language never replaces another's.

/** A copy and the record's id for the lesson it holds; null when not known. */
export interface CopiedLesson extends TopicRef {
  lessonId: string | null;
  languageKey: string;
}

interface LessonCopy extends TopicRef {
  card: TutorCard;
  savedAt: number;
  lessonId: string | null;
  // What the language is filed under (lessonLanguageKey). A copy kept before copies named their
  // language is filed under none and is served for any.
  languageKey: string;
}

export const ANY_LANGUAGE = "";
// A topic keeps the copies of this many languages; past it the first by key are let go.
const MAX_COPIES_PER_TOPIC = 6;

const topicKey = (ref: TopicRef): IDBValidKey[] => [
  ref.planId,
  ref.subjectSlug,
  ref.topicIndex,
  ref.topic,
];

const keyOf = (ref: TopicRef, languageKey: string): IDBValidKey => [
  ...topicKey(ref),
  languageKey,
];

/** Every copy of the topic, in any language: an array key sorts after any string. */
const topicRange = (ref: TopicRef): IDBKeyRange =>
  IDBKeyRange.bound(topicKey(ref), [...topicKey(ref), []]);

async function trim(store: IDBObjectStore, ref: TopicRef, keep: IDBValidKey) {
  const keys = await promisify(store.getAllKeys(topicRange(ref)));
  const surplus = keys
    .filter((key) => JSON.stringify(key) !== JSON.stringify(keep))
    .slice(0, Math.max(0, keys.length - MAX_COPIES_PER_TOPIC));
  for (const key of surplus) store.delete(key);
}

export async function keepLessonCopy(
  ref: TopicRef,
  card: TutorCard,
  lessonId: string | null,
  language: string,
): Promise<void> {
  const db = await openDB();
  const tx = db.transaction(LESSON_COPY_STORE, "readwrite");
  const store = tx.objectStore(LESSON_COPY_STORE);
  const languageKey = lessonLanguageKey(language);
  const copy: LessonCopy = {
    planId: ref.planId,
    subjectSlug: ref.subjectSlug,
    topicIndex: ref.topicIndex,
    topic: ref.topic,
    card,
    savedAt: Date.now(),
    lessonId,
    languageKey,
  };
  await promisify(store.put(copy));
  await trim(store, ref, keyOf(ref, languageKey));
}

/** Whether a copy is of the lesson in this language: one kept before copies named their language
 * is in the plan's own, as lessons were written in it alone. */
export const isCopyIn = (
  copy: Pick<CopiedLesson, "languageKey">,
  language: string,
  planLanguage: string,
): boolean =>
  copy.languageKey === lessonLanguageKey(language) ||
  (copy.languageKey === ANY_LANGUAGE &&
    lessonLanguageKey(language) === lessonLanguageKey(planLanguage));

/** The copy of the topic's lesson in the language asked for. A copy in another language is not
 * served in its place: the learner would be shown a lesson they did not ask for. */
export async function lessonCopy(
  ref: TopicRef,
  language: string,
  planLanguage: string,
): Promise<TutorCard | null> {
  const db = await openDB();
  const store = db
    .transaction(LESSON_COPY_STORE, "readonly")
    .objectStore(LESSON_COPY_STORE);
  const get = (languageKey: string) =>
    promisify<LessonCopy | undefined>(store.get(keyOf(ref, languageKey)));
  const copy =
    (await get(lessonLanguageKey(language))) ??
    (isCopyIn({ languageKey: ANY_LANGUAGE }, language, planLanguage)
      ? await get(ANY_LANGUAGE)
      : undefined);
  return copy?.card ?? null;
}

/** Each copy's lessonId by its key, read from the index: the cards stay unread. */
function lessonIds(index: IDBIndex): Promise<Map<string, string>> {
  return new Promise((resolve, reject) => {
    const ids = new Map<string, string>();
    const request = index.openKeyCursor();
    request.onerror = () => reject(request.error);
    request.onsuccess = () => {
      const cursor = request.result;
      if (!cursor) return resolve(ids);
      ids.set(JSON.stringify(cursor.primaryKey), cursor.key as string);
      cursor.continue();
    };
  });
}

export async function copiedLessons(): Promise<CopiedLesson[]> {
  const db = await openDB();
  const store = db
    .transaction(LESSON_COPY_STORE, "readonly")
    .objectStore(LESSON_COPY_STORE);
  const [keys, ids] = await Promise.all([
    promisify(store.getAllKeys()),
    lessonIds(store.index(BY_LESSON)),
  ]);
  return keys.map((key) => {
    const [planId, subjectSlug, topicIndex, topic, languageKey] = key as [
      string,
      string,
      number,
      string,
      string,
    ];
    const lessonId = ids.get(JSON.stringify(key)) ?? null;
    return { planId, subjectSlug, topicIndex, topic, lessonId, languageKey };
  });
}

/** Every copy of each topic, in any language. */
export async function dropLessonCopies(refs: TopicRef[]): Promise<void> {
  if (refs.length === 0) return;
  const db = await openDB();
  const tx = db.transaction(LESSON_COPY_STORE, "readwrite");
  const done = committed(tx);
  for (const ref of refs)
    tx.objectStore(LESSON_COPY_STORE).delete(topicRange(ref));
  await done;
}
