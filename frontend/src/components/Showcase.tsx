import { useEffect, useRef, useState } from "react";
import { reducedMotion } from "../motion";

export type ShowcaseStep = { title: string; body: string; img: string; screen: string; caption: string };
const AUTO_MS = 6500;

/** Product walkthrough: the five workflow stages beside real screenshots of this app (fictional demo data). Auto-advances while on screen
 *  (pausable, and off for reduced motion); every stage can also be selected directly. Nothing here is invented: each caption describes what the screenshot shows. */
export function Showcase({ steps }: { steps: ShowcaseStep[] }) {
  const [active, setActive] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [hover, setHover] = useState(false);
  const [onScreen, setOnScreen] = useState(false);
  const host = useRef<HTMLDivElement>(null);
  const calm = useRef(reducedMotion());
  useEffect(() => {
    const el = host.current; if (!el || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(([e]) => setOnScreen(e.isIntersecting), { threshold: .35 }); io.observe(el); return () => io.disconnect();
  }, []);
  const running = playing && onScreen && !hover && !calm.current;
  useEffect(() => {
    if (!running) return;
    const t = window.setTimeout(() => setActive((a) => (a + 1) % steps.length), AUTO_MS);
    return () => clearTimeout(t);
  }, [running, active, steps.length]);
  const pick = (i: number) => { setActive(i); setPlaying(false); };
  return (<div className="showcase" ref={host} onMouseEnter={() => setHover(true)} onMouseLeave={() => setHover(false)}>
    <div className="sc-stage">
      <div className="shot-frame sc-frame">
        <div className="shot-bar"><i /><i /><i /><span>Propvera · {steps[active].screen}</span>
          <button type="button" className="sc-play" onClick={() => setPlaying(!playing)} aria-label={playing && !calm.current ? "Pause the walkthrough" : "Play the walkthrough"} disabled={calm.current}>{playing && !calm.current ? "Pause" : "Play"}</button></div>
        <div className="sc-shots">{steps.map((s, i) => (
          <img key={s.img} id={`sc-panel-${i}`} className={i === active ? "on" : ""} src={`/images/app/${s.img}.webp`} width={1200} height={640}
            alt={i === active ? s.caption : ""} aria-hidden={i === active ? undefined : true} loading={i === 0 ? "eager" : "lazy"} decoding="async" />))}</div>
      </div>
      <p className="sc-caption" aria-live="polite">{steps[active].caption}</p>
    </div>
    <ol className="sc-steps" style={{ "--n": steps.length, "--a": active } as React.CSSProperties}>
      <span className="sc-rail" aria-hidden="true"><span className="sc-fill" /></span>
      {steps.map((s, i) => (<li key={s.title} className={i === active ? "on" : i < active ? "done" : ""}>
        <h3><button type="button" aria-expanded={i === active} aria-controls={`sc-panel-${i}`} onClick={() => pick(i)}>
          <span className="sc-num" aria-hidden="true">{String(i + 1).padStart(2, "0")}</span><span className="sc-title">{s.title}</span></button></h3>
        <div className="sc-body"><p>{s.body}</p>{i === active && running && <span className="sc-progress" key={active} style={{ animationDuration: `${AUTO_MS}ms` }} aria-hidden="true" />}</div>
      </li>))}
    </ol>
  </div>);
}
