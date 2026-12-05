// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import type { App } from "@modelcontextprotocol/ext-apps";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { LessonTarget } from "@/lib/lesson";
import { SubjectEyebrow } from "./subject-eyebrow";

const target = {
  subjectSlug: "real analysis",
  subject: "Real analysis",
} as LessonTarget;

function appOf(host: string | undefined) {
  const openLink = vi.fn().mockResolvedValue({});
  const app = {
    getHostVersion: () => (host ? { name: host, version: "1" } : undefined),
    openLink,
  } as unknown as App;
  return { app, openLink };
}

afterEach(cleanup);

describe("the subject above a lesson's title", () => {
  it("is a link to the subject's page in graspy's own host, and asks the host to open it", () => {
    const { app, openLink } = appOf("graspy");
    render(<SubjectEyebrow app={app} target={target} />);

    const link = screen.getByRole("link", { name: "Real analysis" });
    expect(fireEvent.click(link)).toBe(false);
    expect(openLink).toHaveBeenCalledWith({
      url: "/app/learn/real%20analysis",
    });
  });

  it.each([
    ["another host", "claude"],
    ["a host that has not said", undefined],
  ])("is only the name in %s, which has no such page", (_label, host) => {
    const { app } = appOf(host);
    render(<SubjectEyebrow app={app} target={target} />);

    expect(screen.getByText("Real analysis")).toBeTruthy();
    expect(screen.queryByRole("link")).toBeNull();
  });
});
