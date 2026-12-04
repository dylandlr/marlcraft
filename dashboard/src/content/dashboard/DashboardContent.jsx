import React, { useEffect, useState } from "react";
import {
  DataComponent, DataTable, EvidenceChart, SectionHeader, SortableItem, SortableRegion, useDataApp
} from "../../data-app-public.jsx";
import "./example.css";
import { Spectator, MovementMap } from "./Spectator.jsx";
import { TrainingPanels } from "./TrainingPanels.jsx";

const CHECKPOINT = 39;
const definitions = {
  roster: "Most recent server evidence for each of the three experiment accounts. Requested actions are commands seen in chat. Deaths count recognized server death messages.",
  history: "One observation per server player-list check. The horizontal axis is check order.",
  events: "Up to 150 recent server events. Chat and model-generated claims are excluded.",
  issues: "Counts from the current agent log segment. Empty output counted here excludes responses already counted under the token limit.",
};
const columns = {
  agents: [
    { key: "agent", label: "Agent" }, { key: "status", label: "Connection" },
    { key: "milestone", label: "Latest advancement" }, { key: "action", label: "Latest requested action" },
    { key: "health", label: "Health / 20" }, { key: "food", label: "Food / 20" }, { key: "deaths", label: "Logged deaths" },
  ],
  errors: [{ key: "category", label: "Issue" }, { key: "count", label: "Count" }],
  diagnostics: [{ key: "category", label: "Issue" }, { key: "count", label: "Count" }],
  latency: [
    { key: "agent", label: "Agent" }, { key: "completed", label: "Complete replies" },
    { key: "incomplete", label: "Errors or incomplete" }, { key: "median_request_s", label: "Median request (s)" },
    { key: "p95_request_s", label: "P95 request (s)" }, { key: "median_queue_s", label: "Median queue (s)" },
    { key: "median_total_s", label: "Median end-to-end (s)" },
  ],
  outcomes: [
    { key: "agent", label: "Agent" }, { key: "attempts", label: "Logged completions" },
    { key: "success", label: "Confirmed success" }, { key: "failed", label: "Explicit failure" },
    { key: "unclassified", label: "Unclassified" }, { key: "rate", label: "Success among classified (%)" },
  ],
  milestones: [
    { key: "milestone", label: "Milestone" }, { key: "gpt", label: "GPT" },
    { key: "gemini", label: "Gemini" }, { key: "claude", label: "Claude" },
  ],
  events: [
    { key: "time", label: "Server time" }, { key: "agent", label: "Agent" },
    { key: "type", label: "Type" }, { key: "event", label: "Event" },
  ],
};

function useTelemetry() {
  const [rows, setRows] = useState(null);
  const [unavailable, setUnavailable] = useState(false);
  useEffect(() => {
    let timer;
    const stop = new AbortController();
    async function refresh() {
      try {
        if (document.hidden) return;
        const response = await fetch("/api/telemetry", { cache: "no-store", signal: stop.signal });
        if (!response.ok) throw new Error("Telemetry endpoint unavailable");
        const data = await response.json();
        if (!stop.signal.aborted) {
          setRows(data);
          setUnavailable(false);
        }
      } catch {
        if (!stop.signal.aborted) setUnavailable(true);
      } finally {
        if (!stop.signal.aborted) timer = window.setTimeout(refresh, 10000);
      }
    }
    refresh();
    return () => {
      stop.abort();
      window.clearTimeout(timer);
    };
  }, []);
  return { rows, unavailable };
}

function EvidenceTable({ id, queryId, title, description, rows, controls, rowKey }) {
  return (
    <DataComponent id={id} queryId={queryId} kind="table" title={title}
      description={description} headerControls={controls} sourceRows={rows} displayRows={rows}>
      {rows.length
        ? <DataTable rows={rows} columns={columns[queryId]} rowKey={rowKey} label={title} />
        : <p className="mc-empty">No matching records.</p>}
    </DataComponent>
  );
}

