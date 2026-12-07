import {
  IDBFactory,
  IDBIndex,
  IDBKeyRange,
  IDBObjectStore,
} from "fake-indexeddb";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const FRACTIONS = {
  planId: "plan-1",
  subjectSlug: "mathematics",
  topicIndex: 1,
  topic: "Fractions",
};
const DECIMALS = { ...FRACTIONS, topicIndex: 2, topic: "Decimals" };
const CARD = {
  resourceUri: "ui://graspy/lesson",
  toolName: "give_lesson",
  toolInput: {},
  toolResult: { content: [] },
};

// A fresh module per test: the app keeps one connection for the tab's lifetime.
async function fresh() {
  vi.resetModules();
  return import("@/lib/lesson-copies");
}

beforeEach(() => {
  vi.stubGlobal("indexedDB", new IDBFactory());
  vi.stubGlobal("IDBKeyRange", IDBKeyRange);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("the lesson copies", () => {
  it("are listed with the lesson each holds, without reading a card", async () => {
    const { copiedLessons, keepLessonCopy } = await fresh();
    await keepLessonCopy(FRACTIONS, CARD, "lesson-1", "English");
    await keepLessonCopy(DECIMALS, CARD, null, "English");
    const reads = [
      vi.spyOn(IDBObjectStore.prototype, "get"),
      vi.spyOn(IDBObjectStore.prototype, "getAll"),
      vi.spyOn(IDBObjectStore.prototype, "openCursor"),
      vi.spyOn(IDBIndex.prototype, "get"),
      vi.spyOn(IDBIndex.prototype, "getAll"),
      vi.spyOn(IDBIndex.prototype, "openCursor"),
    ];

    const copied = await copiedLessons();

    expect(copied).toHaveLength(2);
    expect(copied).toEqual(
      expect.arrayContaining([
        { ...FRACTIONS, lessonId: "lesson-1", languageKey: "en" },
        { ...DECIMALS, lessonId: null, languageKey: "en" },
      ]),
    );
    for (const read of reads) expect(read).not.toHaveBeenCalled();
  });

  it("serve a lesson only in the language it is written in", async () => {
    const { keepLessonCopy, lessonCopy } = await fresh();
    await keepLessonCopy(FRACTIONS, CARD, "lesson-1", "English");

    expect(await lessonCopy(FRACTIONS, "English", "English")).toEqual(CARD);
    expect(await lessonCopy(FRACTIONS, "en", "English")).toEqual(CARD);
    expect(await lessonCopy(FRACTIONS, "English (Nigeria)", "English")).toEqual(
      CARD,
    );
    expect(await lessonCopy(FRACTIONS, "Yoruba", "English")).toBeNull();
  });

  it("keep a copy for each language, and one never replaces another", async () => {
    const { keepLessonCopy, lessonCopy } = await fresh();
    const english = { ...CARD, toolInput: { in: "English" } };
    const yoruba = { ...CARD, toolInput: { in: "Yoruba" } };
    await keepLessonCopy(FRACTIONS, english, "en-1", "English");
    await keepLessonCopy(FRACTIONS, yoruba, "yo-1", "Yoruba");

    expect(await lessonCopy(FRACTIONS, "English", "English")).toEqual(english);
    expect(await lessonCopy(FRACTIONS, "Yoruba", "English")).toEqual(yoruba);
  });

  it("keep a copy in a language lessons cannot be asked in under its own name", async () => {
    const { keepLessonCopy, lessonCopy } = await fresh();
    await keepLessonCopy(FRACTIONS, CARD, "es-1", "Spanish");

    expect(await lessonCopy(FRACTIONS, "spanish", "English")).toEqual(CARD);
    expect(await lessonCopy(FRACTIONS, "English", "English")).toBeNull();
    expect(await lessonCopy(FRACTIONS, "Arabic", "English")).toBeNull();
  });

  it("list each language's copy, and drop all of a topic's together", async () => {
    const { copiedLessons, dropLessonCopies, keepLessonCopy } = await fresh();
    await keepLessonCopy(FRACTIONS, CARD, "en-1", "English");
    await keepLessonCopy(FRACTIONS, CARD, "yo-1", "Yoruba");
    await keepLessonCopy(DECIMALS, CARD, "en-2", "English");

    expect(await copiedLessons()).toHaveLength(3);
    await dropLessonCopies([FRACTIONS]);

    expect(await copiedLessons()).toEqual([
      { ...DECIMALS, lessonId: "en-2", languageKey: "en" },
    ]);
  });

  it("keep a bounded number of languages for a topic", async () => {
    const { copiedLessons, keepLessonCopy } = await fresh();
    for (let n = 0; n < 10; n++)
      await keepLessonCopy(FRACTIONS, CARD, `l-${n}`, `Language ${n}`);

    const kept = await copiedLessons();

    expect(kept).toHaveLength(6);
    expect(kept.map((copy) => copy.lessonId)).toContain("l-9");
  });

  it("made before copies named a language are served for the plan's own language only", async () => {
    const earlier = new IDBFactory();
    await new Promise<void>((resolve, reject) => {
      const open = earlier.open("graspy-db", 11);
      open.onupgradeneeded = () => {
        const db = open.result;
        const copies = db.createObjectStore("lesson-copies", {
          keyPath: ["planId", "subjectSlug", "topicIndex", "topic"],
        });
        copies.createIndex("lessonId", "lessonId");
        db.createObjectStore("pending", { keyPath: "id" });
        copies.put({ ...FRACTIONS, card: CARD, savedAt: 1, lessonId: "old-1" });
      };
      open.onsuccess = () => {
        open.result.close();
        resolve();
      };
      open.onerror = () => reject(open.error);
    });
    vi.stubGlobal("indexedDB", earlier);
    const { copiedLessons, lessonCopy } = await fresh();

    expect(await lessonCopy(FRACTIONS, "Yoruba", "English")).toBeNull();
    expect(await lessonCopy(FRACTIONS, "English", "English")).toEqual(CARD);
    expect(await lessonCopy(FRACTIONS, "Yoruba", "Yoruba")).toEqual(CARD);
    expect(await lessonCopy(FRACTIONS, "English", "Yoruba")).toBeNull();
    expect(await copiedLessons()).toEqual([
      { ...FRACTIONS, lessonId: "old-1", languageKey: "" },
    ]);
  });

  it("serve a copy in the language it was kept for in place of one made before copies named a language", async () => {
    const { keepLessonCopy, lessonCopy } = await fresh();
    await keepLessonCopy(FRACTIONS, CARD, "lesson-1", "Yoruba");

    expect(await lessonCopy(FRACTIONS, "Yoruba", "English")).toEqual(CARD);
    expect(await lessonCopy(FRACTIONS, "English", "English")).toBeNull();
  });

  it("serve the copy of a language lessons cannot be written in as English", async () => {
    const { keepLessonCopy, lessonCopy } = await fresh();
    await keepLessonCopy(FRACTIONS, CARD, "lesson-1", "English");

    expect(await lessonCopy(FRACTIONS, "en", "English")).toEqual(CARD);
  });
});
