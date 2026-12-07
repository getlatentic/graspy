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
    expect(confirmedLanguage(said)).toBeNull();
    expect(
      confirmedLanguage({ ...said, language: "", languageCode: "" }),
    ).toBeNull();
  });

  it("is saved when the form says the learner changed it", () => {
    expect(
      confirmedLanguage({
        ...said,
        language: "Hausa",
        languageCode: "ha",
        languageChanged: true,
      }),
    ).toEqual({ name: "Hausa", saves: "ha" });
  });

  it("is the course's alone when the form says they left it", () => {
    expect(
      confirmedLanguage({
        ...said,
        language: "Yoruba",
        languageCode: "yo",
        languageChanged: false,
      }),
    ).toEqual({ name: "Yoruba", saves: null });
  });

  it("is the course's alone from a server that does not say", () => {
    expect(
      confirmedLanguage({ ...said, language: "Yoruba", languageCode: "yo" }),
    ).toEqual({ name: "Yoruba", saves: null });
  });

  it("is never a locale the app does not have, though the learner changed it", () => {
    expect(
      confirmedLanguage({
        ...said,
        language: "Polish",
        languageCode: "polish",
        languageChanged: true,
      }),
    ).toEqual({ name: "Polish", saves: null });
  });
});
