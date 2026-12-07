import { beforeEach, describe, expect, it, vi } from "vitest";
import type {
  CurriculumRequest,
  CurriculumStreamEvent,
} from "@/lib/curriculum-api";
import type { LearnerDetails } from "@/lib/user-storage";
import { generatePlan, keepVoiceOnlyPlan } from "./generate-plan";

const { streamCurriculum, saveCurriculum, deleteCurriculum, getCurriculum } =
  vi.hoisted(() => ({
    streamCurriculum: vi.fn(),
    saveCurriculum: vi.fn(),
    deleteCurriculum: vi.fn(),
    getCurriculum: vi.fn(),
  }));
vi.mock("@/lib/curriculum-api", () => ({ streamCurriculum }));
vi.mock("@/lib/curriculum-db", () => ({
  saveCurriculum,
  deleteCurriculum,
  getCurriculum,
}));

function streams(...events: CurriculumStreamEvent[]) {
  streamCurriculum.mockImplementation(async function* () {
    yield* events;
  });
}

const request: CurriculumRequest = {
  country: "NG",
  language: "en",
  gradeLevel: "JSS 1",
  subjects: ["Mathematics"],
};

const learner: LearnerDetails = {
  country: "NG",
  language: "en",
  system: "NG",
  level: "jss-1",
  levelNames: { en: "JSS 1" },
  course: "",
  gradeLevel: "JSS 1",
};

beforeEach(() => {
  vi.clearAllMocks();
  saveCurriculum.mockResolvedValue(undefined);
  deleteCurriculum.mockResolvedValue(undefined);
  getCurriculum.mockResolvedValue(null);
});

describe("generatePlan", () => {
  it("asks for the plan in English names and keeps what the stream made for the learner", async () => {
    streams(
      { type: "status", message: "Thinking" },
      { type: "result", subjects: ["Mathematics", "English Language"] },
      {
        type: "result",
        topics: {
          mathematics: ["Fractions", "Decimals"],
          "english-language": ["Nouns"],
        },
      },
    );

    await expect(generatePlan({ request, learner })).resolves.toEqual({
      subjectCount: 2,
      topicCount: 3,
    });
    expect(streamCurriculum).toHaveBeenCalledWith({
      ...request,
      country: "Nigeria",
      language: "English",
    });
    expect(deleteCurriculum).toHaveBeenCalled();
    expect(saveCurriculum).toHaveBeenCalledWith(
      expect.objectContaining({
        country: "Nigeria",
        countryCode: "NG",
        languageName: "English",
        languageCode: "en",
        gradeLevel: "JSS 1",
        system: "NG",
        level: "jss-1",
        levelNames: { en: "JSS 1" },
        course: "",
        assessment: { nextSubject: "mathematics" },
      }),
    );
  });

  it("asks for the plan in the language the learner asked the tutor for, and keeps it on the plan", async () => {
    getCurriculum.mockResolvedValue({ lessonLanguage: "Yorùbá" });
    streams(
      { type: "result", subjects: ["Mathematics"] },
      { type: "result", topics: { mathematics: ["Fractions"] } },
    );

    await generatePlan({ request, learner });

    expect(streamCurriculum).toHaveBeenCalledWith(
      expect.objectContaining({ language: "Yoruba" }),
    );
    expect(saveCurriculum).toHaveBeenCalledWith(
      expect.objectContaining({
        lessonLanguage: "Yoruba",
        languageName: "English",
      }),
    );
  });

  it("keeps no language on a plan the learner never asked one for", async () => {
    streams(
      { type: "result", subjects: ["Mathematics"] },
      { type: "result", topics: { mathematics: ["Fractions"] } },
    );

    await generatePlan({ request, learner });

    expect(saveCurriculum.mock.calls[0][0]).not.toHaveProperty(
      "lessonLanguage",
    );
  });

  it("fails with the stream's last error and keeps nothing", async () => {
    streams(
      { type: "error", message: "first" },
      { type: "error", message: "busy" },
    );

    await expect(generatePlan({ request, learner })).rejects.toThrow("busy");
    expect(saveCurriculum).not.toHaveBeenCalled();
  });
});

describe("keepVoiceOnlyPlan", () => {
  it("keeps who the plan is for, with no subjects, and never asks the model", async () => {
    await keepVoiceOnlyPlan({
      ...learner,
      level: "nursery-1",
      levelNames: { en: "Nursery 1" },
      gradeLevel: "Nursery 1 (Early childhood), Nigeria, age 3",
    });

    expect(streamCurriculum).not.toHaveBeenCalled();
    expect(saveCurriculum).toHaveBeenCalledWith({
      country: "Nigeria",
      countryName: "Nigeria",
      countryCode: "NG",
      language: "English",
      languageName: "English",
      languageCode: "en",
      gradeLevel: "Nursery 1 (Early childhood), Nigeria, age 3",
      system: "NG",
      level: "nursery-1",
      levelNames: { en: "Nursery 1" },
      course: "",
      subjects: [],
      topics: {},
      assessment: { nextSubject: null },
    });
  });

  it("keeps the language the learner asked the tutor for", async () => {
    getCurriculum.mockResolvedValue({ lessonLanguage: "Hausa" });

    await keepVoiceOnlyPlan(learner);

    expect(saveCurriculum).toHaveBeenCalledWith(
      expect.objectContaining({ lessonLanguage: "Hausa" }),
    );
  });
});
