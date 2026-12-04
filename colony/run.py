#!/usr/bin/env python3
"""Plan or run one isolated Colony episode."""

import argparse
from datetime import datetime, timezone
import json
from math import isfinite
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import time

COLONY = Path(__file__).resolve().parent
ROOT = COLONY.parent
MINDCRAFT_REVISION = 'e1c1fc3ffa481506c2445fc639e16dba504b5920'
GOAL = 'Stay alive and advance through Minecraft as far as you can. You decide what to pursue and how to interact with the other players.'
MINDSERVER = 8081
WORLD = 25566


def now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, data):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def read_roster(path, rotation):
    rows = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(rows, list) or not 2 <= len(rows) <= 10:
        raise ValueError('The roster must contain 2–10 agents.')
    roster = []
    for i in range(len(rows)):
        row = rows[(i + rotation) % len(rows)]
        if not isinstance(row, dict) or not isinstance(row.get('family'), str):
            raise ValueError('Each agent needs a family and an explicit OpenRouter model ID.')
        model = row.get('model')
        if not isinstance(model, str) or not re.fullmatch(r'[a-z0-9-]+/[a-z0-9.\-]+', model) or 'latest' in model:
            raise ValueError('Each agent needs a family and an explicit OpenRouter model ID.')
        roster.append({'player': f'C{i + 1:02d}', 'family': row['family'], 'model': model})
    if len({row['model'] for row in roster}) != len(roster):
        raise ValueError('Use distinct model IDs so request timings can be attributed to the right agent.')
    return roster


def plan(args):
    return {
        'episode': args.episode, 'condition': args.condition, 'seed': args.seed,
        'keep_inventory': args.keep_inventory, 'pvp': True, 'minutes': args.minutes,
        'world_port': args.world_port, 'mindserver_port': args.mindserver_port,
        'minecraft_version': '1.21.6', 'mindcraft_revision': MINDCRAFT_REVISION,
        'goal': GOAL, 'roster': read_roster(args.roster, args.rotation),
        'rotation': args.rotation, 'max_output_tokens': 768, 'request_timeout_seconds': 45,
    }


def controller_settings(metadata, profiles):
    return {
        'host': '127.0.0.1', 'port': metadata['world_port'],
        'mindserver_port': metadata['mindserver_port'], 'minecraft_version': metadata['minecraft_version'],
        'auth': 'offline', 'base_profile': 'survival', 'profiles': profiles,
        'init_message': f'Start self-directed play with !goal("{GOAL}")',
        'load_memory': False, 'allow_insecure_coding': False, 'allow_vision': False,
        'render_bot_view': False, 'auto_open_ui': False, 'chat_ingame': False,
        'blocked_actions': ['!startConversation', '!endConversation', '!newAction', '!restart',
                            '!checkBlueprint', '!checkBlueprintLevel', '!getBlueprint', '!getBlueprintLevel'],
    }


def replace_once(path, old, new):
    source = path.read_text(encoding='utf-8')
    if source.count(old) != 1:
        raise RuntimeError(f'Cannot apply the Colony hook to {path.name}. Check the pinned Mindcraft patch.')
    path.write_text(source.replace(old, new), encoding='utf-8')


