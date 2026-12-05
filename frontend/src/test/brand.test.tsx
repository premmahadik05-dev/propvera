import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { BrandLoader, BrandMark, Logo } from "../components/brand";
import { EMBLEM } from "../brandPaths";

const SVGS = import.meta.glob<string>("/public/brand/*.svg", { query: "?raw", import: "default", eager: true });
const PUBLIC_FILES = Object.keys(import.meta.glob("/public/**/*.{png,ico,webmanifest,svg}"));
const name = (p: string) => p.split("/").pop()!;

describe("Brand identity", () => {
  it("BrandMark draws the Tower Portal emblem (outer silhouette plus stepped opening)", () => {
    const { container } = render(<BrandMark size={64} tone="navy" />);
    const d = container.querySelector("path")!.getAttribute("d")!;
    expect(d).toContain(EMBLEM.outer); expect(d).toContain(EMBLEM.opening);
    expect(container.querySelector("path")).toHaveAttribute("fill-rule", "evenodd");
    expect(container.querySelector("svg")).toHaveClass("t-navy"); expect(container.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
  });
  it("Logo is a labelled link with the wordmark; BrandLoader is an accessible status", () => {
    render(<MemoryRouter><Logo to="/welcome" /><BrandLoader /></MemoryRouter>);
    expect(screen.getByRole("link", { name: "Propvera home" })).toHaveAttribute("href", "/welcome");
    expect(screen.getByText("Propvera")).toHaveClass("brand-word");
    expect(screen.getByRole("status", { name: "Loading" })).toBeInTheDocument();
  });
  it("brand SVG assets exist, are self-contained, and the transparent ones have no background", () => {
    const svgs = Object.fromEntries(Object.entries(SVGS).map(([p, t]) => [name(p), t]));
    for (const f of ["emblem-gold.svg", "emblem-white.svg", "emblem-navy.svg", "logo-gold-on-navy.svg", "logo-white-on-navy.svg", "logo-white-transparent.svg", "logo-navy-on-ivory.svg",
      "logo-transparent-light.svg", "logo-transparent-dark.svg", "logo-tagline-gold-on-navy.svg", "logo-compact.svg", "app-icon.svg", "sidebar-icon.svg",
      "logo-stacked-gold-on-navy.svg", "logo-stacked-navy-on-ivory.svg", "logo-stacked-transparent-light.svg", "logo-stacked-transparent-dark.svg", "logo-stacked-white-on-navy.svg"]) expect(Object.keys(svgs)).toContain(f);
    for (const [f, t] of Object.entries(svgs)) expect(t, f).not.toMatch(/<text|font-family|href=|<image|url\(/); // wordmark is outlined; nothing external
    for (const f of ["emblem-gold.svg", "emblem-white.svg", "emblem-navy.svg", "logo-transparent-light.svg", "logo-transparent-dark.svg", "logo-compact.svg", "logo-white-transparent.svg", "logo-stacked-transparent-light.svg", "logo-stacked-transparent-dark.svg"]) expect(svgs[f], f).not.toContain("<rect");
    for (const gone of ["mobile-nav.svg", "emblem-simple-gold.svg"]) expect(Object.keys(svgs)).not.toContain(gone); // superseded P-logo files
    const have = PUBLIC_FILES.map(name);
    for (const f of ["favicon.svg", "favicon.ico", "apple-touch-icon.png", "site.webmanifest", "icon-192.png", "icon-512.png", "favicon-16.png", "favicon-32.png", "favicon-48.png", "favicon-64.png", "logo-gold-on-navy.png", "logo-stacked-gold-on-navy.png", "emblem-gold.png"]) expect(have, f).toContain(f);
  });
});
