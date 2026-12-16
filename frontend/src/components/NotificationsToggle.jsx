import { useEffect, useState } from "react";
import { Bell, BellOff } from "lucide-react";
import { api } from "../lib/api";

function urlBase64ToUint8Array(b64) {
  const pad = "=".repeat((4 - (b64.length % 4)) % 4);
  const raw = atob((b64 + pad).replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from([...raw].map((c) => c.charCodeAt(0)));
}

const supported = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

export default function NotificationsToggle() {
  const [state, setState] = useState("loading"); // loading | unsupported | off-server | off | on | blocked
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    (async () => {
      if (!supported()) return setState("unsupported");
      try {
        const { enabled } = await api.getPushKey();
        if (!enabled) return setState("off-server");
        if (Notification.permission === "denied") return setState("blocked");
        const reg = await navigator.serviceWorker.ready;
        setState((await reg.pushManager.getSubscription()) ? "on" : "off");
      } catch {
        setState("unsupported");
      }
    })();
  }, []);

  async function enable() {
    setBusy(true);
    setError("");
    try {
      const perm = await Notification.requestPermission();
      if (perm !== "granted") return setState(perm === "denied" ? "blocked" : "off");
      const { public_key } = await api.getPushKey();
      const reg = await navigator.serviceWorker.ready;
      const sub = await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: urlBase64ToUint8Array(public_key),
      });
      await api.pushSubscribe(sub.toJSON());
      setState("on");
    } catch (e) {
      setError(e.message || "Couldn't turn on notifications");
    } finally {
      setBusy(false);
    }
  }

  async function disable() {
    setBusy(true);
    setError("");
    try {
      const reg = await navigator.serviceWorker.ready;
      const sub = await reg.pushManager.getSubscription();
      if (sub) {
        await api.pushUnsubscribe(sub.endpoint);
        await sub.unsubscribe();
      }
      setState("off");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (state === "loading" || state === "off-server") return null;

  return (
    <div className="panel notif-panel">
      <div className="row-between">
        <div>
          <strong>Notifications</strong>
          <p className="subtitle" style={{ margin: 0 }}>
            {state === "on" && "On - streak reminders, reactions, challenges, gym buddies."}
            {state === "off" && "Get pinged for reactions, challenges, streaks and buddy invites."}
            {state === "blocked" && "Blocked in your browser settings for this site."}
            {state === "unsupported" && "Not supported here. On iPhone, add the app to your Home Screen first."}
          </p>
        </div>
        {state === "off" && <button onClick={enable} disabled={busy}><Bell size={15} style={{ verticalAlign: -3 }} /> Turn on</button>}
        {state === "on" && <button className="btn-secondary" onClick={disable} disabled={busy}><BellOff size={15} style={{ verticalAlign: -3 }} /> Turn off</button>}
      </div>
      {error && <p className="error-text">{error}</p>}
    </div>
  );
}
