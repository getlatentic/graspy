import { describe, expect, it } from "vitest";
import { ModelContexts } from "./model-contexts";
import { MAX_CONTEXT } from "./view-requests";

const T = "thread-1";

describe("what the cards keep in the tutor's context", () => {
  it("is each card's last update, the latest card last", () => {
    const contexts = new ModelContexts();
    contexts.keep(T, "a", "A first.");
    contexts.keep(T, "b", "B.");
    contexts.keep(T, "a", "A again.");

    expect(contexts.pending(T).text).toBe("B.\n\nA again.");
  });

  it("is forgotten once a send took it, but an update made since stays", () => {
    const contexts = new ModelContexts();
    contexts.keep(T, "a", "A.");
    const taken = contexts.pending(T);
    contexts.keep(T, "b", "B, while the turn ran.");

    contexts.sent(taken);

    expect(contexts.pending(T).text).toBe("B, while the turn ran.");
  });

  it("stays when the send was not read, for the next message", () => {
    const contexts = new ModelContexts();
    contexts.keep(T, "a", "A.");

    contexts.pending(T);

    expect(contexts.pending(T).text).toBe("A.");
  });

  it("is the thread's own: another conversation's cards are never sent with it", () => {
    const contexts = new ModelContexts();
    contexts.keep(T, "a", "A.");
    contexts.keep("thread-2", "b", "B.");

    expect(contexts.pending(T).text).toBe("A.");
    contexts.sent(contexts.pending(T));
    expect(contexts.pending("thread-2").text).toBe("B.");
  });

  it("keeps and takes when handed on as plain functions", () => {
    const { keep, pending } = new ModelContexts();
    keep(T, "a", "A.");

    expect(pending(T).text).toBe("A.");
  });

  it("forgets a card that clears it", () => {
    const contexts = new ModelContexts();
    contexts.keep(T, "a", "A.");
    contexts.keep(T, "a", "");

    expect(contexts.pending(T).text).toBe("");
  });

  it("keeps only as many of the latest cards as fit what the tutor reads", () => {
    const contexts = new ModelContexts();
    const half = "x".repeat(MAX_CONTEXT / 2);
    contexts.keep(T, "a", `a${half}`);
    contexts.keep(T, "b", half);

    expect(contexts.pending(T).text).toBe(half);
  });

  it("keeps what did not fit until a later send takes it", () => {
    const contexts = new ModelContexts();
    const half = "x".repeat(MAX_CONTEXT / 2);
    contexts.keep(T, "a", `a${half}`);
    contexts.keep(T, "b", half);

    contexts.sent(contexts.pending(T));

    expect(contexts.pending(T).text).toBe(`a${half}`);
  });

  it("keeps a card updated again while the send ran", () => {
    const contexts = new ModelContexts();
    contexts.keep(T, "a", "A.");
    const taken = contexts.pending(T);
    contexts.keep(T, "a", "A, later.");

    contexts.sent(taken);

    expect(contexts.pending(T).text).toBe("A, later.");
  });

  it("keeps the eight latest cards", () => {
    const contexts = new ModelContexts();
    for (let n = 0; n < 10; n++) contexts.keep(T, `c${n}`, `${n}`);

    expect(contexts.pending(T).text.split("\n\n")).toEqual([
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
