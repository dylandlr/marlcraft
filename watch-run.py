#!/usr/bin/env python3
"""Preserve the unassisted Minecraft run at day 39 or on an agent blocker."""
from pathlib import Path
import re
import subprocess
import time

ROOT = Path(__file__).resolve().parent
WORLD = ROOT / "run-logs" / "world.log"
AGENTS = ROOT / "run-logs" / "agents.log"
TMUX = ("tmux", "-L", "element-x")


def console(window, command):
    subprocess.run([*TMUX, "send-keys", "-t", f"minecraft:{window}", command, "Enter"], check=True)


def observe(log, command, pattern):
    with log.open() as stream:
        stream.seek(0, 2)
        console("world", command)
        for _ in range(20):
            for line in stream:
                match = re.search(pattern, line)
                if match:
                    return match[1]
            time.sleep(0.25)
    return None


def stop(reason):
    print(reason, flush=True)
    subprocess.run([*TMUX, "send-keys", "-t", "minecraft:agents", "C-c"], check=False)
    console("world", "kick DashboardCam")
    console("world", "save-all")


def main():
    responses = 0
    insufficient = 0
    last_response = time.monotonic()
    with AGENTS.open() as log:
        while True:
            for line in log:
                if " full response to " in line and "My brain disconnected" not in line:
                    responses += 1
                    last_response = time.monotonic()
                if "OpenRouter response failed: 402 openrouter_credits" in line:
                    insufficient += 1
            day = observe(WORLD, "time query day", r"The time is (\d+)")
            day = int(day) if day is not None else None
            names = observe(WORLD, "list", r"There are \d+ of a max of \d+ players online: ?(.*)")
            players = len({"Gpt", "Gemini", "Claude"} & set(names.split(", "))) if names is not None else None
            label = str(day + 1) if day is not None else "unknown"
            print(f"Day {label} · {players} players online · {responses} model responses · {insufficient} credit rejections", flush=True)
            if day is not None and day >= 38:
                stop("Paused and saved at the day 39 intervention checkpoint.")
                return
            if insufficient >= 3 or time.monotonic() - last_response >= 480:
                stop("Paused and saved because model requests stopped making progress.")
                return
            time.sleep(30)


if __name__ == "__main__":
    main()
