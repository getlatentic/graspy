import { describe, expect, it } from "vitest";
import { appCall } from "@/lib/a2a/request-data";
import type { ChatMessage } from "@/lib/chat-db";
import fixture from "../../../../../../tests/fixtures/details-answers.json";
import { ANSWER_DETAILS } from "./answering-calls";
import { formAnswerOf } from "./form-answer";

const carrying = (...calls: [string, Record<string, unknown>][]) =>
  ({
    id: "m",
    threadId: "t",
    type: "user",
    content: "Continue",
    timestamp: 1,
    sender: "user",
    metadata: { appCalls: calls.map(([name, args]) => appCall(name, args)) },
  }) as ChatMessage;

describe("the answer of the About you form", () => {
  it("is called the tool the server answers it with", () => {
    expect(ANSWER_DETAILS).toBe(fixture.tool);
  });

  it.each(fixture.answers)(
    "shows what the server checked of $arguments",
    ({ arguments: args, answered }) => {
      expect(formAnswerOf(carrying([ANSWER_DETAILS, args]))).toEqual(answered);
    },
  );

  it("is the last answer the message carries", () => {
    const [first, second] = fixture.answers;

    expect(
      formAnswerOf(
        carrying(
          [ANSWER_DETAILS, first.arguments],
          ["answer_practice", { chosenIndex: 1 }],
          [ANSWER_DETAILS, second.arguments],
        ),
      ),
    ).toEqual(second.answered);
  });

  it.each([
    ["no call", []],
    ["another tool's call", [["answer_path", fixture.answers[0].arguments]]],
    [
      "a country by its name",
      [[ANSWER_DETAILS, { country: "Nigeria", className: "SS 3" }]],
    ],
    ["no class", [[ANSWER_DETAILS, { country: "NG", className: "" }]]],
  ] as [string, [string, Record<string, unknown>][]][])(
    "is not read from a message with %s",
    (_, calls) => {
      expect(formAnswerOf(carrying(...calls))).toBeNull();
    },
  );

  it("leaves out a language an older form sent", () => {
    const older = { country: "NG", className: "SS 3", language: { code: "yo" } };

    expect(formAnswerOf(carrying([ANSWER_DETAILS, older]))).toEqual({
      country: "NG",
      className: "SS 3",
      course: "",
    });
  });

  it("is not read from the words, whatever they say", () => {
    const typed = {
      ...carrying(),
      content: "Country: Nigeria (NG). Class: SS 3.",
    };

    expect(formAnswerOf(typed)).toBeNull();
  });
});
