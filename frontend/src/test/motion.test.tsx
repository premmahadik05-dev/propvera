import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useRef } from "react";
import { Showcase } from "../components/Showcase";
import { useParallax, useReveal } from "../motion";

const STEPS = [1, 2, 3].map((n) => ({ title: `Stage ${n}`, body: `Body ${n}`, img: `img${n}`, screen: `Screen ${n}`, caption: `Caption ${n}` }));
const media = (reduce: boolean) => vi.stubGlobal("matchMedia", (q: string) => ({ matches: reduce && q.includes("reduce"), media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} }));
class IO { static all: IO[] = []; static get last() { return IO.all[IO.all.length - 1]; } cb: IntersectionObserverCallback; els: Element[] = []; constructor(cb: IntersectionObserverCallback) { this.cb = cb; IO.all.push(this); } observe(e: Element) { this.els.push(e); } unobserve() {} disconnect() {}
  fire(on = true) { this.cb(this.els.map((target) => ({ isIntersecting: on, target } as IntersectionObserverEntry)), this as unknown as IntersectionObserver); } }

function Probe() { const r = useRef<HTMLDivElement>(null); useReveal(r); useParallax(r);
  return <div ref={r} data-testid="root"><p data-reveal>hello</p><ul data-stagger><li>a</li><li>b</li></ul><div data-parallax="0.05"><span /></div></div>; }

beforeEach(() => { IO.all = []; vi.stubGlobal("IntersectionObserver", IO); }); afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers(); });

describe("Landing motion", () => {
  it("reveals content when it scrolls into view and indexes stagger children", () => {
    media(false); render(<Probe />);
    expect(screen.getByTestId("root")).toHaveClass("js-reveal");
    expect(screen.getByText("b")).toHaveStyle("--i: 1");
    act(() => IO.all.forEach((o) => o.fire()));
    expect(screen.getByText("hello")).toHaveClass("in");
  });
  it("adds no hidden states and no parallax when the visitor prefers reduced motion", () => {
    media(true); render(<Probe />);
    expect(screen.getByTestId("root")).not.toHaveClass("js-reveal");
    expect(screen.getByText("b").style.getPropertyValue("--i")).toBe("");
  });
  it("leaves content visible when IntersectionObserver is unavailable", () => {
    media(false); vi.stubGlobal("IntersectionObserver", undefined); render(<Probe />);
    expect(screen.getByTestId("root")).not.toHaveClass("js-reveal");
  });
});

describe("Product showcase", () => {
  it("lists every stage as a heading and shows that stage's caption", () => {
    media(true); render(<Showcase steps={STEPS} />);
    for (const s of STEPS) expect(screen.getByRole("heading", { name: s.title })).toBeInTheDocument();
    expect(screen.getByText("Caption 1")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Stage 3" }));
    expect(screen.getByText("Caption 3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Stage 3" })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("img", { name: "Caption 3" })).toHaveAttribute("src", "/images/app/img3.webp");
  });
  it("auto-advances only while on screen, and not at all under reduced motion", () => {
    vi.useFakeTimers(); media(false); render(<Showcase steps={STEPS} />);
    act(() => { vi.advanceTimersByTime(20000); }); expect(screen.getByText("Caption 1")).toBeInTheDocument(); // not on screen yet
    act(() => IO.last.fire(true)); act(() => { vi.advanceTimersByTime(7000); }); expect(screen.getByText("Caption 2")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Pause/ })); act(() => { vi.advanceTimersByTime(20000); }); expect(screen.getByText("Caption 2")).toBeInTheDocument();
  });
  it("does not auto-advance when reduced motion is requested", () => {
    vi.useFakeTimers(); media(true); render(<Showcase steps={STEPS} />);
    act(() => IO.last.fire(true)); act(() => { vi.advanceTimersByTime(30000); });
    expect(screen.getByText("Caption 1")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Play/ })).toBeDisabled();
  });
});
