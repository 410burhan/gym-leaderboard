import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Activity, Bookmark, Camera, Check, Plus, Repeat, Timer, X } from "lucide-react";
import { api, localDate } from "../lib/api";
import { useAuth } from "../lib/AuthContext";
import BodyMap from "../components/BodyMap";
import { MUSCLE_LABELS } from "../assets/bodyMapData";

const COMMON_EXERCISES = [
  "Bench Press", "Incline Bench Press", "Dumbbell Press", "Overhead Press", "Lateral Raise", "Tricep Pushdown",
  "Dips", "Push-up", "Pull-up", "Lat Pulldown", "Barbell Row", "Seated Cable Row", "Face Pull", "Deadlift",
  "Romanian Deadlift", "Back Squat", "Front Squat", "Leg Press", "Leg Extension", "Leg Curl", "Lunge",
  "Hip Thrust", "Calf Raise", "Bicep Curl", "Hammer Curl", "Preacher Curl", "Cable Crunch", "Plank",
];

let counter = 0;
const uid = () => `k${++counter}`;
const blankSet = (from) => ({ id: uid(), weight: from?.weight ?? "", reps: from?.reps ?? "" });

// [{exercise, reps, weight}, ...] -> grouped exercise cards, in first-seen order.
function exercisesFromSets(sets = []) {
  const byName = new Map();
  for (const s of sets) {
    const key = s.exercise.toLowerCase();
    if (!byName.has(key)) byName.set(key, { id: uid(), name: s.exercise, sets: [] });
    byName.get(key).sets.push({ id: uid(), weight: s.weight ? String(s.weight) : "", reps: String(s.reps) });
  }
  return [...byName.values()];
}

function beep() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    osc.frequency.value = 880;
    osc.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.25);
  } catch { /* audio not available */ }
  navigator.vibrate?.([200, 100, 200]);
}

const mmss = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

