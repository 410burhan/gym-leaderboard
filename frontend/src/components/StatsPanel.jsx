import { useEffect, useState } from "react";
import { Flame, Trophy } from "lucide-react";
import { api } from "../lib/api";
import BodyMap from "./BodyMap";

const METRICS = [
  { key: "workouts", label: "Workouts", unit: "" },
  { key: "volume", label: "Volume", unit: " lb" },
  { key: "calories", label: "Calories", unit: " cal" },
  { key: "minutes", label: "Minutes", unit: " min" },
];

function BarChart({ rows, metric }) {
  const max = Math.max(1, ...rows.map((r) => r[metric.key]));
  const W = 340, H = 130, pad = 18, gap = 6;
  const bw = (W - pad * 2 - gap * (rows.length - 1)) / rows.length;
  const fmt = (v) => (v >= 10000 ? `${Math.round(v / 1000)}k` : v >= 1000 ? `${(v / 1000).toFixed(1)}k` : String(v));
  const total = rows.reduce((n, r) => n + r[metric.key], 0);
  return (
    <figure className="chart" aria-label={`${metric.label} per week, last ${rows.length} weeks`}>
      <svg viewBox={`0 0 ${W} ${H + 22}`} role="img">
        {rows.map((r, i) => {
          const v = r[metric.key];
          const h = (v / max) * H;
          const x = pad + i * (bw + gap);
          const label = new Date(r.week + "T00:00:00").toLocaleDateString(undefined, { month: "numeric", day: "numeric" });
          const last = i === rows.length - 1;
          return (
            <g key={r.week}>
              <rect x={x} y={H - h} width={bw} height={Math.max(h, v ? 2 : 0)} rx="2" fill={last ? "var(--accent)" : "#6b5a4a"}>
                <title>{`Week of ${label}: ${v}${metric.unit}`}</title>
              </rect>
              {(i % 3 === 0 || last) && (
                <text x={x + bw / 2} y={H + 14} textAnchor="middle" fontSize="9" fill="var(--chalk-dim)">{label}</text>
              )}
              {v > 0 && last && (
                <text x={x + bw / 2} y={H - h - 4} textAnchor="middle" fontSize="9" fill="var(--chalk)">{fmt(v)}</text>
              )}
            </g>
          );
        })}
        <line x1={pad} x2={W - pad} y1={H} y2={H} stroke="var(--line)" />
      </svg>
      <figcaption className="chart-total">{fmt(total)}{metric.unit} over {rows.length} weeks</figcaption>
    </figure>
  );
}

// Streak badges + muscle heatmap + weekly charts + recent PRs for one person.
export default function StatsPanel({ username, isOwn }) {
  const [stats, setStats] = useState(null);
  const [error, setError] = useState("");
  const [range, setRange] = useState("heat_7d");
  const [metric, setMetric] = useState(METRICS[0]);

  useEffect(() => {
    let live = true;
    (isOwn ? api.getMyStats() : api.getStats(username))
      .then((s) => live && setStats(s))
      .catch((e) => live && setError(e.message));
    return () => { live = false; };
  }, [username, isOwn]);

  if (error) return <p className="error-text">{error}</p>;
  if (!stats) return null;

  const hasHeat = Object.keys(stats[range]).length > 0;
  const hasChartData = stats.weekly.some((r) => r.workouts > 0);

  return (
    <section>
      <div className="streak-row">
        <div className="streak-card">
          <Flame size={18} className={stats.day_streak > 0 ? "flame on" : "flame"} />
          <strong>{stats.day_streak}</strong>
          <span>day streak</span>
        </div>
        <div className="streak-card">
          <strong>{stats.week_streak}</strong>
          <span>week streak</span>
          <em>{stats.workouts_this_week}/{stats.weekly_goal} this week</em>
        </div>
        <div className="streak-card">
          <strong>{stats.best_day_streak}</strong>
          <span>best streak</span>
        </div>
      </div>

      <div className="row-between" style={{ marginTop: "1.25rem" }}>
        <h2 className="section-heading" style={{ margin: 0 }}>Muscles trained</h2>
        <div className="seg">
          <button className={range === "heat_7d" ? "on" : ""} onClick={() => setRange("heat_7d")}>7 days</button>
          <button className={range === "heat_30d" ? "on" : ""} onClick={() => setRange("heat_30d")}>30 days</button>
        </div>
      </div>
      <div className="panel" style={{ marginTop: "0.6rem", padding: "0.5rem" }}>
        <BodyMap heat={stats[range]} />
        <p className="bodymap-hint">
          {hasHeat ? "Brighter = trained more often. Dark muscles are the ones you're neglecting." : "Log a workout with muscles selected to light this up."}
        </p>
      </div>

      <div className="row-between" style={{ marginTop: "1.25rem" }}>
        <h2 className="section-heading" style={{ margin: 0 }}>Progress</h2>
        <div className="seg">
          {METRICS.map((m) => (
            <button key={m.key} className={metric.key === m.key ? "on" : ""} onClick={() => setMetric(m)}>{m.label}</button>
          ))}
        </div>
      </div>
      <div className="panel" style={{ marginTop: "0.6rem" }}>
        {hasChartData ? <BarChart rows={stats.weekly} metric={metric} /> : <p className="empty-text" style={{ margin: 0 }}>Charts appear after your first workout.</p>}
      </div>

      {stats.recent_prs.length > 0 && (
        <>
          <h2 className="section-heading">Recent PRs</h2>
          <ul className="feed-list">
            {stats.recent_prs.map((p, i) => (
              <li key={i} className="feed-card feed-card-compact">
                <Trophy size={15} color="var(--accent)" />
                <span className="feed-detail" style={{ flex: 1 }}>
                  <strong>{p.exercise}</strong> {p.weight ? `${p.weight} lb x ${p.reps}` : `${p.reps} reps`}
                </span>
                <span className="feed-date">{p.date}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
