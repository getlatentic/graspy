import { describe, expect, it } from "vitest";
import type { ChatMessage } from "@/lib/chat-db";
import { FORM_SHOWN } from "./form-shown.fixture";
import { legacyFormAnswerOf, legacyPathCoursesOf } from "./legacy-answers";

const kept = (content: string): ChatMessage => ({
  id: "m",
  threadId: "t",
  type: "user",
  sender: "user",
  content,
  timestamp: 1,
});

/** The About you card the kept answer follows. */
const FORM: ChatMessage = {
  id: "c",
  threadId: "t",
  type: "system",
  sender: "ai",
  content: "Tell me about you.",
  timestamp: 0,
  metadata: {
    card: {
      resourceUri: "ui://graspy/details",
      toolName: "ask_about_you",
      toolInput: {},
      toolResult: { content: [], structuredContent: FORM_SHOWN },
    },
  },
};

describe("a form's answer a conversation kept in words", () => {
  it.each([
    [
      "Country: Nigeria (NG). Class: SS 3.",
      { country: "NG", className: "SS 3", course: "" },
    ],
    [
      "Country: Nigeria (NG). Language: Yoruba (yo). Class: SS 3.",
      { country: "NG", className: "SS 3", course: "", language: "yo" },
    ],
    [
      "Country: Nigeria (NG). Language: Hausa (ha, was yo). Class: Undergraduate. Course: Law.",
      {
        country: "NG",
        className: "Undergraduate",
        course: "Law",
        language: "ha",
      },
    ],
  ])("reads %s", (content, answered) => {
    expect(legacyFormAnswerOf(kept(content), FORM)).toEqual(answered);
  });

  it.each([
    "Continue",
    "Country: Nigeria. Class: SS 3.",
    "I am in SS 3",
    // Look-alikes the card never offered stay the learner's words.
    "Country: Ghana (GH). Class: SS 3.",
    "Country: Nigeria (NG). Class: Year 12.",
    "Country: Nigeria (NG). Class: Undergraduate.",
    "Country: Nigeria (NG). Language: Spanish (es). Class: SS 3.",
  ])("is not %s", (content) => {
    expect(legacyFormAnswerOf(kept(content), FORM)).toBeNull();
  });

  it("is never read after a card that is not the form", () => {
    const other = {
      ...FORM,
      metadata: {
        card: { ...FORM.metadata!.card!, toolResult: { content: [] } },
      },
    };

    expect(
      legacyFormAnswerOf(kept("Country: Nigeria (NG). Class: SS 3."), other),
    ).toBeNull();
  });
});

describe("a path card's answer a conversation kept in words", () => {
  it("reads each course and its topics, a topic with no level ending in a bar", () => {
    const content = [
      "Add to my plan:",
      "Course: Chess",
      "- Openings | Beginner",
      "- Endgames |",
      "Course: Go",
      "- Life and death | Level 1 | hard",
    ].join("\n");

    expect(legacyPathCoursesOf(kept(content))).toEqual([
      {
        subject: "Chess",
        steps: [
          { title: "Openings", level: "Beginner" },
          { title: "Endgames", level: "" },
        ],
      },
      {
        subject: "Go",
        steps: [{ title: "Life and death | Level 1", level: "hard" }],
      },
    ]);
  });

  it.each([
    "Add to my plan (2)",
    "Add to my plan: chess",
    "Course: Chess\n- A | B",
  ])("is not %s", (content) => {
    expect(legacyPathCoursesOf(kept(content))).toBeNull();
  });
});
