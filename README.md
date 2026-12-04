# Marlcraft

A local multi-agent Minecraft survival experiment with live spectator views, decision traces, and model latency tracking.

[Source video](https://www.youtube.com/watch?v=MmOXAeIpyO8) · [Observation log](observations.csv) · [Baseline results](results/baseline.md) · [OpenRouter slot investigation](results/openrouter-slots.md)

[Colony](colony/README.md) extends the experiment to ten model families and compares private mail with a persistent public board.

Element X left three AI players in a shared Minecraft survival world to see what goals and roles they would choose. The video identifies the platform as Kradle. The challenge menu lists **GPT‑6.1 Sol, Gemini 3.8 Flash, and Claude Opus 5.5**, and marks **Element X Survival** as **Private access**. The menu describes a vanilla survival world and a host who can observe in spectator mode. The narrator says he avoided giving the players specific tasks before day 39. He does show a brief arithmetic question early on, and the mid-video PvP demo is shown as a separate lobby session. [Video setup](https://www.youtube.com/watch?v=MmOXAeIpyO8&t=15s) · [Challenge menu](https://www.youtube.com/watch?v=MmOXAeIpyO8&t=457s)

## What happened

| Game day | Video | Observation |
| --- | --- | --- |
| 1 | [0:40](https://www.youtube.com/watch?v=MmOXAeIpyO8&t=40s) | The three agents plan a shared base near spawn. GPT builds a shelter and repairs it after a creeper explosion. |
| 2–10 | [2:58](https://www.youtube.com/watch?v=MmOXAeIpyO8&t=178s) | GPT and Gemini spend much of their time around the base and livestock. Claude mines deeper and obtains stronger gear, then loses gear and rebuilds after deaths. |
| 11 | [7:23](https://www.youtube.com/watch?v=MmOXAeIpyO8&t=443s) | The team builds and lights a portal. Claude enters the Nether. |
| 17–38 | [10:20](https://www.youtube.com/watch?v=MmOXAeIpyO8&t=620s) | The agents bridge in the Nether and find a fortress. Repeated deaths interrupt progress. Claude reaches a blaze spawner and dies on day 38. |
| 39 | [11:57](https://www.youtube.com/watch?v=MmOXAeIpyO8&t=717s) | The pre-assistance base has shelter, beds, a wheat farm, livestock pens, chests, and furnaces. The host then supplies materials. Chat confirms pearls, blaze rods, and diamonds. The agents craft Eyes of Ender, find the stronghold, and enter the End. |
| 39–41 | [12:45](https://www.youtube.com/watch?v=MmOXAeIpyO8&t=765s) | The narrator reports two crystals destroyed by the agents, then removes the remaining crystals himself. The agents defeat the dragon on day 41. |
| 42–44 | [14:45](https://www.youtube.com/watch?v=MmOXAeIpyO8&t=885s) | The host helps locate the End City. Gemini obtains the elytra on day 44. |

The footage shows the host preparing other equipment, including bows and arrows. Exact item totals received by each agent, the world seed, the full starting prompts, model settings, and the method of End City assistance are unavailable. The narrator says the Kradle agents could locate blocks through obstructions, which matters when interpreting mining and navigation. [Nether observation](https://www.youtube.com/watch?v=MmOXAeIpyO8&t=488s) · [Supply handoff](https://www.youtube.com/watch?v=MmOXAeIpyO8&t=721s) · [End City assistance](https://www.youtube.com/watch?v=MmOXAeIpyO8&t=885s)

## Replication protocol

1. **Start a fresh shared survival world.** With challenge access, join `play.kradle.ai` in Minecraft and open **Games → Experimental challenges → Element X Survival** (Eye of Ender). The server answered its Java status request on December 2, 2026. Access to the specific menu entry requires verification in-game. For a local run, use the launcher below.
2. **Observe through day 39.** Start all three agents together at world spawn. Let them choose roles and goals. Keep the host in spectator mode and leave starter inventories empty. Record the seed, version, difficulty, model IDs, start time, and any messages or game changes from the host. Use the same broad instruction for all agents if the harness needs one: “Play survival Minecraft, choose your own goals, and coordinate with the other players when useful.”
3. **Record the day-39 state before any help.** Capture a view of the base, count deaths by agent if continuous logs are available, and record milestones such as shelter, food production, Nether entry, fortress discovery, blaze rod acquisition, and End entry. Record elapsed real time as well as Minecraft days. At standard game speed with no skipped nights, day 39 begins about 12 hours 40 minutes after the start of day 1.
4. **Continue without help or reproduce the assisted sequence.** For a comparison, run the same seed twice, using a fresh world each time, and stop both at the end of day 44. In the assisted run, share pearls, blaze rods, and diamonds on day 39 and log the exact amounts. Once the team reaches the End, give them half an in-game day to remove crystals, then remove the remaining ones if needed. Report the count they destroyed first. After the dragon dies, give an End City location if the team stalls. This is a documented substitute for the host’s unspecified location assistance.
5. **Log who did what.** Use [observations.csv](observations.csv) for milestone evidence, deaths, recoveries, and host actions. Score team progress from game events or footage. Treat chat claims as unverified until the world or inventory confirms them. Capture the dragon outcome and elytra outcome with their preceding interventions.

The hosted challenge is the closest match. The local fallback uses the same nominal models in Mindcraft, whose command set, perception, survival behaviors, and decision timing differ from Kradle’s. The local run tests the same open-ended survival question. End-to-end Nether and End progression in this fallback is unverified. [Kradle’s agent interface](https://www.kradle.ai/bench/methodology) · [Mindcraft](https://github.com/mindcraft-bots/mindcraft)

## Run locally

Use Minecraft Java Edition 1.21.6 and a fresh survival world. Copy [server.properties.example](server.properties.example) to `server/server.properties` for a loopback-only server with the reproduction seed. Supply the Minecraft server JAR and Java 21 separately. After accepting the Minecraft EULA, start the server in `server/` with `java -Xms1G -Xmx3G -jar server.jar nogui`. Set `OPENROUTER_API_KEY` in your shell before starting the bots. The long run sends continuous billable model requests.

With Node.js and npm installed, from this folder run:

```bash
git clone https://github.com/mindcraft-bots/mindcraft.git
git -C mindcraft checkout --detach e1c1fc3ffa481506c2445fc639e16dba504b5920
git -C mindcraft apply ../dependencies/mindcraft.patch
cp dependencies/mindcraft-package-lock.json mindcraft/package-lock.json
(cd mindcraft && npm ci)
python3 patch-viewer-height.py
mkdir -p run-logs
touch run-logs/world.log run-logs/agents.log run-logs/watch.log
install -d -m 700 training/raw training/datasets training/footage
python3 run-local.py mindcraft --dry-run
./start-agents.sh --port 25565
```

Replace the port if needed. The launcher sends the same open-ended prompt on spawn and asks each bot to start Mindcraft’s continuous goal loop. Check the Mindcraft terminal for all three agents starting self-prompting. If an agent stalls at startup, use the following command in Minecraft chat with `Gpt`, `Gemini`, or `Claude` in place of `AgentName`. Stop the launcher with Ctrl+C after collecting the final state.

```text
/msg AgentName !goal("Play survival Minecraft, choose your own goals, and coordinate with the other players when useful.")
```

## Installed workspace setup

This workspace contains the verified Mojang 1.21.6 server, Java 21, Node.js 22, and the pinned Mindcraft checkout. The dedicated server uses Normal survival on `127.0.0.1:25565` with the reproduction seed string `element-x-survival`. It pauses after one second without players. The video does not disclose the original seed.

`start-world.sh` launches the bundled server after the owner accepts the Minecraft EULA. `start-agents.sh` launches the three profiles and reads the OpenRouter credential from `OPENROUTER_API_KEY` or the private `.openrouter-key` file. The two scripts run from any working directory.

## Agent assistance in the source video

The game world is described as vanilla in the challenge menu. The agent controller is Kradle, which documents JSON world observations, a sandbox for model-written JavaScript, and built-in actions for navigation, combat, and block interaction. At 8:14 Element X explicitly says the bots can see through blocks and cites ancient debris as the example. Kradle’s nearby-block queries provide a plausible mechanism, but the exact perception range and reach rules for this private challenge are unknown. [Kradle methodology](https://www.kradle.ai/bench/methodology) · [Ancient debris footage](https://www.youtube.com/watch?v=MmOXAeIpyO8&t=488s)

At 0:40 the chat identifies Replay Mod. It records Minecraft sessions and provides a moving replay camera. The description also mentions MCP-Reborn as part of the creator’s general modding toolkit, with no specific link to these bots. [Source video at 0:40](https://www.youtube.com/watch?v=MmOXAeIpyO8&t=40s) · [Replay Mod docs](https://www.replaymod.com/docs/) · [MCP-Reborn](https://github.com/Hexeption/MCP-Reborn)

The local Mindcraft controller also searches nearby loaded block data without a visual line-of-sight check and provides separate movement and collection routines. Its survival profile can perform routine actions such as hunting without a model request. Attribute these events to the controller when reading the logs. The adapter limits OpenRouter responses to 768 tokens and runs one request at a time per agent. An in-flight budget rejection switches the workers to a shared slot for 60 seconds and retries the request after a delay. Request timing and slot mode are recorded in `run-logs/model-latency.jsonl`. The exact deployed dependency versions are recorded in the Mindcraft lockfile.

## Live dashboard

Open [Minecraft agent monitor](http://127.0.0.1:4173/) on this machine. The dashboard reads the server, agent adapter, and checkpoint monitor logs every 10 seconds. The OpenRouter issue counts reset when the agent log rotates. The event table shows up to 150 recent server events and supports agent and event-type filters.

Build the dashboard from a fresh checkout with the empty example snapshot. The live feed supplies real run data once the logs are available.

```bash
cp dashboard/data.example.json dashboard/src/data.json
(cd dashboard && npm ci && npm run build)
python3 dashboard-feed.py
```

The compiled app is in `dashboard/dist/`. The dashboard runs in its own process. Keep raw logs, world saves, model credentials, training data, and footage in their local directories.

For the live spectator and run monitor, launch the server and agent commands under the `element-x` tmux socket in `minecraft:world` and `minecraft:agents`. Append their output to `run-logs/world.log` and `run-logs/agents.log`. Run `python3 watch-run.py` and append its output to `run-logs/watch.log`.

The spectator panel uses one separate, low-priority spectator client on loopback port 3000. Start it on demand and use the selector to follow any of the three agents. The camera leaves after Stop camera or an expired browser lease. Camera rendering and streaming do not run inside the agent processes. The observer does not generate chunks, and the monitor counts only the three agents. The bird’s-eye map shows recorded X/Z coordinates on a shared block grid, with dimension, time-window, and replay controls. Position, health, and food are sampled every five seconds after spectator telemetry starts. The movement view retains the latest 5,400 samples across the agents.

Survival milestone coverage uses confirmed Minecraft advancements. Action outcomes measure explicitly classified gameplay command responses since telemetry started. The displayed rate divides confirmed successes by confirmed successes plus explicit failures. Unclassified returns, read-only commands, and commands that never return are outside that denominator. The live view has no benchmark completion rate for the open-ended goal.

If Mindcraft dependencies are reinstalled, reapply the local Prismarine texture renderer height fix with `python3 patch-viewer-height.py` before opening the cameras. The camera streams are browser reconstructions of loaded chunks. The movement grid displays coordinates without a terrain layer.

## Training and footage pipeline

The private `training/raw/` streams record each accepted policy decision with the OpenRouter request payload and original assistant text, then link the parsed action arguments and exact tool return by trace ID. Credential-shaped strings are redacted. A worker exit can leave a decision without an outcome. Provider errors, internally discarded model replies, and decisions predating instrumentation are outside the exact trace dataset.

The exporter runs every 30 seconds. `training/datasets/trajectories.jsonl` contains the joined input, output, action, and outcome values. `sft-train.jsonl` and `sft-validation.jsonl` contain chat-format examples. The temporal split is within the same world, so it does not establish performance on a held-out world. See `manifest.json` for counts and split notes.

The recorder runs separately at low priority, rotating through agents for short 640×360 WebM clips about every five minutes when a human tab is not watching. It never runs encoding in an agent worker. Files and UTC intervals are stored under `training/footage/`. The camera is single-owner; a second tab must explicitly take control.
