import { useEffect, useRef, useState } from "react";

export type Screen = { id: string; label: string; title: string; points: string[]; note?: string };

/** Full-size, zoomable view of a screenshot. Esc or a click on the backdrop closes it; focus returns to the opener. */
export function Lightbox({ src, alt, onClose }: { src: string; alt: string; onClose: () => void }) {
  const [actual, setActual] = useState(false);
  const btn = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null; btn.current?.focus();
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); if (e.key === "Tab") { e.preventDefault(); btn.current?.focus(); } };
    document.addEventListener("keydown", k); const prev = document.body.style.overflow; document.body.style.overflow = "hidden";
    return () => { document.removeEventListener("keydown", k); document.body.style.overflow = prev; opener?.focus?.(); };
  }, [onClose]);
  return (<div className="lightbox" role="dialog" aria-modal="true" aria-label={alt} onClick={onClose}>
    <button ref={btn} type="button" className="lb-close" onClick={onClose} aria-label="Close enlarged screenshot">Close</button>
    <div className={`lb-stage ${actual ? "actual" : ""}`} onClick={(e) => e.stopPropagation()}>
      <img src={src} alt={alt} width={1800} height={1125} onClick={() => setActual(!actual)} />
    </div>
    <p className="lb-hint" onClick={(e) => e.stopPropagation()}>Click the image to switch between fit-to-screen and full size. Esc closes.</p>
  </div>);
}

/** Interactive product preview: real screenshots of this app (fictional demo data) in a laptop-style frame. Tabs follow the WAI-ARIA tabs pattern. */
export function ProductTabs({ screens }: { screens: Screen[] }) {
  const [i, setI] = useState(0);
  const [zoom, setZoom] = useState(false);
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const go = (n: number) => { const k = (n + screens.length) % screens.length; setI(k); refs.current[k]?.focus(); };
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowRight" || e.key === "ArrowDown") { e.preventDefault(); go(i + 1); }
    else if (e.key === "ArrowLeft" || e.key === "ArrowUp") { e.preventDefault(); go(i - 1); }
    else if (e.key === "Home") { e.preventDefault(); go(0); } else if (e.key === "End") { e.preventDefault(); go(screens.length - 1); }
  };
  const s = screens[i];
  const alt = `Screenshot of the Propvera ${s.label.toLowerCase()} screen, with fictional demo data`;
  return (<div className="ptabs">
    <div className="pt-list" role="tablist" aria-label="Product screens" onKeyDown={onKey}>
      {screens.map((x, k) => <button key={x.id} ref={(el) => { refs.current[k] = el; }} role="tab" id={`pt-tab-${x.id}`} aria-selected={k === i} aria-controls="pt-panel" tabIndex={k === i ? 0 : -1} className={k === i ? "on" : ""} onClick={() => setI(k)}>{x.label}</button>)}
    </div>
    <div className="pt-panel" role="tabpanel" id="pt-panel" aria-labelledby={`pt-tab-${s.id}`}>
      <div className="laptop"><figure className="lp-screen">
        <div className="shot-bar"><i /><i /><i /><span>Propvera · {s.label}</span>
          <button type="button" className="pt-zoom" onClick={() => setZoom(true)} aria-label={`Enlarge the ${s.label} screenshot`}>Enlarge</button></div>
        <div className="pt-shots">{screens.map((x, k) => <img key={x.id} className={k === i ? "on" : ""} src={`/images/app/ui-${x.id}.webp`} width={1800} height={1125}
          alt={k === i ? alt : ""} aria-hidden={k === i ? undefined : true} loading={k === 0 ? "eager" : "lazy"} decoding="async" onClick={k === i ? () => setZoom(true) : undefined} />)}</div>
      </figure><div className="laptop-base" aria-hidden="true" /></div>
      <div className="pt-copy" key={s.id}><h3>{s.title}</h3><ul>{s.points.map((p) => <li key={p}>{p}</li>)}</ul>{s.note && <p className="pt-note">{s.note}</p>}</div>
    </div>
    {zoom && <Lightbox src={`/images/app/ui-${s.id}.webp`} alt={alt} onClose={() => setZoom(false)} />}
  </div>);
}
