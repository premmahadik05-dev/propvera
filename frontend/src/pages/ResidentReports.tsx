import { useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, fmtDateTime, get, post, type R } from "../api";
import { useAuth } from "../auth";
import { Alert, Empty, ErrorState, Field, PageHead, Skeleton, useLoad, useToast } from "../components/ui";

/** Staff inbox for resident reports. Accepting creates a normal request; nothing else happens automatically. */
export default function ResidentReports() {
  const { can } = useAuth(); const toast = useToast(); const [tab, setTab] = useState("submitted"); const [reply, setReply] = useState<Record<number, string>>({});
  const { data, error, loading, reload } = useLoad(() => get<R>(`/api/resident-reports?status_=${tab}`), [tab]);
  const act = async (id: number, kind: "accept" | "decline") => {
    try { await post(`/api/resident-reports/${id}/${kind}`, { reply: reply[id] || "" }); toast("ok", kind === "accept" ? "Request created" : "Report declined"); reload(true); }
    catch (e) { toast("error", e instanceof ApiError ? e.message : "Failed"); }
  };
  return (<>
    <PageHead title="Resident reports" sub="Problems residents reported in the portal. Nothing is scheduled or sent to a vendor until you accept a report and handle the request." />
    <div className="filters"><Field label="Show"><select value={tab} onChange={(e) => setTab(e.target.value)}><option value="submitted">Waiting for review</option><option value="accepted">Accepted</option><option value="declined">Declined</option></select></Field></div>
    {error ? <ErrorState error={error} retry={reload} /> : loading || !data ? <Skeleton /> : data.items.length === 0 ? <Empty title="No resident reports here" /> : (
      <div className="stack">{data.items.map((x: R) => (<div className="card" key={x.id}><div className="card-body stack tight">
        <div className="row between"><strong>{x.title}</strong><span className="small muted">{x.property}, unit {x.unit} · {x.tenant_name} · {fmtDateTime(x.submitted_at)}</span></div>
        {x.safety_wording.length > 0 && <Alert kind="error">Safety wording found by rules: {x.safety_wording.join(", ")}. Read this now.</Alert>}
        <div style={{ whiteSpace: "pre-wrap" }}>{x.description}</div>
        <div className="small muted">Entry permission: {x.entry_permission ? "yes" : "not given"}</div>
        {x.status === "submitted" && can("request.write") ? <div className="stack tight"><Field label="Message to the resident (shown to them)"><input value={reply[x.id] || ""} maxLength={1000} onChange={(e) => setReply({ ...reply, [x.id]: e.target.value })} /></Field>
          <div className="row"><button className="btn primary" onClick={() => act(x.id, "accept")}>Accept and create request</button><button className="btn" onClick={() => act(x.id, "decline")} disabled={!(reply[x.id] || "").trim()}>Decline (message required)</button></div></div>
          : <div className="small">{x.request_id ? <Link to={`/requests/${x.request_id}`}>Open request #{x.request_id}</Link> : null} {x.reply_to_resident && <>Message sent: {x.reply_to_resident}</>}</div>}</div></div>))}</div>)}
  </>);
}