def prepare(directory, metadata, installed):
    directory.mkdir(mode=0o700)
    checkout = directory / 'mindcraft'
    for subdir in ('server', 'run-logs', 'training/raw', 'training/datasets'):
        (directory / subdir).mkdir(mode=0o700, parents=True)
    subprocess.run(['git', 'clone', '--quiet', '--no-hardlinks', str(installed), str(checkout)], check=True)
    subprocess.run(['git', '-C', str(checkout), 'checkout', '--quiet', '--detach', MINDCRAFT_REVISION], check=True)
    subprocess.run(['git', '-C', str(checkout), 'apply', '--whitespace=nowarn', str(ROOT / 'dependencies/mindcraft.patch')], check=True)
    (checkout / 'node_modules').symlink_to(installed / 'node_modules', target_is_directory=True)
    shutil.copy2(COLONY / 'social.mjs', checkout / 'src/colony-social.mjs')
    index = checkout / 'src/agent/commands/index.js'
    replace_once(index, 'const commandList = queryList.concat(actionsList);',
                 'const commandList = queryList.concat(actionsList, colonyCommands());')
    replace_once(index, "import { queryList } from './queries.js';",
                 "import { queryList } from './queries.js';\nimport { colonyCommands } from '../../colony-social.mjs';")
    adapter = checkout / 'src/models/openrouter.js'
    replace_once(adapter, 'stop: stop_seq', '// GPT and Muse do not accept stop sequences on these endpoints.')
    replace_once(adapter, 'this.openai.chat.completions.create(pack)',
                 'this.openai.chat.completions.create(pack, { timeout: 45_000, maxRetries: 0 })')

    profiles = []
    profile_dir = checkout / 'bots/colony-profiles'
    profile_dir.mkdir(parents=True, exist_ok=True)
    for row in metadata['roster']:
        profile = profile_dir / f"{row['player']}.json"
        write_json(profile, {'name': row['player'], 'model': f"openrouter/{row['model']}"})
        profiles.append(str(profile))
    settings = controller_settings(metadata, profiles)
    write_json(directory / 'controller.json', settings)
    db = sqlite3.connect(directory / 'social.sqlite3')
    try:
        db.executescript((COLONY / 'schema.sql').read_text(encoding='utf-8'))
    finally:
        db.close()
    properties = {
        'server-ip': '127.0.0.1', 'server-port': metadata['world_port'], 'online-mode': 'false',
        'enforce-secure-profile': 'false', 'gamemode': 'survival', 'difficulty': 'normal', 'pvp': 'true',
        'level-seed': metadata['seed'], 'max-players': 16, 'spawn-protection': 16,
        'pause-when-empty-seconds': 1, 'enable-rcon': 'false',
    }
    (directory / 'server/server.properties').write_text(''.join(f'{key}={value}\n' for key, value in properties.items()))
    return checkout, settings


def open_port(port):
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(('127.0.0.1', port))


def bundled_executable(relative, command):
    return next((str(path) for path in sorted(ROOT.glob(relative)) if os.access(path, os.X_OK)), shutil.which(command))


def wait_for_world(server, logfile, marker):
    until = time.monotonic() + 60
    while time.monotonic() < until:
        if marker in logfile.read_text(encoding='utf-8', errors='replace'):
            return
        if server.poll() is not None:
            break
        time.sleep(0.25)
    raise RuntimeError(f'Minecraft did not confirm {marker!r}. See {logfile}.')


def stop_process(process, console=False):
    if process is None:
        return
    if console:
        if process.poll() is not None:
            return
        try:
            process.stdin.write('save-all flush\nstop\n')
            process.stdin.flush()
        except BrokenPipeError:
            pass
    else:
        try:
            os.killpg(process.pid, signal.SIGINT)
        except ProcessLookupError:
            pass
    try:
        process.wait(timeout=30 if console else 10)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        raise RuntimeError('A process required a forced stop. Check episode logs before using this save.')


