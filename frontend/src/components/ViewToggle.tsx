import { useState } from "react";
import { Icon } from "./ui";

export type View = "cards" | "table";
// Layout choice is kept in memory for this browser tab only. Nothing is written to browser storage.
const memory: Record<string, View> = {};
export function useView(key: string, fallback: View = "cards"): [View, (v: View) => void] {
  const [v, setV] = useState<View>(memory[key] ?? fallback);
  return [v, (n) => { memory[key] = n; setV(n); }];
}
export function ViewToggle({ view, setView }: { view: View; setView: (v: View) => void }) {
  return (<div className="segmented" role="group" aria-label="Layout">
    <button type="button" aria-pressed={view === "cards"} onClick={() => setView("cards")}><Icon name="grid" size={14} />Cards</button>
    <button type="button" aria-pressed={view === "table"} onClick={() => setView("table")}><Icon name="table" size={14} />Table</button></div>);
}
