// @vitest-environment jsdom
import { render } from "@testing-library/react";
import { gsap } from "gsap";
import { useRef } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useRevealBlocks } from "./use-reveal-blocks";

function Reply({ active, blocks }: { active: boolean; blocks: string[] }) {
  const root = useRef<HTMLDivElement>(null);
  useRevealBlocks(root, active, blocks.length);
  return (
    <div ref={root}>
      <div data-reveal>
        {blocks.map((text) => (
          <p key={text}>{text}</p>
        ))}
      </div>
      <div data-reveal-item>card</div>
    </div>
  );
}

const reduced = (on: boolean) => {
  window.matchMedia = ((query: string) => ({
    matches: on && query.includes("reduce"),
    media: query,
    addEventListener: () => {},
    removeEventListener: () => {},
  })) as never;
};

let fromTo: ReturnType<typeof vi.spyOn>;
beforeEach(() => {
  reduced(false);
  fromTo = vi.spyOn(gsap, "fromTo").mockReturnValue({} as never);
});
afterEach(() => vi.restoreAllMocks());

const revealed = (call: number) =>
  (fromTo.mock.calls[call][0] as HTMLElement[]).map((el) => el.textContent);

describe("the reveal of a reply's blocks", () => {
  it("brings in every block of a reply that arrives whole, its card last", () => {
    render(<Reply active blocks={["one", "two"]} />);

    expect(fromTo).toHaveBeenCalledOnce();
    expect(revealed(0)).toEqual(["one", "two", "card"]);
  });

  it("brings in only the blocks a streaming reply has added", () => {
    const { rerender } = render(<Reply active blocks={["one"]} />);
    rerender(<Reply active blocks={["one", "two"]} />);

    expect(revealed(1)).toEqual(["two"]);
  });

  it("leaves a message the chat opened on as it is", () => {
    render(<Reply active={false} blocks={["one"]} />);

    expect(fromTo).not.toHaveBeenCalled();
  });

  it("does not animate for a learner who asks for less motion", () => {
    reduced(true);
    render(<Reply active blocks={["one"]} />);

    expect(fromTo).not.toHaveBeenCalled();
  });

  it("spreads a long reply over about as long as a short one", () => {
    render(
      <Reply active blocks={Array.from({ length: 40 }, (_, n) => `b${n}`)} />,
    );

    const { stagger } = fromTo.mock.calls[0][2] as { stagger: number };
    expect(stagger * 41).toBeLessThanOrEqual(1.7);
  });
});
