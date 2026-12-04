import React, { useEffect, useRef, useState } from "react";
import { DataComponent } from "../../data-app-public.jsx";

const feeds = [
  { agent: "GPT‑6.1 Sol", target: "Gpt", color: "#7050bd" },
  { agent: "Gemini 3.8 Flash", target: "Gemini", color: "#028875" },
  { agent: "Claude Opus 5.5", target: "Claude", color: "#b44d1e" },
];

function updateCamera(owner, target, { takeover = false, keepalive = false, signal } = {}) {
  return fetch("/api/camera", {
    method: "POST",
    headers: { "X-Dashboard-Camera": "1", "Content-Type": "application/json" },
    body: JSON.stringify({ owner, target, takeover }),
    keepalive,
    signal,
  });
}

export function Spectator({ agents }) {
  const [selected, setSelected] = useState(0);
  const [owner] = useState(() => crypto.randomUUID());
  const [perspective, setPerspective] = useState("first");
  const [visible, setVisible] = useState(!document.hidden);
  const [status, setStatus] = useState("off");
  const claimRequested = useRef(false);
  const active = status !== "off" && status !== "moved";
  const feed = feeds[selected];
  useEffect(() => {
    const release = () => {
      if (active) updateCamera(owner, null, { keepalive: true }).catch(() => {});
    };
    const changed = () => {
      setVisible(!document.hidden);
      if (document.hidden) release();
    };
    document.addEventListener("visibilitychange", changed);
    window.addEventListener("pagehide", release);
    return () => {
      document.removeEventListener("visibilitychange", changed);
      window.removeEventListener("pagehide", release);
      release();
    };
  }, [active, owner]);
  useEffect(() => {
    if (!active || !visible) return;
    setStatus("starting");
    const controller = new AbortController();
    let timer;
    async function lease() {
      const takeover = claimRequested.current;
      claimRequested.current = false;
      try {
        const response = await updateCamera(owner, feed.target, { takeover, signal: controller.signal });
        if (controller.signal.aborted) return;
        if (response.status === 409) {
          setStatus("moved");
          return;
        }
        setStatus(response.status === 204 ? "ready" : response.ok ? "starting" : "retrying");
        timer = window.setTimeout(lease, response.status === 202 ? 1200 : 6000);
      } catch {
        if (controller.signal.aborted) return;
        setStatus("retrying");
        timer = window.setTimeout(lease, 6000);
      }
    }
    lease();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [active, visible, feed.target, owner]);
  const address = new URL(window.location.href);
  address.port = "3000";
  address.pathname = "/";
  address.search = new URLSearchParams({ perspective }).toString();
  address.hash = "";
  function toggleCamera() {
    claimRequested.current = !active;
    setStatus(active ? "off" : "starting");
  }
  const isOffline = agents.find(row => row.agent === feed.agent)?.status === "Offline";
  return <DataComponent id="mc-spectator" queryId="agents" kind="custom" variant="card"
    title="Live spectator" description="An on-demand, separate spectator follows the selected agent and updates about once a second. The spectator only receives loaded chunks, so cave walls or chunk edges may fill the view."
    sourceRows={agents} displayRows={agents} headerControls={<div className="mc-controls">
      <label>Camera <select aria-label="Spectator camera" value={selected} onChange={event => setSelected(+event.target.value)}>
        {feeds.map((item, index) => <option key={item.target} value={index}>{item.agent}</option>)}
      </select></label>
      <button type="button" aria-pressed={perspective === "third"}
        onClick={() => setPerspective(perspective === "first" ? "third" : "first")}>
        {perspective === "first" ? "Third person" : "First person"}
      </button>
      <button type="button" onClick={toggleCamera}>{active ? "Stop camera" : "Start camera"}</button>
    </div>}>
    {status === "moved" ? <p>Camera moved to another tab. Select Start camera to bring it here.</p> :
      !active ? <p>Camera is off.</p> : isOffline ? <p>Camera offline while {feed.agent} reconnects.</p> :
      status === "ready" && visible ? <iframe className="mc-camera" key={feed.target + perspective} title={feed.agent + " live Minecraft camera"}
        src={address.toString()} loading="lazy" allowFullScreen /> :
      <p>{status === "retrying" ? "Camera unavailable. Retrying…" : "Starting spectator…"}</p>}
  </DataComponent>;
}

const prettyTime = (value) => new Date(value).toLocaleTimeString([], { timeZone: "America/Chicago" });

export function MovementMap({ positions }) {
  const [dimension, setDimension] = useState("overworld");
  const [minutes, setMinutes] = useState(15);
  const [ago, setAgo] = useState(0);
  const loaded = positions.map(row => ({ ...row, milliseconds: Date.parse(row.at) })).filter(row => Number.isFinite(row.milliseconds));
  const latest = loaded.at(-1)?.milliseconds;
  const scoped = loaded.filter(row => row.dimension === dimension && row.milliseconds >= latest - minutes * 60000);
  const stops = [...new Set(scoped.map(row => Math.floor(row.milliseconds / 5000)))];
  const lastIndex = Math.max(0, stops.length - 1);
  const target = stops[lastIndex - Math.min(ago, lastIndex)];
  const displayed = scoped.filter(row => Math.floor(row.milliseconds / 5000) <= target);
  const dimensions = [...new Set(["overworld", ...loaded.map(row => row.dimension)])];
  const minX = scoped.length ? Math.min(...scoped.map(row => row.x)) : 0;
  const minZ = scoped.length ? Math.min(...scoped.map(row => row.z)) : 0;
  const maxX = scoped.length ? Math.max(...scoped.map(row => row.x)) : 0;
  const maxZ = scoped.length ? Math.max(...scoped.map(row => row.z)) : 0;
  const size = Math.max(32, Math.ceil(Math.max(maxX - minX, maxZ - minZ) / 16) * 16 + 16);
  const x0 = (minX + maxX - size) / 2;
  const z0 = (minZ + maxZ - size) / 2;
  const grid = [0, 1, 2, 3, 4].map(i => i * 105 + 45);
  const point = (row) => [45 + 420 * (row.x - x0) / size, 45 + 420 * (row.z - z0) / size];
  function traces(agent) {
    const segments = [];
    for (const row of displayed.filter(row => row.agent === agent)) {
      const segment = segments.at(-1);
      if (!segment || row.milliseconds - segment.at(-1).milliseconds > 15000) segments.push([row]);
      else segment.push(row);
    }
    return segments;
  }
  function trailStatus(agent) {
    const samples = displayed.filter(row => row.agent === agent);
    if (!samples.length) return "No samples";
    if (samples.length === 1) return "One sample";
    const first = samples[0];
    if (samples.every(row => row.x === first.x && row.z === first.z)) return "No X/Z movement";
    if (!traces(agent).some(segment => segment.some(row => row.x !== segment[0].x || row.z !== segment[0].z))) {
      return "Movement across gaps";
    }
    return null;
  }
  const controls = <div className="mc-controls">
    <label>Dimension <select aria-label="Map dimension" value={dimension} onChange={event => { setDimension(event.target.value); setAgo(0); }}>
      {dimensions.map(name => <option key={name}>{name}</option>)}
    </select></label>
    <label>Window <select aria-label="Map window" value={minutes} onChange={event => { setMinutes(+event.target.value); setAgo(0); }}>
      <option value={15}>15 minutes</option><option value={60}>1 hour</option><option value={120}>2 hours</option>
    </select></label>
  </div>;
  return <DataComponent id="mc-movement" queryId="positions" kind="custom" variant="card" title="Bird’s-eye movement"
    description="Sampled player coordinates at 5-second intervals. X and Z share a block scale. Gaps longer than 15 seconds break a trail. Capture began when spectator telemetry was enabled."
    sourceRows={displayed} displayRows={displayed} headerControls={controls}>
    {!displayed.length ? <p>No movement samples for this view yet.</p> :
      <div className="mc-map" data-reviewed-rows>
        <svg viewBox="0 0 510 510" role="img" aria-label="Top-down map of sampled player trajectories by X and Z coordinates">
          <rect x="45" y="45" width="420" height="420" className="mc-map-bg" rx="4" />
          {grid.map((location, i) => <g key={location} className="mc-map-grid">
            <path d={`M${location} 45V465 M45 ${location}H465`} />
            <text x={location} y="489" textAnchor="middle">{Math.round(x0 + i * size / 4)}</text>
            <text x="38" y={location + 4} textAnchor="end">{Math.round(z0 + i * size / 4)}</text>
          </g>)}
          <text x="254" y="506" textAnchor="middle">X (east →)</text>
          <text x="45" y="26">Z (south ↓)</text>
          {feeds.map(feed => {
            const paths = traces(feed.agent);
            const last = paths.at(-1)?.at(-1);
            if (!last) return null;
            const [x, z] = point(last);
            return <g key={feed.agent} style={{ color: feed.color }}>
              {paths.map(segment => <polyline key={segment[0].at} points={segment.map(point).map(v => v.join(",")).join(" ")} />)}
              <circle cx={x} cy={z} r="5"><title>{feed.agent} · X {last.x}, Y {last.y}, Z {last.z} · {prettyTime(last.at)}</title></circle>
            </g>;
          })}
        </svg>
        <div className="mc-map-legend">
          {feeds.map(feed => {
            const status = trailStatus(feed.agent);
            return <span key={feed.agent}><i style={{ backgroundColor: feed.color }} />{feed.agent}{status && <small className="mc-trail-status"> · {status}</small>}</span>;
          })}
          <label>Replay position <input aria-label="Movement replay position" type="range" min="0" max={lastIndex}
            value={lastIndex - Math.min(ago, lastIndex)} onChange={event => setAgo(lastIndex - +event.target.value)} /></label>
          <span>{prettyTime(target * 5000)} CT {ago ? "" : "· Latest"}</span>
        </div>
      </div>}
  </DataComponent>;
}
