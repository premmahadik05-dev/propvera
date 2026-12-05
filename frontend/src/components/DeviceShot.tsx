import { useState } from "react";
import { Lightbox } from "./ProductTabs";

/** One real screenshot of the running app (fictional demo data) in a laptop-style frame, with subtle perspective and an enlarge control. */
export function DeviceShot({ name, label, alt, eager, className = "" }: { name: string; label: string; alt: string; eager?: boolean; className?: string }) {
  const [zoom, setZoom] = useState(false);
  const src = `/images/app/ui-${name}.webp`;
  return (<div className={`laptop device ${className}`}>
    <figure className="lp-screen">
      <div className="shot-bar"><i /><i /><i /><span>Propvera · {label}</span>
        <button type="button" className="pt-zoom" onClick={() => setZoom(true)} aria-label={`Enlarge the ${label} screenshot`}>Enlarge</button></div>
      <div className="pt-shots"><img className="on" src={src} width={1800} height={1125} alt={alt} loading={eager ? "eager" : "lazy"} decoding="async" onClick={() => setZoom(true)} /></div>
    </figure><div className="laptop-base" aria-hidden="true" />
    {zoom && <Lightbox src={src} alt={alt} onClose={() => setZoom(false)} />}
  </div>);
}
