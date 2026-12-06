import { describe, expect, it } from "vitest";
import type { ChatMessage } from "@/lib/chat-db";
import fixture from "../../../../../../tests/fixtures/subject-answers.json";
import { asksLearner, awaitsChoice } from "./choice-card";
import {
  SUBJECTS_UI,
  subjectAnswerMeta,
  subjectAnswerOf,
} from "./subject-answer";

const message = (sender: "ai" | "user", resourceUri?: string): ChatMessage => ({
  id: "m",
  threadId: "t",
  type: sender === "user" ? "user" : "system",
  content: "text",
  timestamp: 1,
  sender,
  ...(resourceUri
    ? {
        metadata: {
          card: {
            resourceUri,
            toolName: "offer_subjects",
            toolInput: {},
            toolResult: { content: [] },
          },
        },
      }
    : {}),
});

describe("the answer of the subjects card", () => {
  it("begins with the words the card sends", () => {
    expect(fixture.answers.every((a) => a.text.startsWith(fixture.head))).toBe(
      true,
    );
  });

  it.each(fixture.answers)("is read from $text", (answer) => {
    expect(subjectAnswerOf(answer.text)).toBe(answer.goal);
  });

  it.each(fixture.notAnswers)("is not read from %j", (text) => {
    expect(subjectAnswerOf(text)).toBeNull();
  });

  it("is told to the card as the goal", () => {
    expect(subjectAnswerMeta("Biology")).toEqual({ goal: "Biology" });
  });
});

describe("the subjects card as a question", () => {
  it("is one the conversation waits on while it is the last message", () => {
    expect(asksLearner(SUBJECTS_UI)).toBe(true);
    expect(awaitsChoice(message("ai", SUBJECTS_UI))).toBe(true);
    expect(awaitsChoice(message("user"))).toBe(false);
  });
});
