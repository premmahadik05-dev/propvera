import { useRef, useState } from "react";
import { del, fmtDate, get, upload, type R } from "../api";
import { useAuth } from "../auth";
import { Alert, Confirm, Empty, Icon, Skeleton, useLoad, useToast } from "./ui";

export default function Attachments({ entityType, entityId, kinds = ["photo", "document"] }: { entityType: string; entityId: number; kinds?: string[] }) {
  const { can } = useAuth();
  const toast = useToast();
  const input = useRef<HTMLInputElement>(null);
  const [kind, setKind] = useState(kinds[0]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [confirm, setConfirm] = useState<R | null>(null);
  const { data, loading, reload } = useLoad(() => get<R[]>(`/api/attachments?entity_type=${entityType}&entity_id=${entityId}`), [entityType, entityId]);

  async function onFile(file?: File) {
    if (!file) return;
    setBusy(true); setErr("");
    const form = new FormData();
    form.append("entity_type", entityType); form.append("entity_id", String(entityId)); form.append("kind", kind); form.append("file", file);
    try { await upload("/api/attachments", form); toast("ok", `Uploaded ${file.name}`); reload(true); }
    catch (e) { setErr((e as Error).message); }
    finally { setBusy(false); if (input.current) input.current.value = ""; }
  }
  return (<div className="stack tight">
    {can("attachment.write") && <div className="row">
      {kinds.length > 1 && <select aria-label="Attachment type" value={kind} onChange={(e) => setKind(e.target.value)} style={{ width: "auto" }}>{kinds.map((k) => <option key={k} value={k}>{k.replace("_", " ")}</option>)}</select>}
      <input ref={input} type="file" accept=".jpg,.jpeg,.png,.gif,.webp,.pdf" aria-label="Choose a file" onChange={(e) => onFile(e.target.files?.[0])} disabled={busy} style={{ maxWidth: 260 }} />
      {busy && <span className="small muted">Uploading...</span>}</div>}
    <div className="small muted">JPG, PNG, GIF, WebP or PDF, up to 10 MB.</div>
    {err && <Alert kind="error">{err}</Alert>}
    {loading ? <Skeleton rows={1} /> : !data?.length ? <Empty title="No files yet" /> : (<div className="attach-grid">{data.map((a) => (<div key={a.id} className="attach">
      <a href={`/api/attachments/${a.id}/download`} target="_blank" rel="noreferrer">{a.is_image ? <img src={`/api/attachments/${a.id}/download`} alt={a.filename} loading="lazy" /> : <div className="doc">PDF</div>}</a>
      <div className="cap"><div>{a.filename}</div><div className="faint">{fmtDate(a.created_at)} · {a.uploaded_by_name}</div>
        <div className="row" style={{ gap: ".3rem" }}><a href={`/api/attachments/${a.id}/download`} download={a.filename} aria-label={`Download ${a.filename}`}><Icon name="download" size={14} /></a>
          {can("attachment.delete") && <button className="btn sm ghost" onClick={() => setConfirm(a)}>Remove</button>}</div></div></div>))}</div>)}
    {confirm && <Confirm title="Remove this file?" danger confirmLabel="Remove" onClose={() => setConfirm(null)}
      onConfirm={async () => { try { await del(`/api/attachments/${confirm.id}`); toast("ok", "File removed"); reload(true); } catch (e) { toast("error", (e as Error).message); } setConfirm(null); }}>
      <p>{confirm.filename} will no longer be listed. The audit log keeps a record.</p></Confirm>}
  </div>);
}
