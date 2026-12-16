import { useState } from "react";
import { Link } from "react-router-dom";
import { MessageCircle, Trophy } from "lucide-react";
import { api } from "../lib/api";
import Avatar from "./Avatar";

export const REACTIONS = [
  { kind: "fire", emoji: "\u{1F525}" },
  { kind: "strong", emoji: "\u{1F4AA}" },
  { kind: "clap", emoji: "\u{1F44F}" },
];

// Groups a flat set list into [{name, sets, top}] for a compact summary line.
function summarize(sets) {
  const map = new Map();
  for (const s of sets) {
    const key = s.exercise.toLowerCase();
    if (!map.has(key)) map.set(key, { name: s.exercise, sets: [], pr: false });
    const g = map.get(key);
    g.sets.push(s);
    g.pr = g.pr || s.is_pr;
  }
  return [...map.values()].map((g) => {
    const top = g.sets.reduce((best, s) => (s.weight * (1 + s.reps / 30) > best.weight * (1 + best.reps / 30) || (s.weight === 0 && s.reps > best.reps) ? s : best), g.sets[0]);
    return { ...g, top };
  });
}

export function workoutLine(w) {
  const parts = [];
  if (w.is_cardio) {
    const c = [w.duration_minutes ? `${w.duration_minutes} min` : null, w.calories ? `${w.calories} cal` : null].filter(Boolean);
    if (c.length) parts.push(`cardio \u00b7 ${c.join(" \u00b7 ")}`);
  } else if (w.duration_minutes) {
    parts.push(`${w.duration_minutes} min`);
  }
  return parts.join(" \u00b7 ");
}

/*
  One logged workout: label, muscles, lifts (with PR badges), media, and the
  reaction bar. `entry` is {workout, username, display_name, avatar_url};
  for profile lists pass showAuthor={false} and a bare workout via `workout`.
*/
export default function WorkoutCard({ entry, workout: bare, showAuthor = true, detail = false }) {
  const [w, setW] = useState(entry ? entry.workout : bare);
  const [err, setErr] = useState("");

  async function toggle(kind) {
    const had = w.my_reactions.includes(kind);
    // optimistic update, rolled back if the request fails
    const prev = w;
    setW({
      ...w,
      my_reactions: had ? w.my_reactions.filter((k) => k !== kind) : [...w.my_reactions, kind],
      reaction_counts: { ...w.reaction_counts, [kind]: Math.max(0, (w.reaction_counts[kind] || 0) + (had ? -1 : 1)) },
    });
    try {
      await (had ? api.removeReaction(w.id, kind) : api.addReaction(w.id, kind));
    } catch (e) {
      setW(prev);
      setErr(e.message);
    }
  }

  const lifts = summarize(w.sets || []);
  const extra = workoutLine(w);

  return (
    <li className="wcard">
      <div className="wcard-head">
        {showAuthor && entry && (
          <Link to={`/u/${entry.username}`}>
            <Avatar name={entry.display_name} url={entry.avatar_url} size={38} />
          </Link>
        )}
        <div className="feed-card-body">
          {showAuthor && entry && <Link to={`/u/${entry.username}`} className="feed-name">{entry.display_name}</Link>}
          <span className="feed-detail">
            hit <strong>{w.body_part}</strong>{extra && ` \u00b7 ${extra}`}
          </span>
        </div>
        <span className="feed-date">{w.logged_on}</span>
      </div>

      {lifts.length > 0 && (
        <ul className="lift-list">
          {lifts.map((l) => (
            <li key={l.name}>
              <span>{l.name}</span>
              <span className="lift-detail">
                {l.sets.length} {l.sets.length === 1 ? "set" : "sets"} &middot; top {l.top.weight ? `${l.top.weight} lb x ${l.top.reps}` : `${l.top.reps} reps`}
                {l.pr && <span className="pr-badge"><Trophy size={11} /> PR</span>}
              </span>
            </li>
          ))}
        </ul>
      )}

      {w.notes && <p className="wcard-notes">{w.notes}</p>}

      {w.media?.length > 0 && (
        <div className="wcard-media">
          {w.media.map((m) =>
            m.type === "video" ? (
              <video key={m.url} src={m.url} controls playsInline preload="metadata" />
            ) : (
              <a key={m.url} href={m.url} target="_blank" rel="noreferrer"><img src={m.url} alt="Workout" loading="lazy" /></a>
            )
          )}
        </div>
      )}

      <div className="react-bar">
        {REACTIONS.map(({ kind, emoji }) => (
          <button
            key={kind}
            className={`react-btn${w.my_reactions.includes(kind) ? " on" : ""}`}
            onClick={() => toggle(kind)}
            aria-pressed={w.my_reactions.includes(kind)}
            aria-label={kind}
          >
            {emoji} {w.reaction_counts[kind] || ""}
          </button>
        ))}
        {!detail && (
          <Link to={`/workouts/${w.id}`} className="comment-link">
            <MessageCircle size={15} /> {w.comment_count || ""}
          </Link>
        )}
      </div>
      {err && <p className="error-text">{err}</p>}
    </li>
  );
}
