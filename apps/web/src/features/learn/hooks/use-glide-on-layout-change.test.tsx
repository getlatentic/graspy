// @vitest-environment jsdom
import { renderHook } from "@testing-library/react";
import { gsap } from "gsap";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useGlideOnLayoutChange } from "./use-glide-on-layout-change";

let top = 466;
const element = () => {
  const el = document.createElement("div");
  el.getBoundingClientRect = () => ({ top }) as DOMRect;
  return { current: el };
};

beforeEach(() => {
  top = 466;
  window.matchMedia = ((query: string) => ({
    matches: true,
    media: query,
    addEventListener: () => {},
    removeEventListener: () => {},
  })) as never;
});
afterEach(() => vi.restoreAllMocks());

describe("the glide of an element whose layout changed", () => {
  it("slides from where it was shown to where it now is", () => {
    const fromTo = vi.spyOn(gsap, "fromTo").mockReturnValue({} as never);
    const ref = element();
    const { rerender } = renderHook(
      ({ layout }) => useGlideOnLayoutChange(ref, layout),
      { initialProps: { layout: "welcome" } },
    );
    expect(fromTo).not.toHaveBeenCalled();

    top = 745;
    rerender({ layout: "talking" });

    expect(fromTo).toHaveBeenCalledWith(
      ref.current,
      { y: 466 - 745 },
      expect.objectContaining({ y: 0 }),
    );
  });

  it("stays where it is when the layout is the same", () => {
    const fromTo = vi.spyOn(gsap, "fromTo").mockReturnValue({} as never);
    const ref = element();
    const { rerender } = renderHook(
      ({ layout }) => useGlideOnLayoutChange(ref, layout),
      { initialProps: { layout: "welcome" } },
    );

    top = 500;
    rerender({ layout: "welcome" });

    expect(fromTo).not.toHaveBeenCalled();
  });

  it("does not move for a learner who asks for less motion", () => {
    window.matchMedia = ((query: string) => ({
      matches: false,
      media: query,
      addEventListener: () => {},
      removeEventListener: () => {},
    })) as never;
    const fromTo = vi.spyOn(gsap, "fromTo").mockReturnValue({} as never);
    const ref = element();
    const { rerender } = renderHook(
      ({ layout }) => useGlideOnLayoutChange(ref, layout),
      { initialProps: { layout: "welcome" } },
    );

    top = 745;
    rerender({ layout: "talking" });

    expect(fromTo).not.toHaveBeenCalled();
  });
});
