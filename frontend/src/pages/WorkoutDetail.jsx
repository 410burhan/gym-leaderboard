import { useEffect, useState } from "react";
import { useNavigate, useParams, Link } from "react-router-dom";
import { ChevronLeft, Trash2 } from "lucide-react";
import { api } from "../lib/api";
import { useProfile } from "../lib/ProfileContext";
import Avatar from "../components/Avatar";
import WorkoutCard from "../components/WorkoutCard";

export default function WorkoutDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { profile } = useProfile();
  const [entry, setEntry] = useState(null);
  const [comments, setComments] = useState([]);
  const [body, setBody] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    Promise.all([api.getWorkout(id), api.getWorkoutComments(id)])
      .then(([e, c]) => { setEntry(e); setComments(c); })
      .catch((e) => setError(e.message));
  }, [id]);

  async function submit(e) {
    e.preventDefault();
    if (!body.trim()) return;
    setBusy(true);
    try {
      const c = await api.addWorkoutComment(id, body.trim());
      setComments((cur) => [...cur, c]);
      setBody("");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function removeComment(cid) {
    try {
      await api.deleteWorkoutComment(cid);
      setComments((cur) => cur.filter((c) => c.id !== cid));
    } catch (err) {
      setError(err.message);
    }
  }

  async function removeWorkout() {
    if (!window.confirm("Delete this workout? This can't be undone.")) return;
    try {
      await api.deleteWorkout(id);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err.message);
    }
  }

  if (error && !entry) return <p className="error-text">{error}</p>;
  if (!entry) return <p className="empty-text">Loading...</p>;

  const isMine = profile && entry.workout.user_id === profile.id;

  return (
    <div>
      <button className="back-button" onClick={() => navigate(-1)}><ChevronLeft size={18} /> Back</button>
      <ul className="feed-list"><WorkoutCard entry={entry} detail /></ul>
      {isMine && (
        <button className="btn-secondary" style={{ marginTop: "0.75rem" }} onClick={removeWorkout}>
          <Trash2 size={14} style={{ verticalAlign: -2 }} /> Delete workout
        </button>
      )}

      <h2 className="section-heading">Comments</h2>
      {comments.length === 0 && <p className="empty-text">No comments yet.</p>}
      <ul className="comment-list">
        {comments.map((c) => (
          <li key={c.id} className="comment-item">
            <Link to={`/u/${c.username}`}><Avatar name={c.display_name} url={c.avatar_url} size={28} /></Link>
            <div style={{ flex: 1 }}>
              <Link to={`/u/${c.username}`} className="comment-author">{c.display_name}</Link>
              <span className="comment-body"> {c.body}</span>
            </div>
            {profile?.id === c.user_id && (
              <button className="icon-button" onClick={() => removeComment(c.id)} aria-label="Delete comment"><Trash2 size={14} /></button>
            )}
          </li>
        ))}
      </ul>

      <form onSubmit={submit} className="comment-form">
        <input value={body} onChange={(e) => setBody(e.target.value)} placeholder="Add a comment..." maxLength={500} />
        <button disabled={busy || !body.trim()}>Post</button>
      </form>
      {error && <p className="error-text">{error}</p>}
    </div>
  );
}
