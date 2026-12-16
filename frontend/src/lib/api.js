import { supabase } from "./supabase";

const API_URL = import.meta.env.VITE_API_URL;
const VIDEO_BUCKET = "post-videos";

async function request(path, options = {}) {
  const {
    data: { session },
  } = await supabase.auth.getSession();

  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(session ? { Authorization: `Bearer ${session.access_token}` } : {}),
      ...options.headers,
    },
  });

  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const err = new Error(body.detail || `Request failed: ${res.status}`);
    err.status = res.status;
    throw err;
  }

  if (res.status === 204) return null;
  return res.json();
}

export const BODY_PARTS = ["push", "pull", "legs", "core", "cardio", "full body", "rest day"];

// The caller's LOCAL calendar date (YYYY-MM-DD). The server runs in UTC, so
// without this a 9pm workout in Texas would be logged as "tomorrow".
export function localDate(d = new Date()) {
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

const MAX_VIDEO_BYTES = 50 * 1024 * 1024;

// Shrinks big phone photos before upload (max 1600px on the long side, JPEG).
async function resizeImage(file, maxSide = 1600) {
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  const blob = await new Promise((res) => canvas.toBlob(res, "image/jpeg", 0.85));
  return blob || file;
}

export const api = {
  // Profiles
  createProfile: (username, displayName, bio) =>
    request("/profiles", {
      method: "POST",
      body: JSON.stringify({ username, display_name: displayName, bio: bio || null }),
    }),
  getMyProfile: () => request("/profiles/me"),
  updateMyProfile: (updates) =>
    request("/profiles/me", { method: "PATCH", body: JSON.stringify(updates) }),
  getProfile: (username) => request(`/profiles/${username}`),
  searchProfiles: (q) => request(`/profiles/search?q=${encodeURIComponent(q)}`),
  getUserWorkouts: (username) => request(`/profiles/${username}/workouts`),

  // Follows
  follow: (username) => request(`/follows/${username}`, { method: "POST" }),
  unfollow: (username) => request(`/follows/${username}`, { method: "DELETE" }),

  // Workouts
  logWorkout: (workout) => request("/workouts", { method: "POST", body: JSON.stringify(workout) }),
  getMyWorkouts: () => request("/workouts/me"),
  getLastWorkout: () => request("/workouts/last"),
  getWorkout: (id) => request(`/workouts/${id}`),
  deleteWorkout: (workoutId) => request(`/workouts/${workoutId}`, { method: "DELETE" }),
  addReaction: (id, kind) => request(`/workouts/${id}/reactions/${kind}`, { method: "PUT" }),
  removeReaction: (id, kind) => request(`/workouts/${id}/reactions/${kind}`, { method: "DELETE" }),
  getWorkoutComments: (id) => request(`/workouts/${id}/comments`),
  addWorkoutComment: (id, body) =>
    request(`/workouts/${id}/comments`, { method: "POST", body: JSON.stringify({ body }) }),
  deleteWorkoutComment: (id) => request(`/workout-comments/${id}`, { method: "DELETE" }),

  // Templates
  getTemplates: () => request("/templates"),
  createTemplate: (name, payload) =>
    request("/templates", { method: "POST", body: JSON.stringify({ name, payload }) }),
  deleteTemplate: (id) => request(`/templates/${id}`, { method: "DELETE" }),

  // Stats (streaks, heatmap, charts)
  getMyStats: () => request(`/stats/me?today=${localDate()}`),
  getStats: (username) => request(`/stats/${username}?today=${localDate()}`),

  // Challenges
  getChallenges: () => request(`/challenges?today=${localDate()}`),
  getChallenge: (id) => request(`/challenges/${id}?today=${localDate()}`),
  createChallenge: (c) =>
    request(`/challenges?today=${localDate()}`, { method: "POST", body: JSON.stringify(c) }),
  joinChallenge: (id) => request(`/challenges/${id}/join`, { method: "POST" }),
  leaveChallenge: (id) => request(`/challenges/${id}/leave`, { method: "POST" }),
  deleteChallenge: (id) => request(`/challenges/${id}`, { method: "DELETE" }),

  // Gym check-ins
  getActiveCheckins: () => request("/checkins/active"),
  checkIn: (gymName) =>
    request("/checkins", { method: "POST", body: JSON.stringify({ gym_name: gymName || null }) }),
  checkOut: () => request("/checkins/active", { method: "DELETE" }),

  // Buddy invites
  getBuddies: () => request("/buddies"),
  createBuddy: (b) => request("/buddies", { method: "POST", body: JSON.stringify(b) }),
  rsvpBuddy: (id) => request(`/buddies/${id}/rsvp`, { method: "POST" }),
  cancelRsvp: (id) => request(`/buddies/${id}/rsvp`, { method: "DELETE" }),
  deleteBuddy: (id) => request(`/buddies/${id}`, { method: "DELETE" }),

  // Push notifications
  getPushKey: () => request("/push/public-key"),
  pushSubscribe: (sub) => request("/push/subscribe", { method: "POST", body: JSON.stringify(sub) }),
  pushUnsubscribe: (endpoint) =>
    request("/push/unsubscribe", { method: "POST", body: JSON.stringify({ endpoint }) }),

  // Feed
  getFeed: () => request("/feed"),

  // Video upload - straight to Supabase Storage, never through the backend.
  // File lives at post-videos/{userId}/{uuid}.{ext}; RLS on the bucket
  // restricts each user to writing inside their own folder.
  uploadVideo: async (file, userId) => {
    const ext = file.name.split(".").pop();
    const path = `${userId}/${crypto.randomUUID()}.${ext}`;

    const { error } = await supabase.storage.from(VIDEO_BUCKET).upload(path, file);
    if (error) throw new Error(error.message);

    const { data } = supabase.storage.from(VIDEO_BUCKET).getPublicUrl(path);
    return data.publicUrl;
  },

  // Photo / video attached to a workout log. Same bucket and per-user folder
  // rules as PR videos. Photos are resized; videos are capped at 50 MB.
  uploadWorkoutMedia: async (file, userId) => {
    const isVideo = file.type.startsWith("video/");
    if (isVideo && file.size > MAX_VIDEO_BYTES) {
      throw new Error("Videos can be up to 50 MB");
    }
    let body = file;
    let ext = (file.name.split(".").pop() || "bin").toLowerCase();
    if (!isVideo) {
      try {
        body = await resizeImage(file);
        ext = "jpg";
      } catch {
        // Can't decode (e.g. HEIC in some browsers) - upload the original.
      }
    }
    const path = `${userId}/workout-${crypto.randomUUID()}.${ext}`;
    const { error } = await supabase.storage.from(VIDEO_BUCKET).upload(path, body, {
      contentType: body.type || file.type || undefined,
    });
    if (error) throw new Error(error.message);
    const { data } = supabase.storage.from(VIDEO_BUCKET).getPublicUrl(path);
    return { url: data.publicUrl, type: isVideo ? "video" : "image" };
  },

  // Posts
  createPost: (videoUrl, caption, workoutId) =>
    request("/posts", {
      method: "POST",
      body: JSON.stringify({ video_url: videoUrl, caption: caption || null, workout_id: workoutId || null }),
    }),
  getPostFeed: () => request("/posts/feed"),
  getPost: (postId) => request(`/posts/${postId}`),
  deletePost: (postId) => request(`/posts/${postId}`, { method: "DELETE" }),
  getUserPosts: (username) => request(`/profiles/${username}/posts`),

  // Likes
  likePost: (postId) => request(`/posts/${postId}/like`, { method: "POST" }),
  unlikePost: (postId) => request(`/posts/${postId}/like`, { method: "DELETE" }),

  // Comments
  addComment: (postId, body) =>
    request(`/posts/${postId}/comments`, { method: "POST", body: JSON.stringify({ body }) }),
  getComments: (postId) => request(`/posts/${postId}/comments`),
  deleteComment: (commentId) => request(`/comments/${commentId}`, { method: "DELETE" }),
};
