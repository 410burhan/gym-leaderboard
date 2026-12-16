import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ChevronLeft, Clock, MapPin, Trash2 } from "lucide-react";
import { api } from "../lib/api";
import Avatar from "../components/Avatar";

function defaultTime() {
  const d = new Date(Date.now() + 60 * 60 * 1000);
  d.setMinutes(0, 0, 0);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

const fmt = (iso) =>
  new Date(iso + "Z").toLocaleString(undefined, { weekday: "short", hour: "numeric", minute: "2-digit" });

export default function Buddies() {
  const navigate = useNavigate();
  const [list, setList] = useState(null);
  const [message, setMessage] = useState("");
  const [gym, setGym] = useState("");
  const [when, setWhen] = useState(defaultTime);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = () => api.getBuddies().then(setList).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  async function post(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.createBuddy({
        message: message.trim(), gym_name: gym.trim() || null,
        starts_at: new Date(when).toISOString(),
      });
      setMessage("");
      setGym("");
      setWhen(defaultTime());
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function act(fn) {
    try { await fn(); await load(); } catch (err) { setError(err.message); }
  }

  return (
    <div>
      <button className="back-button" onClick={() => navigate(-1)}><ChevronLeft size={18} /> Back</button>
      <h1>Gym buddies</h1>
      <p className="subtitle">"Hitting legs at 6, who's in?" Friends you follow see it and can say they're in.</p>

      <form onSubmit={post} className="panel">
        <label>What's the plan?
          <input value={message} onChange={(e) => setMessage(e.target.value)} maxLength={140} placeholder="Hitting legs, who's in?" required />
        </label>
        <div className="two-col" style={{ marginTop: 0 }}>
          <label>When<input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} required /></label>
          <label>Gym (optional)<input value={gym} onChange={(e) => setGym(e.target.value)} maxLength={80} /></label>
        </div>
        <button disabled={busy || !message.trim()}>{busy ? "Posting..." : "Post invite"}</button>
      </form>

      {error && <p className="error-text">{error}</p>}
      <h2 className="section-heading">Upcoming</h2>
      {list === null ? <p className="empty-text">Loading...</p> : list.length === 0 ? (
        <p className="empty-text">No invites right now.</p>
      ) : (
        <ul className="feed-list">
          {list.map((b) => (
            <li key={b.id} className="wcard">
              <div className="wcard-head">
                <Link to={`/u/${b.user.username}`}><Avatar name={b.user.display_name} url={b.user.avatar_url} size={38} /></Link>
                <div className="feed-card-body">
                  <Link to={`/u/${b.user.username}`} className="feed-name">{b.is_mine ? "You" : b.user.display_name}</Link>
                  <span className="feed-detail">{b.message}</span>
                </div>
                {b.is_mine && <button className="icon-button" onClick={() => window.confirm("Delete this invite?") && act(() => api.deleteBuddy(b.id))} aria-label="Delete invite"><Trash2 size={16} /></button>}
              </div>
              <div className="buddy-meta">
                <span><Clock size={13} style={{ verticalAlign: -2 }} /> {fmt(b.starts_at)}</span>
                {b.gym_name && <span><MapPin size={13} style={{ verticalAlign: -2 }} /> {b.gym_name}</span>}
              </div>
              <div className="row-between">
                <span className="feed-detail">
                  {b.going.length === 0 ? "Nobody yet" : `In: ${b.going.map((p) => p.display_name).join(", ")}`}
                </span>
                {!b.is_mine && (
                  b.going_by_me
                    ? <button className="btn-secondary" onClick={() => act(() => api.cancelRsvp(b.id))}>I'm in &#10003;</button>
                    : <button onClick={() => act(() => api.rsvpBuddy(b.id))}>I'm in</button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
