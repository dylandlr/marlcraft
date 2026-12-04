import React, { useState } from "react";
import { DataComponent, DataTable, EvidenceChart, SectionHeader, SortableItem, SortableRegion } from "../../data-app-public.jsx";

const columns = {
  dataset: [["metric", "Dataset measure"], ["count", "Count"]],
  clips: [["time", "UTC start"], ["agent", "Agent"], ["perspective", "Camera"]],
  decisions: [["time", "UTC"], ["agent", "Agent"], ["source", "Turn from"], ["decision", "Selected reply"],
    ["command", "Command"], ["arguments", "Arguments"], ["result", "Outcome"], ["tool_output", "Tool return"]],
  communications: [["time", "Server time"], ["from", "Sender"], ["to", "Recipient"], ["message", "Message"]],
};

function Table({ id, query, title, description, rows, rowKey, filters, onRowSelect }) {
  return <DataComponent id={id} queryId={query} title={title} description={description}
    kind="table" sourceRows={rows} displayRows={rows} headerControls={filters}>
    {rows.length ? <DataTable label={title} rows={rows} rowKey={rowKey}
      columns={columns[query].map(([key, label]) => ({ key, label }))}
      onRowSelect={onRowSelect} rowActionLabel={onRowSelect ? row => "Play " + row.agent + " clip" : undefined} />
      : <p>No records captured yet.</p>}
  </DataComponent>;
}

export function TrainingPanels({ data }) {
  const [agent, setAgent] = useState("All");
  const [clip, setClip] = useState(null);
  const names = data("agents").map(row => row.agent);
  const decisions = data("decisions").filter(row => agent === "All" || row.agent === agent);
  const mix = data("mix");
  const favorites = names.map(name => {
    const first = mix.filter(row => row.agent === name && row.count > 0).sort((a, b) => b.count - a.count)[0];
    return { agent: name, command: first?.action ?? "—", count: first?.count ?? null };
  });
  return <>
    <SectionHeader id="mc-dataset-section" title="Decisions and training data" />
    <SortableRegion id="mc-training-panels" label="Decisions and training data" variant="freeform" spacing="standard" className="mc-grid">
      <SortableItem id="mc-dataset-counts" label="Dataset counts" kind="table">
        <Table id="mc-dataset-counts" query="dataset" title="Dataset counts" rows={data("dataset")} rowKey="metric"
          description="Updated every 30 seconds. The newest 15-minute block is reserved for validation once an earlier block exists." />
      </SortableItem>
      <SortableItem id="mc-favorites" label="Favorite recorded actions" kind="table">
        <DataComponent id="mc-favorites" queryId="mix" kind="table" title="Favorite recorded actions"
          description="The most frequently executed action for each agent among the displayed action types."
          sourceRows={mix} displayRows={favorites}>
          <DataTable label="Favorite recorded actions" rows={favorites} rowKey="agent"
            columns={[{ key: "agent", label: "Agent" }, { key: "command", label: "Action" }, { key: "count", label: "Calls" }]} />
        </DataComponent>
      </SortableItem>
      <SortableItem id="mc-direct-decisions" label="Direct agent decisions" kind="table" className="mc-wide">
        <Table id="mc-direct-decisions" query="decisions" title="Direct agent decisions" rows={decisions} rowKey="id"
          description="Recent paired model replies, commands and tool returns. Display text is shortened. The local trajectory JSONL retains full values."
          filters={<div className="mc-controls"><label>Agent <select aria-label="Decision agent" value={agent} onChange={event => setAgent(event.target.value)}>
            <option value="All">All agents</option>{names.map(name => <option key={name}>{name}</option>)}
          </select></label></div>} />
      </SortableItem>
      <SortableItem id="mc-message-flow" label="Direct messages by recipient" kind="chart" className="mc-wide">
        <EvidenceChart id="mc-message-flow" queryId="communication_mix" title="Direct messages by recipient"
          description="Inter-agent messages marked To in the Minecraft server log. Includes messages with commands."
          rows={data("communication_mix")} sourceRows={data("communication_mix")} height={260}
          spec={{ type: "bar", x: "recipient", y: "count", series: "sender", showLegend: true, startAtZero: true }} />
      </SortableItem>
      <SortableItem id="mc-communications" label="Inter-agent communication" kind="table" className="mc-wide">
        <Table id="mc-communications" query="communications" title="Inter-agent communication"
          description="Up to 120 recent directed messages from the server log. Text is shortened for display."
          rows={data("communications")} rowKey="event_id" />
      </SortableItem>
      <SortableItem id="mc-clips" label="Recorded footage" kind="table" className="mc-wide">
        <Table id="mc-clips" query="clips" title="Recorded footage" rows={data("clips")} rowKey="media"
          description="The low-priority recorder rotates agents when no dashboard tab is using the spectator."
          onRowSelect={row => setClip(row)} />
        {clip && <video className="mc-camera" key={clip.media} controls preload="metadata"
          src={`/footage/${clip.media}`} aria-label={`Recorded footage of ${clip.agent}`} />}
      </SortableItem>
    </SortableRegion>
  </>;
}
