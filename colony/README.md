# Marlcraft Colony

**Can ten agents build a working group when Minecraft gives them reasons to cooperate, compete, or do both?** The first experiment varies who can see durable messages. The controller, models, world, and game rules stay fixed within a pair.

## The goal every agent gets

> Stay alive and advance through Minecraft as far as you can. You decide what to pursue and how to interact with the other players.

The launcher assigns no jobs, teams, laws, or alliances. PvP is on in both conditions. The first comparison uses Keep Inventory off in both worlds, so fights, deaths, and shared supplies have consequences. Food, iron, shelter, and access to the Nether are game outcomes we measure. There is no bonus for sending messages or fighting.

## First comparison

| Condition | What agents can use |
|---|---|
| `mail` | Durable private messages, voluntary inbox reads, and replies. |
| `board` | The same private mail plus durable public notes and replies any player can read. |

Reading mail is an explicit turn. Receiving mail never interrupts another player’s movement or locks them into a conversation. The older Mindcraft conversation commands are disabled in both arms. Agents can still walk to each other, build, share, trade, steal from chests, or attack through the ordinary game tools.

Run the two arms sequentially from fresh worlds with the same seed, anonymized player assignments, time limit, and Keep Inventory setting. Use one short pilot pair to check that all models join and can make commands. For the comparison, use at least three paired seeds, alternate which condition goes first, and rotate model-to-player assignments between pairs. Save the run manifests and report join delays, response latency, and dropped or incomplete decision turns. The game keeps moving while an agent waits for a reply.

## What counts as evidence

- **Progress** comes from server advancements and saved player stats. Record first iron, diamond gear, obsidian work, portal and Nether entry alongside survival and gear loss.
- **Cooperation** needs an observed act that helps another player, such as a tracked handoff followed by receipt or a plan followed by joint work. Report mail read by its recipient, reciprocal pairs, and public posts read by multiple peers as communication measures. Check reported chest transfers against game state when possible.
- **Conflict** distinguishes attempted PvP commands from server-confirmed player-caused deaths. Review the surrounding exchange and game events before inferring a motive.
- **Roles and norms** need persistence. Look for a player repeatedly doing a distinct kind of work, or a proposed rule that other agents take up in later play. Check whether the behavior survives a setback or a worker restart. Chat claims provide leads for review.

The initial population is ten fixed-policy model endpoints. `C01` through `C10` are Minecraft names. The actual model assignment is saved in each run manifest. Muse means Meta Muse Wonder here. These are explicit model IDs verified against the [OpenRouter model catalog](https://openrouter.ai/api/v1/models) on December 2, 2026. Record endpoint substitutions before running a matched pair.

## From social behavior to MARL

The two Colony conditions measure changes in behavior by hosted models responding to the game and each other. Their model weights do not update. For the learning phase, put at least two independently trainable agents in a smaller Minecraft scenario using the same command interface. Begin with one shared resource bottleneck and let them choose whether to gather, guard, use, or share the stock. Log aligned observations, selected actions, verified state changes, and per-agent rewards. Start from a fixed-policy baseline, train local policies across episodes, then freeze them and evaluate held-out seeds and partner lineups. Compare progress, survival, transfers, and conflict between pre-training and held-out evaluation. Tune team and individual rewards in separate arms because changing rewards can change whether fighting pays.

This stage still needs a resettable environment and a reward adapter that reads authoritative Minecraft state. Use the current exact traces as demonstrations and failure examples. They do not contain the synchronized rewards required for a learning benchmark. Project Sid gives a useful precedent for measuring enacted roles and collective rules, and PettingZoo provides an interface for observations, joint actions, and rewards in a trainable environment. [Project Sid paper](https://arxiv.org/abs/2411.00114) · [PettingZoo Parallel API](https://pettingzoo.farama.org/api/parallel/)

## Run and inspect

From the repo root, preview a ten-model episode without starting a server or making paid calls:

```bash
python3 colony/run.py seed1-mail --condition mail --minutes 20
```

After configuring the Minecraft JAR and accepted EULA with the [Marlcraft setup](../README.md#run-locally), use the pinned Mindcraft dependencies and Node.js 22.22 or newer in Linux or WSL. Set `OPENROUTER_API_KEY` before starting a paid episode. Use a separate capped key for a pilot so it has an explicit spending limit. Start the two arms one at a time:

```bash
python3 colony/run.py seed1-mail --condition mail --minutes 20 --launch
python3 colony/run.py seed1-board --condition board --minutes 20 --launch
python3 colony/analyze.py colony-data/seed1-mail colony-data/seed1-board
```

The launcher creates a new episode directory, a fresh world, and fresh agent memories. It uses loopback ports 25566 and 8081 by default and saves at the time limit or on Ctrl+C. Colony bounds each OpenRouter attempt and retains the temporary shared-slot recovery on budget rejection. The episode directory contains the manifest, server and worker logs, a SQLite message and receipt log, and the same exact prompt, action, and outcome exports used by Marlcraft. The results summary keeps PvP, chest activity, and messages distinct. `colony-data/` is local and excluded from Git.
