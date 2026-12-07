import { describe, expect, it } from "vitest";
import { ModelContexts } from "./model-contexts";
import { MAX_CONTEXT } from "./view-requests";

describe("what the cards keep in the tutor's context", () => {
  it("is each card's last update, the latest card last, taken once", () => {
    const contexts = new ModelContexts();
    contexts.keep("a", "A first.");
    contexts.keep("b", "B.");
    contexts.keep("a", "A again.");

    expect(contexts.take()).toBe("B.\n\nA again.");
    expect(contexts.take()).toBe("");
  });

  it("keeps and takes when handed on as plain functions", () => {
    const { keep, take } = new ModelContexts();
    keep("a", "A.");

    expect(take()).toBe("A.");
  });

  it("forgets a card that clears it", () => {
    const contexts = new ModelContexts();
    contexts.keep("a", "A.");
    contexts.keep("a", "");

    expect(contexts.take()).toBe("");
  });

  it("keeps only as many of the latest cards as fit what the tutor reads", () => {
    const contexts = new ModelContexts();
    const half = "x".repeat(MAX_CONTEXT / 2);
    contexts.keep("a", `a${half}`);
    contexts.keep("b", half);

    expect(contexts.take()).toBe(half);
  });

  it("keeps the eight latest cards", () => {
    const contexts = new ModelContexts();
    for (let n = 0; n < 10; n++) contexts.keep(`c${n}`, `${n}`);

    expect(contexts.take().split("\n\n")).toEqual([
      "2",
      "3",
      "4",
      "5",
      "6",
      "7",
      "8",
      "9",
    ]);
  });
});
