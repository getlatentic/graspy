import { afterEach, describe, expect, it, vi } from "vitest";
import type { TutorAction } from "@/lib/a2a/reply-data";
import type { ChatThread } from "@/lib/chat-db";
import { PlanChanges, PlanChangeUnconfirmed } from "./plan-changes";

const THREAD = { id: "t" } as ChatThread;
const FIRST: TutorAction = { type: "rebuild_plan" };
const SECOND: TutorAction = {
  type: "open_subject",
  subjectSlug: "maths",
  subject: "Maths",
};
const never = () => new Promise<void>(() => {});

afterEach(() => {
  vi.useRealTimers();
});

describe("the plan changes of a turn", () => {
  it("still carries out the actions after one that failed, and reports the failure", async () => {
    const ran: string[] = [];
    const changes = new PlanChanges(async (actions) => {
      ran.push(actions[0].type);
      if (actions[0].type === "rebuild_plan") throw new Error("not kept");
    }, THREAD);

    changes.hand([FIRST]);
    const finished = changes.carryOut([SECOND]);

    await expect(finished).rejects.toThrow("not kept");
    expect(ran).toEqual(["rebuild_plan", "open_subject"]);
  });

  it("carries out an action once however often it is handed over", async () => {
    const ran: string[] = [];
    const changes = new PlanChanges(async (actions) => {
      ran.push(...actions.map((a) => a.type));
    }, THREAD);

    changes.hand([FIRST]);
    await changes.carryOut([FIRST, SECOND]);
    await changes.carryOut([FIRST, SECOND]);

    expect(ran).toEqual(["rebuild_plan", "open_subject"]);
  });

  it("stops waiting for a change that does not finish, and says it is unconfirmed", async () => {
    const changes = new PlanChanges(never, THREAD, 5);

    await expect(changes.carryOut([FIRST])).rejects.toBeInstanceOf(
      PlanChangeUnconfirmed,
    );
  });

  it("waits for a change once, not once for each thing that waits", async () => {
    vi.useFakeTimers();
    const changes = new PlanChanges(never, THREAD, 40);
    changes.hand([FIRST]);

    const first = changes.settled();
    await vi.advanceTimersByTimeAsync(40);
    await first;

    // No timer is advanced from here: a second wait on the same change would never end.
    await changes.settled();
    await changes.settled();
    expect(vi.getTimerCount()).toBe(0);
  });

  it("does not call a change unconfirmed that finished after the wait ran out", async () => {
    vi.useFakeTimers();
    let finish = () => {};
    const changes = new PlanChanges(
      () => new Promise<void>((resolve) => (finish = resolve)),
      THREAD,
      40,
    );
    const held = changes.carryOut([FIRST]);
    const unconfirmed = expect(held).rejects.toBeInstanceOf(
      PlanChangeUnconfirmed,
    );
    await vi.advanceTimersByTimeAsync(40);
    await unconfirmed;

    finish();
    await vi.advanceTimersByTimeAsync(0);

    await expect(changes.carryOut([])).resolves.toBeUndefined();
  });
});
