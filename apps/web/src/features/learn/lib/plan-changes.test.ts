import { describe, expect, it } from "vitest";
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
    const changes = new PlanChanges(never, THREAD, 40);
    changes.hand([FIRST]);

    const started = Date.now();
    await changes.settled();
    await changes.settled();
    await changes.settled();

    expect(Date.now() - started).toBeLessThan(120);
  });
});