export function DashboardContent() {
  const { reviewedRows, visible } = useDataApp();
  const { rows, unavailable } = useTelemetry();
  const [agent, setAgent] = useState("All");
  const [eventType, setEventType] = useState("All");
  const data = (id) => rows?.[id] ?? reviewedRows(id);
  const summaryRows = data("summary");
  const current = summaryRows[0] ?? {};
  const agents = data("agents");
  const history = data("history").map((row, index) => ({ ...row, check: index + 1 }));
  const events = data("events").filter(row =>
    (agent === "All" || row.agent === agent) && (eventType === "All" || row.type === eventType));
  const milestones = data("milestones");
  const milestoneRows = [...new Set(milestones.map(row => row.milestone))].map(milestone => {
    const rows = milestones.filter(row => row.milestone === milestone);
    const status = name => rows.find(row => row.agent.startsWith(name))?.confirmed ? "Confirmed" : "—";
    return { milestone, gpt: status("GPT"), gemini: status("Gemini"), claude: status("Claude") };
  });
  const achieved = new Set(milestones.filter(row => row.confirmed).map(row => row.milestone)).size;
  const checkpoint = current.day == null ? null : Math.min(CHECKPOINT, current.day);

  return (
    <article className="mc-monitor">
      {visible("run-overview") && <DataComponent id="run-overview" queryId="summary" kind="custom" variant="card"
        title="Run status" sourceRows={summaryRows} displayRows={summaryRows}
        description="The day is Minecraft’s zero-based day query plus one. Model responses are counted by the active monitor segment.">
        <div className="mc-status" data-reviewed-rows>
          <div><span className="mc-label">Minecraft day</span><strong>{current.day ?? "—"}</strong></div>
          <div><span className="mc-label">Agents online</span><strong>{current.online ?? "—"}<small> / 3</small></strong></div>
          <div><span className="mc-label">Model responses</span><strong>{current.responses ?? "—"}</strong></div>
          <div className="mc-checkpoint">
            <span className="mc-label">Day {CHECKPOINT} checkpoint</span>
            {checkpoint != null && <progress aria-label="Day 39 checkpoint" value={checkpoint} max={CHECKPOINT} />}
            <span>{unavailable ? "Live feed unavailable · last values shown" : !rows ? "Connecting to live feed…" : current.state}{current.checked && ` · ${current.checked} server time`}</span>
            {current.run_id && <span>{current.run_id}{current.keep_inventory && " · Keep Inventory on"}</span>}
          </div>
        </div>
      </DataComponent>}
      {visible("mc-spectator") && <Spectator agents={agents} />}
      {visible("mc-movement") && <MovementMap positions={data("positions")} />}
      <SectionHeader id="mc-health" title="Agents and connection health" />
      <SortableRegion id="mc-monitor-layout" label="Monitoring panels" variant="freeform" spacing="standard" className="mc-grid">
        <SortableItem id="mc-roster" label="Agent status" kind="table">
          <EvidenceTable id="mc-roster" queryId="agents" title="Agent status" description={definitions.roster} rows={agents} rowKey="agent" />
        </SortableItem>
        <SortableItem id="mc-errors" label="OpenRouter issues" kind="table">
          <EvidenceTable id="mc-errors" queryId="errors" title="OpenRouter issues" description={definitions.issues} rows={data("errors")} rowKey="category" />
        </SortableItem>
        <SortableItem id="mc-latency" label="Model response time" kind="table" className="mc-wide">
          <EvidenceTable id="mc-latency" queryId="latency" title="Model response time" rows={data("latency")} rowKey="agent"
            description="Timing uses complete decision replies across the run. Request time includes OpenRouter and network time. Queue time includes waits for the agent’s slot and any shared budget recovery. End-to-end time also includes retry delays." />
        </SortableItem>
        <SortableItem id="mc-connections" label="Agents online by check" kind="chart" className="mc-wide">
          <EvidenceChart id="mc-connections" queryId="history" title="Agents online by check"
            description={definitions.history} rows={history} sourceRows={history} height={210}
            spec={{ type: "line", x: "check", y: "online", yLabel: "Agents online", startAtZero: true }} />
        </SortableItem>
        <SortableItem id="mc-tasks" label="Action outcomes" kind="table" className="mc-wide">
          <EvidenceTable id="mc-tasks" queryId="outcomes" title="Action outcomes" rows={data("outcomes")} rowKey="agent"
            description="Explicit successes ÷ (explicit successes + explicit failures). Unclassified outputs, read-only commands and actions without a returned result are excluded from the rate. Recording began with spectator telemetry." />
        </SortableItem>
        <SortableItem id="mc-milestones" label="Survival milestones" kind="table" className="mc-wide">
          <DataComponent id="mc-milestones" queryId="milestones" kind="table" title="Survival milestones"
            description="A dash means no matching advancement has been recorded for that agent."
            sourceRows={milestones} displayRows={milestoneRows}>
            <p className="mc-empty"><strong>{achieved} of {milestoneRows.length} team milestones confirmed.</strong> The open-ended survival goal has no predefined success criterion.</p>
            <DataTable label="Survival milestones" rows={milestoneRows} columns={columns.milestones} rowKey="milestone" />
          </DataComponent>
        </SortableItem>
        <SortableItem id="mc-mix" label="Most-used actions" kind="chart" className="mc-wide">
          <EvidenceChart id="mc-mix" queryId="mix" title="Most-used actions"
            description="Up to ten model-selected action types by total recorded calls. Counts include unclassified outcomes."
            rows={data("mix")} sourceRows={data("mix")} height={275}
            spec={{ type: "bar", x: "action", y: "count", series: "agent", showLegend: true, startAtZero: true }} />
        </SortableItem>
        <SortableItem id="mc-diagnostics" label="Gameplay diagnostics" kind="table" className="mc-wide">
          <EvidenceTable id="mc-diagnostics" queryId="diagnostics" title="Gameplay diagnostics"
            rows={data("diagnostics")} rowKey="category" description="Known navigation errors and action shutdowns in the current agent log segment." />
        </SortableItem>
        <SortableItem id="mc-events" label="Recent activity" kind="table" className="mc-wide">
          <EvidenceTable id="mc-events" queryId="events" title="Recent activity" description={definitions.events}
            rows={events} rowKey="event_id"
            controls={<div className="mc-controls">
              <label>Agent <select aria-label="Agent" value={agent} onChange={event => setAgent(event.target.value)}>
                <option value="All">All agents</option>
                {agents.map(row => <option key={row.agent}>{row.agent}</option>)}
              </select></label>
              <label>Event <select aria-label="Event" value={eventType} onChange={event => setEventType(event.target.value)}>
                <option value="All">All events</option><option>Advancement</option><option>Connection</option><option>Death</option>
              </select></label>
            </div>} />
        </SortableItem>
      </SortableRegion>
      <TrainingPanels data={data} />
    </article>
  );
}
