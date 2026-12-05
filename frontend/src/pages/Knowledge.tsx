import { useState } from "react";
import { ApiError, del, fmtDate, get, post, upload, type R } from "../api";
import { useAuth } from "../auth";
import { Alert, Empty, ErrorState, Field, PageHead, Skeleton, useLoad, useToast } from "../components/ui";

export default function Knowledge() {
  const { can } = useAuth(); const toast = useToast();
  const docs = useLoad(() => get<R>("/api/knowledge/documents"), []);
  const props = useLoad(() => get<R>("/api/properties?page_size=100"), []);
  const [q, setQ] = useState(""); const [res, setRes] = useState<R | null>(null); const [busy, setBusy] = useState(false); const [err, setErr] = useState("");
  const [resident, setResident] = useState(false); const [file, setFile] = useState<File | null>(null); const [title, setTitle] = useState(""); const [propertyId, setPropertyId] = useState("");
  const manage = can("knowledge.manage");

  async function ask(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setErr("");
    try { setRes(await post<R>("/api/knowledge/search", { question: q })); } catch (x) { setErr(x instanceof ApiError ? x.message : "Search failed"); } finally { setBusy(false); }
  }
  async function add(e: React.FormEvent) {
    e.preventDefault(); if (!file) return; setBusy(true); setErr("");
    const f = new FormData(); f.append("file", file); if (title) f.append("title", title); if (propertyId) f.append("property_id", propertyId); if (resident) f.append("resident_visible", "true");
    try { await upload("/api/knowledge/documents", f); toast("ok", "Document added"); setFile(null); setTitle(""); docs.reload(); } catch (x) { setErr(x instanceof ApiError ? x.message : "Upload failed"); } finally { setBusy(false); }
  }
  async function reindex() {
    setBusy(true); setErr("");
    try { const r = await post<R>("/api/knowledge/reindex", {}); toast("ok", `Indexed ${r.embedded} passage(s)`); } catch (x) { setErr(x instanceof ApiError ? x.message : "Re-index failed"); } finally { setBusy(false); }
  }
  async function remove(d: R) {
    if (!window.confirm(`Remove "${d.title}" from the knowledge base?`)) return;
    try { await del(`/api/knowledge/documents/${d.id}`); toast("ok", "Document removed"); docs.reload(); } catch (x) { toast("error", x instanceof ApiError ? x.message : "Could not remove"); }
  }
  return (<>
    <PageHead title="Knowledge" sub="Search your own documents, such as building rules, procedures and vendor terms. Results are exact quotes with the document they came from." />
    <Alert kind="info">Keyword search always runs. Meaning-based search runs only when an embedding provider is configured, and is labelled when it is. Nothing is generated or summarized. Passages are shown exactly as written in your documents.</Alert>
    <div className="card"><div className="card-body"><form className="row" onSubmit={ask}>
      <Field label="Ask your documents"><input value={q} onChange={(e) => setQ(e.target.value)} minLength={3} maxLength={300} placeholder="for example: water shut-off valve" required /></Field>
      <button className="btn primary" disabled={busy}>Search</button></form></div></div>
    {err && <Alert kind="error">{err}</Alert>}
    {res && <p className="xs muted">Search mode: {res.mode}. Meaning-based search: {res.embedding_label}.{res.note && res.results.length > 0 ? ` ${res.note}` : ""}</p>}
    {res && (res.results.length === 0 ? <Empty title="No matching passage">{res.note}</Empty> : <div className="stack">{res.results.map((r: R, i: number) => (
      <div className="card" key={i}><div className="card-body stack tight"><blockquote style={{ margin: 0, whiteSpace: "pre-wrap" }}>{r.text}</blockquote>
        <div className="small muted">Source: <strong>{r.document}</strong> ({r.filename}){r.page ? `, page ${r.page}` : ""}, passage {r.passage_number} of {r.of}. Found by {r.found_by}{r.matched_words.length ? `. Matched words: ${r.matched_words.join(", ")}` : ""}</div></div></div>))}</div>)}
    <div className="card"><div className="card-head"><h2>Documents</h2></div><div className="card-body stack">
      {manage && <div className="row"><button type="button" className="btn sm ghost" onClick={reindex} disabled={busy}>Re-index for meaning-based search</button></div>}
      {manage && <form className="stack tight" onSubmit={add}>
        <Field label="File (.pdf, .docx, .txt, .md, .csv, up to 5 MB)"><input type="file" accept=".pdf,.txt,.md,.csv,.docx" onChange={(e) => setFile(e.target.files?.[0] || null)} required /></Field>
        <div className="row"><Field label="Title (optional)"><input value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} /></Field>
          <Field label="Applies to"><select value={propertyId} onChange={(e) => setPropertyId(e.target.value)}><option value="">Whole organization</option>{props.data?.items?.map((p: R) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
          <label className="check"><input type="checkbox" checked={resident} onChange={(e) => setResident(e.target.checked)} /> Residents may see answers from this document</label>
          <button className="btn" disabled={busy || !file}>Add document</button></div>
        <p className="xs muted" style={{ margin: 0 }}>Only the extracted text is kept, not the original file. Text-based PDFs keep their page numbers; scanned PDFs cannot be read (no OCR) and are refused with a reason. Do not upload documents containing passwords or personal data you would not show every member who can see them.</p></form>}
      {docs.error ? <ErrorState error={docs.error} retry={docs.reload} /> : docs.loading || !docs.data ? <Skeleton rows={2} /> : docs.data.items.length === 0 ? <Empty title="No documents yet">{manage ? "Add a document above to search it." : "Ask a property manager to add documents."}</Empty> : (
        <div className="table-wrap"><table className="stack-table"><thead><tr><th>Title</th><th>Applies to</th><th>Passages</th><th>Added</th>{manage && <th></th>}</tr></thead><tbody>{docs.data.items.map((d: R) => (
          <tr key={d.id}><td data-label="Title">{d.title}<div className="xs muted">{d.filename}</div></td><td data-label="Applies to">{d.property_id ? props.data?.items?.find((p: R) => p.id === d.property_id)?.name || "A property" : "Whole organization"}</td><td data-label="Passages">{d.chunk_count}{d.page_count ? ` (${d.page_count} pages)` : ""}{d.resident_visible && <div className="xs muted">Visible to residents</div>}{d.extraction_note && <div className="xs" style={{ color: "var(--amber-700, #8a5a00)" }}>{d.extraction_note}</div>}</td><td data-label="Added">{fmtDate(d.created_at)} by {d.uploaded_by}</td>{manage && <td><button className="btn sm ghost" onClick={() => remove(d)}>Remove</button></td>}</tr>))}</tbody></table></div>)}
    </div></div></>);
}