export default function LogWorkout() {
  const { session } = useAuth();
  const navigate = useNavigate();

  const [muscles, setMuscles] = useState([]);
  const [cardio, setCardio] = useState(false);
  const [duration, setDuration] = useState("");
  const [calories, setCalories] = useState("");
  const [exercises, setExercises] = useState([]);
  const [newExercise, setNewExercise] = useState("");
  const [notes, setNotes] = useState("");
  const [media, setMedia] = useState([]); // {id, file, preview, type}
  const [templates, setTemplates] = useState([]);
  const [templateName, setTemplateName] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  // Rest timer
  const [restSeconds, setRestSeconds] = useState(() => Number(localStorage.getItem("restSeconds")) || 90);
  const [restEnd, setRestEnd] = useState(null);
  const [now, setNow] = useState(Date.now());
  const fileRef = useRef(null);

  useEffect(() => {
    api.getTemplates().then(setTemplates).catch(() => {});
  }, []);

  useEffect(() => {
    if (!restEnd) return;
    const t = setInterval(() => {
      const n = Date.now();
      setNow(n);
      if (n >= restEnd) {
        setRestEnd(null);
        beep();
      }
    }, 250);
    return () => clearInterval(t);
  }, [restEnd]);

  useEffect(() => () => media.forEach((m) => URL.revokeObjectURL(m.preview)), []); // eslint-disable-line

  const remaining = restEnd ? Math.max(0, Math.ceil((restEnd - now) / 1000)) : 0;

  function startRest(seconds = restSeconds) {
    setNow(Date.now());
    setRestEnd(Date.now() + seconds * 1000);
  }

  function chooseRest(s) {
    setRestSeconds(s);
    localStorage.setItem("restSeconds", String(s));
    if (restEnd) startRest(s);
  }

  function toggleMuscle(m) {
    setError("");
    setMuscles((cur) => (cur.includes(m) ? cur.filter((x) => x !== m) : [...cur, m]));
  }

  // ---- templates / repeat ----

  function applyPayload({ muscles: m = [], is_cardio = false, sets = [] }) {
    setMuscles(m);
    setCardio(is_cardio);
    setExercises(exercisesFromSets(sets));
    setError("");
  }

  async function repeatLast() {
    try {
      const w = await api.getLastWorkout();
      applyPayload({
        muscles: w.muscles?.length ? w.muscles : [],
        is_cardio: w.is_cardio,
        sets: w.sets.map((s) => ({ exercise: s.exercise, reps: s.reps, weight: s.weight })),
      });
      if (!w.muscles?.length && !w.is_cardio) setError("Your last workout is from before muscle tracking - pick the muscles you hit.");
    } catch (e) {
      setError(e.status === 404 ? "No previous workout to repeat yet." : e.message);
    }
  }

  async function removeTemplate(id) {
    try {
      await api.deleteTemplate(id);
      setTemplates((t) => t.filter((x) => x.id !== id));
    } catch (e) {
      setError(e.message);
    }
  }

  // ---- exercises ----

  function addExercise() {
    const name = newExercise.trim();
    if (!name) return;
    setExercises((ex) => [...ex, { id: uid(), name, sets: [blankSet()] }]);
    setNewExercise("");
  }

  function updateSet(exId, setId, field, value) {
    setExercises((all) =>
      all.map((ex) =>
        ex.id !== exId ? ex : { ...ex, sets: ex.sets.map((s) => (s.id === setId ? { ...s, [field]: value } : s)) }
      )
    );
  }

  function addSet(exId) {
    setExercises((all) =>
      all.map((ex) => (ex.id !== exId ? ex : { ...ex, sets: [...ex.sets, blankSet(ex.sets[ex.sets.length - 1])] }))
    );
  }

  function removeSet(exId, setId) {
    setExercises((all) =>
      all
        .map((ex) => (ex.id !== exId ? ex : { ...ex, sets: ex.sets.filter((s) => s.id !== setId) }))
        .filter((ex) => ex.sets.length > 0)
    );
  }

  // ---- media ----

  function onPickFiles(e) {
    const picked = [...(e.target.files || [])];
    e.target.value = "";
    const next = [];
    for (const file of picked) {
      const isVideo = file.type.startsWith("video/");
      if (!isVideo && !file.type.startsWith("image/")) continue;
      if (isVideo && file.size > 50 * 1024 * 1024) {
        setError(`${file.name} is over 50 MB`);
        continue;
      }
      next.push({ id: uid(), file, preview: URL.createObjectURL(file), type: isVideo ? "video" : "image" });
    }
    setMedia((cur) => [...cur, ...next].slice(0, 6));
  }

  function removeMedia(id) {
    setMedia((cur) => {
      const m = cur.find((x) => x.id === id);
      if (m) URL.revokeObjectURL(m.preview);
      return cur.filter((x) => x.id !== id);
    });
  }

  // ---- cancel ----

  const dirty = muscles.length > 0 || cardio || exercises.length > 0 || media.length > 0 || notes.trim() !== "" || templateName.trim() !== "";

  function cancel() {
    if (busy) return; // don't abandon a half-finished upload
    if (dirty && !window.confirm("Discard this workout? Nothing will be logged.")) return;
    navigate("/");
  }

  // ---- submit ----

  function buildSets() {
    return exercises.flatMap((ex) =>
      ex.name.trim()
        ? ex.sets
            .filter((s) => Number(s.reps) > 0)
            .map((s) => ({ exercise: ex.name.trim(), reps: Math.round(Number(s.reps)), weight: Number(s.weight) || 0 }))
        : []
    );
  }

  async function submit() {
    setError("");
    if (!muscles.length && !cardio) return setError("Select a muscle group or turn on cardio");
    if (cardio && !duration && !calories) return setError("Enter minutes, calories, or both for cardio");

    const sets = buildSets();
    setBusy("Logging...");
    try {
      const uploaded = [];
      for (let i = 0; i < media.length; i++) {
        setBusy(`Uploading ${i + 1}/${media.length}...`);
        uploaded.push(await api.uploadWorkoutMedia(media[i].file, session.user.id));
      }
      setBusy("Logging...");
      const workout = await api.logWorkout({
        muscles,
        is_cardio: cardio,
        duration_minutes: cardio && duration ? Math.round(Number(duration)) : null,
        calories: cardio && calories ? Math.round(Number(calories)) : null,
        sets,
        media: uploaded,
        notes: notes.trim() || null,
        logged_on: localDate(),
      });

      if (templateName.trim()) {
        try {
          await api.createTemplate(templateName.trim(), { muscles, is_cardio: cardio, sets });
        } catch { /* the workout is logged; a failed template save isn't worth blocking on */ }
      }
      navigate("/", { state: { logged: { prs: workout.pr_exercises } } });
    } catch (e) {
      setError(e.message);
      setBusy("");
    }
  }

  return (
    <div className="log-page">
      <div className="row-between">
        <h1>Log workout</h1>
        <button className="btn-secondary cancel-top" onClick={cancel} disabled={!!busy}>
          <X size={15} style={{ verticalAlign: -3 }} /> Cancel
        </button>
      </div>
      <p className="subtitle">Pick what you hit, add your lifts, attach a photo or video.</p>

      <section className="panel log-section">
        <div className="chip-row" style={{ marginBottom: templates.length ? "0.6rem" : 0 }}>
          <button className="chip" onClick={repeatLast}><Repeat size={13} style={{ verticalAlign: -2 }} /> Repeat last workout</button>
          {templates.map((t) => (
            <span key={t.id} className="chip tpl-chip">
              <button className="tpl-load" onClick={() => applyPayload(t.payload)}>{t.name}</button>
              <button className="tpl-del" onClick={() => removeTemplate(t.id)} aria-label={`Delete template ${t.name}`}><X size={12} /></button>
            </span>
          ))}
        </div>
      </section>

      <section className="panel log-section">
        <BodyMap selected={muscles} onToggle={toggleMuscle} />
        {muscles.length > 0 && (
          <div className="sel-chips">
            {muscles.map((m) => (
              <span key={m} className="sel-chip">
                {MUSCLE_LABELS[m]}
                <button onClick={() => toggleMuscle(m)} aria-label={`Remove ${MUSCLE_LABELS[m]}`}>&times;</button>
              </span>
            ))}
          </div>
        )}
      </section>

      <section className="panel log-section">
        <div className="row-between">
          <div>
            <strong>Cardio</strong>
            <p className="subtitle" style={{ margin: 0 }}>Add time and calories</p>
          </div>
          <button className={cardio ? "" : "btn-secondary"} onClick={() => setCardio((c) => !c)} aria-pressed={cardio}>
            <Activity size={15} style={{ verticalAlign: -3 }} /> Cardio
          </button>
        </div>
        {cardio && (
          <div className="two-col">
            <label>Duration (min)
              <input type="number" inputMode="numeric" min="1" max="600" placeholder="30" value={duration} onChange={(e) => setDuration(e.target.value)} />
            </label>
            <label>Calories burned
              <input type="number" inputMode="numeric" min="1" max="10000" placeholder="250" value={calories} onChange={(e) => setCalories(e.target.value)} />
            </label>
          </div>
        )}
      </section>

      <section className="panel log-section">
        <strong>Exercises</strong>
        <p className="subtitle" style={{ margin: "0 0 0.6rem" }}>Optional - log sets to track PRs and volume.</p>

        {exercises.map((ex) => (
          <div key={ex.id} className="ex-card">
            <div className="row-between">
              <strong>{ex.name}</strong>
              <button className="icon-button" onClick={() => setExercises((all) => all.filter((x) => x.id !== ex.id))} aria-label={`Remove ${ex.name}`}><X size={16} /></button>
            </div>
            <div className="set-head"><span>Set</span><span>lb</span><span>Reps</span><span /><span /></div>
            {ex.sets.map((s, i) => (
              <div key={s.id} className="set-row">
                <span className="set-num">{i + 1}</span>
                <input type="number" inputMode="decimal" min="0" placeholder="0" value={s.weight} onChange={(e) => updateSet(ex.id, s.id, "weight", e.target.value)} aria-label={`Set ${i + 1} weight`} />
                <input type="number" inputMode="numeric" min="1" placeholder="0" value={s.reps} onChange={(e) => updateSet(ex.id, s.id, "reps", e.target.value)} aria-label={`Set ${i + 1} reps`} />
                <button className="icon-button-outline" onClick={() => startRest()} aria-label="Done - start rest timer" title="Done - start rest timer"><Check size={16} /></button>
                <button className="icon-button" onClick={() => removeSet(ex.id, s.id)} aria-label="Remove set"><X size={16} /></button>
              </div>
            ))}
            <button className="btn-secondary add-set" onClick={() => addSet(ex.id)}><Plus size={14} style={{ verticalAlign: -2 }} /> Add set</button>
          </div>
        ))}

        <div className="follow-inline">
          <input
            list="exercise-list"
            placeholder="Add exercise (e.g. Bench Press)"
            value={newExercise}
            onChange={(e) => setNewExercise(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addExercise())}
            maxLength={60}
          />
          <datalist id="exercise-list">{COMMON_EXERCISES.map((n) => <option key={n} value={n} />)}</datalist>
          <button onClick={addExercise} disabled={!newExercise.trim()}>Add</button>
        </div>
      </section>

      <section className="panel log-section">
        <div className="row-between">
          <div>
            <strong>Photo or video</strong>
            <p className="subtitle" style={{ margin: 0 }}>Attach to this workout</p>
          </div>
          <button className="btn-secondary" onClick={() => fileRef.current?.click()}><Camera size={15} style={{ verticalAlign: -3 }} /> Add</button>
        </div>
        <input ref={fileRef} type="file" accept="image/*,video/*" multiple hidden onChange={onPickFiles} />
        {media.length > 0 && (
          <div className="thumb-row">
            {media.map((m) => (
              <div key={m.id} className="thumb">
                {m.type === "video" ? <video src={m.preview} muted playsInline /> : <img src={m.preview} alt="" />}
                <button onClick={() => removeMedia(m.id)} aria-label="Remove attachment">&times;</button>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="panel log-section">
        <label>Notes (optional)
          <input value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={500} placeholder="How did it feel?" />
        </label>
        <label style={{ marginTop: "0.75rem" }}><span><Bookmark size={13} style={{ verticalAlign: -2 }} /> Save as template (optional)</span>
          <input value={templateName} onChange={(e) => setTemplateName(e.target.value)} maxLength={60} placeholder='Name it, e.g. "Push day"' />
        </label>
      </section>

      {error && <p className="error-text">{error}</p>}
      <button className="log-submit" onClick={submit} disabled={!!busy}>{busy || "Log workout"}</button>
      <button className="btn-secondary log-cancel" onClick={cancel} disabled={!!busy}>Cancel</button>

      {(restEnd || exercises.length > 0) && (
      <div className="rest-bar">
        {restEnd ? (
          <>
            <Timer size={16} />
            <strong className="rest-time">{mmss(remaining)}</strong>
            <button className="btn-secondary" onClick={() => startRest(remaining + 30)}>+30s</button>
            <button className="btn-secondary" onClick={() => setRestEnd(null)}>Skip</button>
          </>
        ) : (
          <>
            <Timer size={16} /> <span className="rest-label">Rest</span>
            {[60, 90, 120, 180].map((s) => (
              <button key={s} className={`rest-pick${restSeconds === s ? " on" : ""}`} onClick={() => chooseRest(s)}>{mmss(s)}</button>
            ))}
            <button onClick={() => startRest()}>Start</button>
          </>
        )}
      </div>
      )}
    </div>
  );
}
