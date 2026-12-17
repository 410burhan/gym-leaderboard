import { useState } from "react";
import { supabase } from "../lib/supabase";

// Sign in with an email (straight to Supabase) or a username (the API looks up
// the email and signs in for us, then we adopt the session it returns).
async function signIn(identifier, password) {
  if (identifier.includes("@") && !identifier.startsWith("@")) {
    return supabase.auth.signInWithPassword({ email: identifier, password });
  }
  try {
    const res = await fetch(`${import.meta.env.VITE_API_URL}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ identifier, password }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) return { error: { message: data.detail || "Sign in failed" } };
    return supabase.auth.setSession({
      access_token: data.access_token,
      refresh_token: data.refresh_token,
    });
  } catch {
    return { error: { message: "Couldn't reach the server. Try again." } };
  }
}

export default function Login() {
  const [mode, setMode] = useState("signin"); // "signin" | "signup"
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    setBusy(true);

    let error = null;
    if (mode === "signin") {
      error = await signIn(email.trim(), password);
    } else {
      ({ error } = await supabase.auth.signUp({ email, password }));
    }
    setBusy(false);

    if (error) {
      setError(error.message);
      return;
    }
    if (mode === "signup") {
      setNotice("Account created. Check your email to confirm, then sign in.");
    }
  }

  return (
    <div className="auth-screen">
      <div className="auth-card">
        <h1>Set Together</h1>
        <p className="subtitle">Log workouts. Keep your group honest.</p>

        <form onSubmit={handleSubmit}>
          <label>
            {mode === "signin" ? "Email or username" : "Email"}
            <input
              type={mode === "signin" ? "text" : "email"}
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoComplete={mode === "signin" ? "username" : "email"}
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
            />
          </label>
          <label>
            Password
            <input
              type="password"
              required
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete={mode === "signin" ? "current-password" : "new-password"}
            />
          </label>

          {error && <p className="error-text">{error}</p>}
          {notice && <p className="notice-text">{notice}</p>}

          <button type="submit" disabled={busy}>
            {busy ? "Working..." : mode === "signin" ? "Sign in" : "Create account"}
          </button>
        </form>

        <button
          className="link-button"
          onClick={() => setMode(mode === "signin" ? "signup" : "signin")}
        >
          {mode === "signin" ? "New here? Create an account" : "Already have an account? Sign in"}
        </button>
      </div>
    </div>
  );
}