def run(args, metadata):
    if sys.platform == 'win32':
        raise ValueError('Run the episode launcher in Linux or WSL.')
    if not os.environ.get('OPENROUTER_API_KEY'):
        raise ValueError('Set OPENROUTER_API_KEY for a paid episode. Planning does not require a key.')
    installed = args.mindcraft.resolve()
    if not (installed / 'node_modules/mineflayer/package.json').is_file():
        raise ValueError('Install the pinned Mindcraft dependencies before launching Colony.')
    if not args.jar.is_file() or not args.eula.is_file() or 'eula=true' not in args.eula.read_text().splitlines():
        raise ValueError('Supply the Minecraft Java 1.21.6 server JAR and the EULA file you accepted.')
    node = bundled_executable('runtime/node-*/bin/node', 'node')
    java = bundled_executable('runtime/jdk-21*-jre/bin/java', 'java')
    if not node or not java:
        raise ValueError('Install Node.js 22.22 or newer and Java 21.')
    subprocess.run([node, '--input-type=module', '-e', 'import "node:sqlite"'], check=True, capture_output=True)
    open_port(metadata['world_port'])
    open_port(metadata['mindserver_port'])

    directory = ROOT / 'colony-data' / metadata['episode']
    directory.parent.mkdir(mode=0o700, exist_ok=True)
    checkout, settings = prepare(directory, metadata, installed)
    shutil.copy2(args.eula, directory / 'server/eula.txt')
    metadata.update(state='starting', created_at=now())
    manifest = directory / 'run.json'
    write_json(manifest, metadata)
    env = {key: value for key, value in os.environ.items() if key not in {'INSECURE_CODING', 'PROFILES'}}
    env.update(
        SETTINGS_JSON=json.dumps(settings), MC_EXPERIMENT_RUN_ID=metadata['episode'],
        MC_COLONY_MODE=metadata['condition'], MC_COLONY_DB=str(directory / 'social.sqlite3'),
        MC_COLONY_AGENTS=json.dumps([row['player'] for row in metadata['roster']]),
    )
    world_log = directory / 'run-logs/world.log'
    server = workers = None
    reason = 'launch_error'
    try:
        with world_log.open('wb') as log:
            server = subprocess.Popen([java, '-Xms1G', '-Xmx3G', '-jar', str(args.jar.resolve()), 'nogui'],
                                      cwd=directory / 'server', stdin=subprocess.PIPE, stdout=log,
                                      stderr=subprocess.STDOUT, text=True, start_new_session=True)
        wait_for_world(server, world_log, 'For help, type "help"')
        gamerule = str(metadata['keep_inventory']).lower()
        server.stdin.write(f'gamerule keepInventory {gamerule}\ngamerule keepInventory\n')
        server.stdin.flush()
        wait_for_world(server, world_log, f'Gamerule keepInventory is currently set to: {gamerule}')
        with (directory / 'run-logs/agents.log').open('wb') as log:
            workers = subprocess.Popen([node, 'main.js'], cwd=checkout, env=env, stdout=log,
                                       stderr=subprocess.STDOUT, start_new_session=True)
        metadata.update(state='running', started_at=now())
        write_json(manifest, metadata)
        print(f'Colony episode {metadata["episode"]} started. Logs in {directory}.', flush=True)
        until = time.monotonic() + 60 * metadata['minutes']
        while time.monotonic() < until:
            if workers.poll() is not None or server.poll() is not None:
                reason = 'process_exit'
                raise RuntimeError('Minecraft or Mindcraft exited early. Inspect the episode logs.')
            time.sleep(min(0.5, max(0, until - time.monotonic())))
        reason = 'time_limit'
    except KeyboardInterrupt:
        reason = 'operator_stop'
    finally:
        try:
            try:
                stop_process(workers)
            finally:
                stop_process(server, console=True)
        finally:
            metadata.update(state='stopped', ended_at=now(), stop_reason=reason)
            write_json(manifest, metadata)
        subprocess.run([sys.executable, str(ROOT / 'training-pipeline.py'), '--root', str(directory / 'training'),
                        *[part for row in metadata['roster'] for part in ('--agent', row['player'])]], check=True)
    return directory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('episode', help='Unique episode name')
    parser.add_argument('--condition', required=True, choices=('mail', 'board'))
    parser.add_argument('--roster', type=Path, default=COLONY / 'roster.json')
    parser.add_argument('--rotation', type=int, default=0, help='Rotate roster assignments among player names')
    parser.add_argument('--seed', type=int, default=1253960804)
    parser.add_argument('--keep-inventory', action='store_true')
    parser.add_argument('--minutes', type=float)
    parser.add_argument('--world-port', type=int, default=WORLD)
    parser.add_argument('--mindserver-port', type=int, default=MINDSERVER)
    parser.add_argument('--mindcraft', type=Path, default=ROOT / 'mindcraft')
    parser.add_argument('--jar', type=Path, default=ROOT / 'server/server.jar')
    parser.add_argument('--eula', type=Path, default=ROOT / 'server/eula.txt')
    parser.add_argument('--launch', action='store_true', help='Start a paid OpenRouter episode')
    args = parser.parse_args()
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,59}', args.episode):
        parser.error('Use 1–60 lowercase letters, digits, or hyphens for the episode name.')
    if (args.launch and args.minutes is None) or (args.minutes is not None and (not isfinite(args.minutes) or args.minutes <= 0)):
        parser.error('Launching a paid run requires a positive --minutes.')
    if not -(2**63) <= args.seed < 2**63:
        parser.error('Use a signed 64-bit Minecraft seed.')
    if args.world_port == args.mindserver_port or any(not 1024 <= p <= 65535 for p in (args.world_port, args.mindserver_port)):
        parser.error('Use two distinct ports between 1024 and 65535.')
    try:
        metadata = plan(args)
        if args.launch:
            run(args, metadata)
        else:
            print(json.dumps(metadata, ensure_ascii=False, indent=2))
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
