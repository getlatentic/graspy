// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { LessonGrounding } from "@/lib/lesson";
import en from "@/words/en.json";
import { LessonSource } from "./lesson-source";

const grounding: LessonGrounding = {
  authority: "NERDC",
  edition: "September 2025",
  objectives: ["Explain the meaning of a fraction."],
  passages: [{ title: "Converting common fractions", chapter: "3" }],
  textbook: { title: "Siyavula Mathematics JSS 1", attribution: "CC BY" },
};
const SOURCE = "Written from the NERDC curriculum, September 2025";

afterEach(cleanup);

describe("what a lesson was written from", () => {
  it("is a small icon, with nothing of the curriculum on the screen until it is pressed", () => {
    render(<LessonSource grounding={grounding} words={en.lesson} />);

    expect(screen.getByRole("button", { name: SOURCE })).toBeTruthy();
    expect(screen.queryByText(en.lesson.objectives)).toBeNull();
  });

  it("opens its objectives and textbook on a press, and closes on Escape or a press elsewhere", () => {
    render(<LessonSource grounding={grounding} words={en.lesson} />);
    const icon = screen.getByRole("button", { name: SOURCE });

    fireEvent.click(icon);
    expect(screen.getByText("Explain the meaning of a fraction.")).toBeTruthy();
    expect(screen.getByText("Converting common fractions")).toBeTruthy();
    expect(icon.getAttribute("aria-expanded")).toBe("true");

    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByText("Explain the meaning of a fraction.")).toBeNull();

    fireEvent.click(icon);
    fireEvent.pointerDown(document.body);
    expect(screen.queryByText("Explain the meaning of a fraction.")).toBeNull();
  });
});
