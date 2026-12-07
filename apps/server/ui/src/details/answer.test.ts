import { describe, expect, it } from "vitest";
import type { AboutYou } from "@/lib/content";
import fixture from "../../../../../tests/fixtures/details-answers.json";
import { ANSWER_DETAILS, answerArguments } from "./answer";

const LANGUAGES = [
  { code: "yo", name: "Yoruba" },
  { code: "ha", name: "Hausa" },
  { code: "es", name: "Spanish" },
];

const form = (startedOn?: string): AboutYou =>
  ({
    language: startedOn,
    languages: startedOn ? LANGUAGES : undefined,
  }) as unknown as AboutYou;

describe("the About you form's answer", () => {
  it("is sent to the tool the server answers it with", () => {
    expect(ANSWER_DETAILS).toBe(fixture.tool);
  });

  it.each(fixture.answers)(
    "is sent as the server reads it: $arguments",
    ({ arguments: args }) => {
      const sent = answerArguments(form(args.startedOn), {
        country: args.country,
        className: args.className,
        course: args.course,
        language: args.language?.code ?? "",
      });

      expect(sent).toEqual(args);
    },
  );

  it("sends no language from a form that offers none, whatever was kept", () => {
    expect(
      answerArguments(form(), {
        country: "NG",
        className: "SS 3",
        course: "",
        language: "yo",
      }),
    ).toEqual({ country: "NG", className: "SS 3", course: "" });
  });
});
