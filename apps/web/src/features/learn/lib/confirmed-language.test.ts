import { describe, expect, it } from "vitest";
import { confirmedLanguage } from "./confirmed-language";

const said = {
  type: "set_details" as const,
  className: "SS 3",
  country: "Nigeria",
  course: "",
};

describe("the language an answer of the form confirms", () => {
  it("is none from an answer that names none", () => {
    expect(confirmedLanguage(said, "English")).toBeNull();
    expect(
      confirmedLanguage({ ...said, language: "", languageCode: "" }, "English"),
    ).toBeNull();
  });

  it("is saved when the learner changed it from the one the form started on", () => {
    expect(
      confirmedLanguage(
        { ...said, language: "Hausa", languageCode: "ha" },
        "English",
      ),
    ).toEqual({ name: "Hausa", code: "ha", replaces: true });
  });

  it("is the course's alone when the learner left it as it started", () => {
    expect(
      confirmedLanguage(
        { ...said, language: "Yoruba", languageCode: "yo" },
        "Yoruba",
      ),
    ).toEqual({ name: "Yoruba", code: "yo", replaces: false });
  });
});
