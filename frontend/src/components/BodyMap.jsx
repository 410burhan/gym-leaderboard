import { useCallback, useEffect, useRef, useState } from "react";
import { BODY_DATA, MUSCLE_LABELS } from "../assets/bodyMapData";

/*
  Anatomy map with a front and a back body drawn in ONE svg and scaled by the
  same code, so they are always exactly the same size.

  Select mode (default): both bodies start small and side by side with nothing
  selectable. Tap a body (or the empty area around it) to zoom it in - the other
  swivels away - then tap muscles to toggle them. Tap empty space to zoom back out.

  Heat mode (`heat` prop): read-only, both bodies side by side, muscles shaded
  by how often they were trained.
*/

const HEIGHT = 480;
const FULL = HEIGHT / 222; // scale at which a body fills the stage height
const KY = 125 / 100.5;    // front art ends at y~195; stretch legs so it matches the back's 220

function scaleFront(poly) {
  const n = poly.split(" ").map(Number);
  const out = [];
  for (let i = 0; i < n.length; i += 2) {
    const y = n[i + 1];
    out.push(n[i].toFixed(1), (y <= 95 ? y : 95 + (y - 95) * KY).toFixed(1));
  }
  return out.join(" ");
}

const FRONT = BODY_DATA.F.map(([m, polys]) => [m, polys.map(scaleFront)]);
const BACK = BODY_DATA.B;

function targets(W, state) {
  const C = W / 2;
  const small = { s: FULL * 0.7, sx: 1, o: 1 };
  const big = { s: FULL, sx: 1, o: 1 };
  const side = { s: FULL * 0.5, sx: 0.74, o: 0.45 };
  if (state === "front") return { front: { cx: C, ...big }, back: { cx: C + 128, ...side } };
  if (state === "back") return { front: { cx: C - 128, ...side }, back: { cx: C, ...big } };
  return { front: { cx: C - 92, ...small }, back: { cx: C + 92, ...small } };
}

function heatFill(count, max) {
  if (!count) return null;
  const t = Math.min(1, count / Math.max(max, 3));
  // #3a3731 -> accent #ff7a3d
  const mix = (a, b) => Math.round(a + (b - a) * (0.35 + 0.65 * t));
  return `rgb(${mix(0x3a, 0xff)},${mix(0x37, 0x7a)},${mix(0x31, 0x3d)})`;
}

export default function BodyMap({ selected = [], onToggle, heat = null }) {
  const readOnly = heat !== null;
  const stageRef = useRef(null);
  const [W, setW] = useState(374);
  const [state, setState] = useState("none");
  const [hover, setHover] = useState(null);
  const [view, setView] = useState(() => targets(374, "none"));
  const viewRef = useRef(view);
  const raf = useRef(0);
  const swipedAt = useRef(0);
  const touchX = useRef(null);
  const reduce = useRef(false);

  useEffect(() => {
    reduce.current = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
  }, []);

  // Track the stage width so figures stay centred on any screen.
  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    const measure = () => setW(el.clientWidth || 374);
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const animateTo = useCallback((to, instant) => {
    cancelAnimationFrame(raf.current);
    const from = viewRef.current;
    if (instant || reduce.current) {
      viewRef.current = to;
      setView(to);
      return;
    }
    const t0 = performance.now();
    const step = (now) => {
      const p = Math.min(1, (now - t0) / 550);
      const e = 1 - Math.pow(1 - p, 3);
      const next = {};
      for (const k of ["front", "back"]) {
        const a = from[k], b = to[k];
        next[k] = {};
        for (const f of ["cx", "s", "sx", "o"]) next[k][f] = a[f] + (b[f] - a[f]) * e;
      }
      viewRef.current = next;
      setView(next);
      if (p < 1) raf.current = requestAnimationFrame(step);
    };
    raf.current = requestAnimationFrame(step);
  }, []);

  // Re-centre (instantly) when the width changes; animate on state changes.
  useEffect(() => {
    animateTo(targets(W, state), true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [W]);
  useEffect(() => () => cancelAnimationFrame(raf.current), []);

  function go(next) {
    setState(next);
    animateTo(targets(W, next), false);
  }

  function onClick(e) {
    if (readOnly) return;
    if (Date.now() - swipedAt.current < 350) return;
    const fig = e.target.closest?.(".fig");
    if (!fig) return go("none");
    const side = fig.dataset.side;
    if (side !== state) return go(side);
    const mu = e.target.closest(".mu");
    if (mu) onToggle?.(mu.dataset.m);
  }

  function onTouchEnd(e) {
    if (touchX.current === null || readOnly) return;
    const dx = e.changedTouches[0].clientX - touchX.current;
    touchX.current = null;
    if (state !== "none" && Math.abs(dx) > 50) {
      swipedAt.current = Date.now();
      go(state === "front" ? "back" : "front");
    }
  }

  const max = heat ? Math.max(0, ...Object.values(heat)) : 0;

  function renderFig(side, list) {
    const v = view[side];
    const active = !readOnly && state === side;
    return (
      <g
        key={side}
        className={`fig${active ? " act" : ""}`}
        data-side={side}
        opacity={v.o}
        transform={`translate(${v.cx},240) scale(${v.s * v.sx},${v.s}) translate(-50,-110)`}
      >
        {!readOnly && <rect className="zone" x="-26" y="-21" width="152" height="242" />}
        {list.map(([m, polys], i) => {
          if (m === "_") {
            return (
              <g key={i} className="inert">
                {polys.map((p, j) => <polygon key={j} points={p} />)}
              </g>
            );
          }
          const on = selected.includes(m);
          const fill = readOnly ? heatFill(heat[m], max) : null;
          return (
            <g
              key={i}
              className={`mu${on ? " on" : ""}`}
              data-m={m}
              role={readOnly ? undefined : "button"}
              aria-pressed={readOnly ? undefined : on}
              aria-label={MUSCLE_LABELS[m]}
              tabIndex={active ? 0 : -1}
              onMouseEnter={() => active && setHover(m)}
              onMouseLeave={() => setHover(null)}
              onKeyDown={(e) => {
                if (active && (e.key === "Enter" || e.key === " ")) {
                  e.preventDefault();
                  onToggle?.(m);
                }
              }}
            >
              {polys.map((p, j) => (
                <polygon key={j} points={p} style={fill ? { fill } : undefined} />
              ))}
            </g>
          );
        })}
      </g>
    );
  }

  // The zoomed-in body is drawn last so it sits on top of the other one.
  const order = state === "front" && !readOnly ? ["back", "front"] : ["front", "back"];
  const lists = { front: FRONT, back: BACK };

  const hint = readOnly
    ? null
    : hover
    ? MUSCLE_LABELS[hover]
    : state === "none"
    ? "Tap the front or back body"
    : "Tap a muscle. Tap empty space to zoom out.";

  return (
    <div className={`bodymap${readOnly ? " bodymap-heat" : ""}`}>
      <div
        className="bodymap-stage"
        ref={stageRef}
        onTouchStart={(e) => { touchX.current = e.touches[0].clientX; }}
        onTouchEnd={onTouchEnd}
      >
        <svg
          viewBox={`0 0 ${W} ${HEIGHT}`}
          role="group"
          aria-label={readOnly ? "Muscle heatmap" : "Body muscle map"}
          onClick={onClick}
        >
          {order.map((side) => renderFig(side, lists[side]))}
        </svg>
      </div>
      {hint && <p className="bodymap-hint">{hint}</p>}
    </div>
  );
}
