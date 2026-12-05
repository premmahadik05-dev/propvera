import { useNavigate } from "react-router-dom";
import { fmtDate, label, type R } from "../api";
import { Empty, Icon, PriorityBadge, StatusBadge } from "./ui";

export default function RequestTable({ rows, hideLocation }: { rows: R[]; hideLocation?: boolean }) {
  const nav = useNavigate();
  if (!rows.length) return <Empty title="No requests found" icon="inbox" />;
  return (<div className="table-wrap"><table className="stack-table"><thead><tr><th>Request</th>{!hideLocation && <th>Location</th>}<th>Status</th><th>Priority</th><th>Category</th><th>Due</th></tr></thead>
    <tbody>{rows.map((r) => (<tr key={r.id} className={`clickable prio-${r.priority || "none"}`} onClick={() => nav(`/requests/${r.id}`)}>
      <td data-label="Request"><a className="title" href={`/requests/${r.id}`} onClick={(e) => e.preventDefault()}>{r.title}</a>
        <div className="row" style={{ gap: ".4rem", marginTop: ".15rem" }}><span className="xs muted mono">#{r.id}</span>{r.ai_flagged && ["new", "under_review"].includes(r.status) && <span className="ai-label" title="AI suggestion. A person must review it."><Icon name="sparkle" size={11} />AI flagged</span>}</div></td>
      {!hideLocation && <td data-label="Location">{r.property_name}<div className="small muted">Unit {r.unit_number}</div></td>}
      <td data-label="Status"><StatusBadge status={r.status} />{r.is_overdue && <> <span className="badge red">Overdue</span></>}</td>
      <td data-label="Priority"><PriorityBadge priority={r.priority} /></td>
      <td data-label="Category">{label(r.category)}</td>
      <td data-label="Due" className="nowrap">{fmtDate(r.due_date)}</td></tr>))}</tbody></table></div>);
}
