#!/usr/bin/env python3
"""Launch the three observed models in a loopback Minecraft world using Mindcraft."""

import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess

MINDCRAFT_COMMIT = "e1c1fc3ffa481506c2445fc639e16dba504b5920"
MODELS = {
    "Gpt": "openai/gpt-6.1-sol",
    "Gemini": "google/gemini-3.8-flash",
    "Claude": "anthropic/claude-opus-5.5",
}
GOAL = "Play survival Minecraft, choose your own goals, and coordinate with the other players when useful."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mindcraft", type=Path, help="Path to the pinned Mindcraft checkout")
    parser.add_argument("--port", type=int, default=25565, help="Local Minecraft server port")
    parser.add_argument("--dry-run", action="store_true", help="Print settings and profiles without launching")
    parser.add_argument("--resume", action="store_true", help="Restore the agents’ saved memories and goals")
    parser.add_argument("--run-id", default=os.environ.get("MC_EXPERIMENT_RUN_ID", "local-01"),
                        help="Run identifier written into decision and latency logs")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")

    checkout = args.mindcraft.resolve()
    revision = subprocess.run(
        ["git", "-C", str(checkout), "rev-parse", "HEAD"], capture_output=True, text=True
    )
    if revision.returncode or revision.stdout.strip() != MINDCRAFT_COMMIT:
        parser.error(f"Use Mindcraft commit {MINDCRAFT_COMMIT}.")

    profile_dir = checkout / "bots" / "element-x-profiles"
    profiles = {
        profile_dir / f"{name}.json": {"name": name, "model": f"openrouter/{model}"}
        for name, model in MODELS.items()
    }
    settings = {
        "host": "127.0.0.1",
        "port": args.port,
        "auth": "offline",
        "base_profile": "survival",
        "profiles": [str(path) for path in profiles],
        "auto_open_ui": False,
        "render_bot_view": False,
        "allow_insecure_coding": False,
        "load_memory": args.resume,
        "init_message": None if args.resume else (
            'Start continuous self-directed survival now with the command '
            f'!goal("{GOAL}")'
        ),
    }

    if args.dry_run:
        print(json.dumps({"settings": settings, "profiles": list(profiles.values())}, indent=2))
        return

    node = shutil.which("node")
    if not node or not (checkout / "node_modules" / "mineflayer" / "package.json").is_file():
        parser.error("Install Node.js and run npm install in the Mindcraft checkout.")
    if not os.environ.get("OPENROUTER_API_KEY"):
        parser.error("Set OPENROUTER_API_KEY in the launcher environment.")
    try:
        with socket.create_connection(("127.0.0.1", args.port), timeout=3):
            pass
    except OSError as exc:
        parser.error(f"Start your local Minecraft world on port {args.port}: {exc}")

    profile_dir.mkdir(parents=True, exist_ok=True)
    for path, profile in profiles.items():
        path.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")

    os.chdir(checkout)
    env = os.environ.copy()
    env.pop("INSECURE_CODING", None)
    env["MC_EXPERIMENT_RUN_ID"] = args.run_id
    env["SETTINGS_JSON"] = json.dumps(settings)
    os.execve(node, [node, "main.js"], env)


if __name__ == "__main__":
    main()
