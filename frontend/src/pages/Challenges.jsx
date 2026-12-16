import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronLeft } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { api, localDate } from "../lib/api";

export const METRIC_LABELS = {
  workouts: "Most workouts",
  volume: "Most volume (lb lifted)",
  minutes: "Most cardio minutes",
  calories: "Most calories burned",
};

export function formatValue(metric, v) {
  const n = Number(v).toLocaleString();
  return metric === "volume" ? `${n} lb` : metric === "minutes" ? `${n} min` : metric === "calories" ? `${n} cal` : n;
}

function thisWeek() {
  const d = new Date();
  const mon = new Date(d);
  mon.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  const sun = new Date(mon);
  sun.setDate(mon.getDate() + 6);
  return [localDate(mon), localDate(sun)];
}

function CreateChallenge({ onCreated }) {
  const [wkStart, wkEnd] = thisWeek();
  const [title, setTitle] = useState("Weekly challenge");
  const [metric, setMetric] = useState("workouts");
  const [start, setStart] = useState(wkStart);
  const [end, setEnd] = useState(wkEnd);
  const [invited, setInvited] = useState([]);
  const [q, setQ] = useState("");
  const [results, setResults] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (q.trim().length < 2) return setResults([]);
    const t = setTimeout(() => {
      api.searchProfiles(q.trim()).then(setResults).catch(() => setResults([]));
    }, 250);
    return () => clearTimeout(t);
  }, [q]);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const c = await api.createChallenge({
        title: title.trim(), metric, start_date: start, end_date: end, invite_usernames: invited,
      });
      onCreated(c);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="panel">
      <label>Name<input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={80} required /></label>
      <label>Winner is the person with
        <select value={metric} onChange={(e) => setMetric(e.target.value)}>
          {Object.entries(METRIC_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </label>
      <div className="two-col" style={{ marginTop: 0 }}>
        <label>Starts<input type="date" value={start} onChange={(e) => setStart(e.target.value)} required /></label>
        <label>Ends<input type="date" value={end} onChange={(e) => setEnd(e.target.value)} required /></label>
      </div>
      <button type="button" className="btn-secondary" onClick={() => { setStart(wkStart); setEnd(wkEnd); }}>Use this week (Mon-Sun)</button>

      <label>Invite friends
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name or username" />
      </label>
      {results.length > 0 && (
        <ul className="search-results" style={{ margin: 0 }}>
          {results.filter((r) => !invited.includes(r.username)).map((r) => (
            <li key={r.id}>
              <button type="button" className="search-result-row" onClick={() => { setInvited((i) => [...i, r.username]); setQ(""); }}>
                <span className="search-result-name">{r.display_name}</span>
                <span className="search-result-username">@{r.username}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {invited.length > 0 && (
        <div className="sel-chips">
          {invited.map((u) => (
            <span key={u} className="sel-chip">@{u}
              <button type="button" onClick={() => setInvited((i) => i.filter((x) => x !== u))} aria-label={`Remove ${u}`}>&times;</button>
            </span>
          ))}
        </div>
      )}
      {error && <p className="error-text">{error}</p>}
      <button disabled={busy}>{busy ? "Creating..." : "Create challenge"}</button>
    </form>
  );
}

export default function Challenges() {
  const navigate = useNavigate();
  const [list, setList] = useState(null);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api.getChallenges().then(setList).catch((e) => setError(e.message));
  }, []);

  const invites = (list || []).filter((c) => c.my_status === "invited");
  const rest = (list || []).filter((c) => c.my_status !== "invited");

  const row = (c) => (
    <li key={c.id}>
      <Link to={`/challenges/${c.id}`} className="feed-card challenge-row">
        <div className="feed-card-body">
          <span className="feed-name">{c.title}</span>
          <span className="feed-detail">{METRIC_LABELS[c.metric]} &middot; {c.start_date} to {c.end_date}</span>
          {c.leader && (
            <span className="feed-detail">
              {c.state === "ended" ? "Winner" : "Leading"}: <strong>{c.leader.display_name}</strong> ({formatValue(c.metric, c.leader.value)})
            </span>
          )}
        </div>
        <span className={`state-pill ${c.state}`}>{c.my_status === "invited" ? "invited" : c.state}</span>
      </Link>
    </li>
  );

  return (
    <div>
      <button className="back-button" onClick={() => navigate(-1)}><ChevronLeft size={18} /> Back</button>
      <div className="row-between">
        <h1>Challenges</h1>
        {!creating && <button onClick={() => setCreating(true)}>New</button>}
      </div>
      <p className="subtitle">Compete with friends over a week or more.</p>

      {creating && <CreateChallenge onCreated={(c) => navigate(`/challenges/${c.id}`)} />}
      {error && <p className="error-text">{error}</p>}
      {list === null ? <p className="empty-text">Loading...</p> : (
        <>
          {invites.length > 0 && (<><h2 className="section-heading">Invites</h2><ul className="feed-list">{invites.map(row)}</ul></>)}
          <h2 className="section-heading">Yours</h2>
          {rest.length === 0 ? <p className="empty-text">No challenges yet. Start one with your friends.</p> : <ul className="feed-list">{rest.map(row)}</ul>}
        </>
      )}
    </div>
  );
}
