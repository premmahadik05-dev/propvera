import { useState } from "react";
import { ApiError, get, upload, type R } from "../api";
import { Alert, useLoad } from "./ui";

/** Start a request from a photo or a voice message. The result is a DRAFT: the form fields are filled for a person to check and edit, and nothing is created until they press Log request. */
export function IntakeAssist({ unitId, onDraft }: { unitId: string; onDraft: (d: R, file: File | null, kind: string) => void }) {
  const st = useLoad(() => get<R>("/api/intake/status"), []);
  const [busy, setBusy] = useState(false); const [err, setErr] = useState(""); const [res, setRes] = useState<R | null>(null);
  if (!st.data) return null;
  const run = async (kind: "photo" | "voice", file?: File) => {
    if (!file) return; if (!unitId) { setErr("Choose the property and unit first."); return; }
    setBusy(true); setErr(""); setRes(null);
    const form = new FormData(); form.append("file", file); form.append("unit_id", unitId);
    try { const r = await upload<R>(`/api/intake/${kind}`, form); setRes(r); onDraft(r.draft, kind === "photo" ? file : null, kind); }
    catch (e) { setErr(e instanceof ApiError ? e.message : "Could not read the file"); } finally { setBusy(false); }
  };
  return (<fieldset className="full stack tight" style={{ border: "1px solid var(--line, #ddd)", borderRadius: 8, padding: ".75rem" }}><legend className="small">Start from a photo or voice message (optional)</legend>
    <div className="row">
      <label className="small">Photo <input type="file" accept="image/jpeg,image/png,image/gif,image/webp" disabled={!st.data.photo.available || busy} onChange={(e) => run("photo", e.target.files?.[0])} aria-label="Photo of the problem" /></label>
      <label className="small">Voice message <input type="file" accept="audio/*" disabled={!st.data.voice.available || busy} onChange={(e) => run("voice", e.target.files?.[0])} aria-label="Voice message" /></label></div>
    {!st.data.photo.available && <p className="xs muted" style={{ margin: 0 }}>Photo understanding is off: {st.data.photo.message}</p>}
    {!st.data.voice.available && <p className="xs muted" style={{ margin: 0 }}>Voice intake is off: {st.data.voice.message}</p>}
    {busy && <p className="small" role="status">Reading the file...</p>}
    {err && <Alert kind="error">{err}</Alert>}
    {res && <div className="small stack tight"><Alert kind="info">{res.notice}</Alert>
      {res.transcript && <div><strong>Transcript:</strong> {res.transcript}</div>}
      <div><strong>Observed:</strong> {res.draft.observed.join("; ") || "nothing listed"}</div>
      <div><strong>Inferred (a guess, not a fact):</strong> {res.draft.inferred.join("; ") || "nothing listed"}</div>
      <div><strong>Suggested:</strong> category {res.draft.category}, priority {res.draft.suggested_priority}{res.draft.safety_concern ? ", possible safety concern" : ""}</div>
      {res.draft.uncertainties.length > 0 && <div><strong>Unsure about:</strong> {res.draft.uncertainties.join("; ")}</div>}
      <div className="muted">The title and details below were filled from this draft. Check and change them, then press Log request.</div></div>}
  </fieldset>);
}
