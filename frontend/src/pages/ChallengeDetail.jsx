import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ChevronLeft, Crown } from "lucide-react";
import { api } from "../lib/api";
import { useProfile } from "../lib/ProfileContext";
import Avatar from "../components/Avatar";
import { METRIC_LABELS, formatValue } from "./Challenges";

export default function ChallengeDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { profile } = useProfile();
  const [c, setC] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = () => api.getChallenge(id).then(setC).catch((e) => setError(e.message));
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [id]);

  async function act(fn, after) {
    setBusy(true);
    setError("");
    try { await fn(); after ? after() : await load(); } catch (e) { setError(e.message); } finally { setBusy(false); }
  }

  if (error && !c) return <p className="error-text">{error}</p>;
  if (!c) return <p className="empty-text">Loading...</p>;

  const isCreator = c.creator_username === profile?.username;

  return (
    <div>
      <button className="back-button" onClick={() => navigate("/challenges")}><ChevronLeft size={18} /> Challenges</button>
      <h1>{c.title}</h1>
      <p className="subtitle">{METRIC_LABELS[c.metric]} &middot; {c.start_date} to {c.end_date} &middot; <span className={`state-pill ${c.state}`}>{c.state}</span></p>

      {c.my_status === "invited" && (
        <div className="panel row-between" style={{ marginBottom: "1rem" }}>
          <span>@{c.creator_username} invited you.</span>
          <button onClick={() => act(() => api.joinChallenge(id))} disabled={busy}>Join</button>
        </div>
      )}

      {c.state === "ended" && c.winners.length > 0 && (
        <div className="winner-banner">
          <Crown size={18} />
          <span><strong>{c.winners.map((w) => w.display_name).join(" & ")}</strong> won with {formatValue(c.metric, c.winners[0].value)}</span>
        </div>
      )}

      <h2 className="section-heading">Standings</h2>
      <ul className="feed-list">
        {c.standings.map((s) => (
          <li key={s.user_id} className={`feed-card${s.username === profile?.username ? " me" : ""}`}>
            <span className="rank">{s.rank}</span>
            <Link to={`/u/${s.username}`}><Avatar name={s.display_name} url={s.avatar_url} size={34} /></Link>
            <div className="feed-card-body"><Link to={`/u/${s.username}`} className="feed-name">{s.display_name}</Link></div>
            <strong>{formatValue(c.metric, s.value)}</strong>
          </li>
        ))}
      </ul>
      {c.invited.length > 0 && <p className="notice-text" style={{ marginTop: "0.75rem" }}>Waiting on: {c.invited.map((u) => `@${u}`).join(", ")}</p>}
      {error && <p className="error-text">{error}</p>}

      <div style={{ marginTop: "1.25rem" }}>
        {isCreator ? (
          <button className="btn-secondary" disabled={busy} onClick={() => window.confirm("Delete this challenge for everyone?") && act(() => api.deleteChallenge(id), () => navigate("/challenges"))}>Delete challenge</button>
        ) : c.my_status === "joined" && (
          <button className="btn-secondary" disabled={busy} onClick={() => act(() => api.leaveChallenge(id), () => navigate("/challenges"))}>Leave challenge</button>
        )}
      </div>
    </div>
  );
}
