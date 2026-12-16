import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Dumbbell, Flame, MapPin, Trophy, Users, Swords } from "lucide-react";
import { api } from "../lib/api";
import { useProfile } from "../lib/ProfileContext";
import Avatar from "../components/Avatar";
import WorkoutCard from "../components/WorkoutCard";

function ago(iso) {
  const mins = Math.max(0, Math.round((Date.now() - new Date(iso + "Z").getTime()) / 60000));
  return mins < 1 ? "just now" : mins < 60 ? `${mins}m ago` : `${Math.floor(mins / 60)}h ago`;
}

export default function Feed() {
  const { profile } = useProfile();
  const location = useLocation();
  const [logged] = useState(() => location.state?.logged || null);

  const [feed, setFeed] = useState([]);
  const [stats, setStats] = useState(null);
  const [checkins, setCheckins] = useState([]);
  const [gym, setGym] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    // Don't re-show the "logged" banner after a refresh.
    if (location.state?.logged) window.history.replaceState({}, "");
  }, [location.state]);

  async function loadCheckins() {
    try { setCheckins(await api.getActiveCheckins()); } catch { /* non-critical */ }
  }

  useEffect(() => {
    (async () => {
      try {
        const [f, s, c] = await Promise.allSettled([api.getFeed(), api.getMyStats(), api.getActiveCheckins()]);
        if (f.status === "fulfilled") setFeed(f.value); else setError(f.reason.message);
        if (s.status === "fulfilled") setStats(s.value);
        if (c.status === "fulfilled") setCheckins(c.value);
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const mine = checkins.find((c) => c.username === profile?.username);
  const others = checkins.filter((c) => c.username !== profile?.username);

  async function toggleCheckIn() {
    setBusy(true);
    setError("");
    try {
      if (mine) await api.checkOut(); else await api.checkIn(gym.trim());
      setGym("");
      await loadCheckins();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      {logged && (
        <div className="log-success-banner">
          <strong>Logged &#10003;</strong>
          {logged.prs?.length > 0 && (
            <span><Trophy size={14} style={{ verticalAlign: -2 }} /> New PR: {logged.prs.join(", ")}</span>
          )}
        </div>
      )}

      {stats && (
        <Link to={`/u/${profile?.username}`} className="streak-strip">
          <Flame size={18} className={stats.day_streak > 0 ? "flame on" : "flame"} />
          <strong>{stats.day_streak}-day streak</strong>
          <span>{stats.workouts_this_week}/{stats.weekly_goal} this week</span>
        </Link>
      )}

      <Link to="/log" className="log-cta"><Dumbbell size={18} /> Log workout</Link>

      <div className="quick-links">
        <Link to="/challenges" className="quick-link"><Swords size={16} /> Challenges</Link>
        <Link to="/buddies" className="quick-link"><Users size={16} /> Gym buddies</Link>
      </div>

      <section className="panel checkin-panel">
        {mine ? (
          <div className="row-between">
            <span><MapPin size={14} style={{ verticalAlign: -2 }} /> You're working out now{mine.gym_name ? ` at ${mine.gym_name}` : ""}</span>
            <button className="btn-secondary" onClick={toggleCheckIn} disabled={busy}>End</button>
          </div>
        ) : (
          <div className="follow-inline" style={{ margin: 0 }}>
            <input placeholder="Gym (optional)" value={gym} onChange={(e) => setGym(e.target.value)} maxLength={80} />
            <button onClick={toggleCheckIn} disabled={busy}>I'm at the gym</button>
          </div>
        )}
        {others.length > 0 && (
          <ul className="now-list">
            {others.map((c) => (
              <li key={c.id}>
                <Link to={`/u/${c.username}`}><Avatar name={c.display_name} url={c.avatar_url} size={28} /></Link>
                <span><strong>{c.display_name}</strong> is working out{c.gym_name ? ` at ${c.gym_name}` : ""} &middot; {ago(c.started_at)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {error && <p className="error-text">{error}</p>}

      <h2 className="section-heading">What your friends hit</h2>

      {loading ? (
        <p className="empty-text">Loading...</p>
      ) : feed.length === 0 ? (
        <p className="empty-text">Nothing here yet - use Search to find and follow people.</p>
      ) : (
        <ul className="feed-list">
          {feed.map((entry) => (
            <WorkoutCard key={entry.workout.id} entry={entry} />
          ))}
        </ul>
      )}
    </div>
  );
}
