"""Read-only loopback dashboard for the local Minecraft experiment."""
import argparse
from collections import Counter, defaultdict, deque
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from math import ceil
from pathlib import Path
import re
import shutil
import socket
from statistics import median
import subprocess
from threading import Lock
import time

ROOT = Path(__file__).resolve().parent
LOGS = ROOT / 'run-logs'
MODELS = {'Gpt': 'GPT‑6.1 Sol', 'Gemini': 'Gemini 3.8 Flash', 'Claude': 'Claude Opus 5.5'}
REQUEST_MODELS = {'openai/gpt-6.1-sol': 'Gpt', 'google/gemini-3.8-flash': 'Gemini',
                  'anthropic/claude-opus-5.5': 'Claude'}
WORLD = re.compile(r'^\[(\d\d:\d\d:\d\d)\] \[Server thread/INFO\]: (.*)$')
PLAYER_LIST = re.compile(r'There are (\d+) of a max of \d+ players online: ?(.*)')
ADVANCEMENT = re.compile(r'has (?:made the advancement|reached the goal|completed the challenge) \[([^]]+)\]')
DEATH = re.compile(r'^(?:drowned|died|was (?:slain|shot|killed|blown up|pummeled|fireballed|pricked|impaled|doomed to fall)|fell|hit the ground|blew up|burned|went up in flames|tried to swim|starved|suffocated|withered|froze|walked into|discovered the floor)')
MILESTONES = (
    ('Mine stone', 'Stone Age'), ('Make a stone pickaxe', 'Getting an Upgrade'),
    ('Obtain an iron ingot', 'Acquire Hardware'), ('Make an iron pickaxe', "Isn't It Iron Pick"),
    ('Equip iron armor', 'Suit Up'), ('Enter the Nether', 'We Need to Go Deeper'),
    ('Find a stronghold', 'Eye Spy'), ('Enter the End', 'The End?'),
    ('Defeat the Ender Dragon', 'Free the End'), ('Obtain elytra', "Sky's the Limit"),
)
DIAGNOSTICS = (
    ('Navigation interrupted', 'Error: PathStopped:'),
    ('Navigation timed out', 'Error: Timeout: Took to long to decide path'),
    ('Action could not stop', 'Code execution refused stop after 10 seconds. Killing process.'),
    ('Stuck movement cancelled', 'Unstuck movement cancelled:'),
    ('Worker shutdowns', 'Agent shutdown:'),
)
MONITOR = re.compile(r'Day (\d+) · (\d+) players online · (\d+) model responses · (\d+) credit rejections')


def read(name):
    return (LOGS / name).read_text(encoding='utf-8', errors='replace').splitlines()


def recorded_activity():
    positions = deque(maxlen=5400)
    totals = Counter()
    command_counts = Counter()
    latest = {}
    source = LOGS / 'agent-telemetry.jsonl'
    if source.is_file():
        with source.open(encoding='utf-8') as rows:
            for line in rows:
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                agent = MODELS.get(row.get('agent'))
                if not agent:
                    continue
                row['agent'] = agent
                if row['kind'] == 'position':
                    positions.append(row)
                    latest[agent] = row
                elif row['kind'] == 'action':
                    totals[agent, row['result']] += 1
                    command_counts[agent, row['action']] += 1
    outcomes = []
    for agent in MODELS.values():
        success = totals[agent, 'Confirmed success']
        failure = totals[agent, 'Failed']
        other = totals[agent, 'Unclassified']
        outcomes.append({'agent': agent, 'success': success, 'failed': failure, 'unclassified': other,
                         'attempts': success + failure + other,
                         'rate': round(100 * success / (success + failure), 1) if success + failure else None})
    team = {field: sum(row[field] for row in outcomes)
            for field in ('success', 'failed', 'unclassified', 'attempts')}
    classified = team['success'] + team['failed']
    outcomes.append({'agent': 'Team', **team,
                     'rate': round(100 * team['success'] / classified, 1) if classified else None})
    top_commands = [command for command, _ in Counter({
        command: sum(command_counts[agent, command] for agent in MODELS.values())
        for _, command in command_counts
    }).most_common(10)]
    mix = [{'agent': agent, 'action': command, 'count': command_counts[agent, command]}
           for command in top_commands for agent in MODELS.values()]
    return list(positions), latest, outcomes, mix


def response_latency():
    calls = defaultdict(list)
    path = LOGS / 'model-latency.jsonl'
    if path.is_file():
        with path.open(encoding='utf-8') as f:
            for line in f:
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                name = REQUEST_MODELS.get(row.get('model'))
                if name and row.get('phase') == 'decision':
                    calls[name].append(row)
    result = []
    for name, model in MODELS.items():
        complete = [r for r in calls[name] if r['status'] == 'ok']
        request = sorted(r['request_ms'] for r in complete)
        result.append({'agent': model, 'completed': len(complete), 'incomplete': len(calls[name]) - len(complete),
                       'median_request_s': round(median(request) / 1000, 2) if complete else None,
                       'p95_request_s': round(request[ceil(0.95 * len(request)) - 1] / 1000, 2) if complete else None,
                       'median_queue_s': round(median(r['queue_ms'] for r in complete) / 1000, 2) if complete else None,
                       'median_total_s': round(median(r['total_ms'] for r in complete) / 1000, 2) if complete else None})
    return result


def snapshot():
    now = datetime.now().astimezone()
    run_path = LOGS / 'run.json'
    run = json.loads(run_path.read_text()) if run_path.is_file() else {}
    statuses = {name: None for name in MODELS}
    last_advancement = {}
    achievements = set()
    last_action = {}
    counts = Counter()
    events = []
    messages = []
    history = []
    day = None
    latest = None
    for line_number, line in enumerate(read('world.log'), start=1):
        match = WORLD.match(line)
        if not match:
            continue
        clock, message = match.groups()
        if message.startswith('The time is '):
            day = int(message.rsplit(' ', 1)[-1]) + 1
            continue
        match = PLAYER_LIST.fullmatch(message)
        if match:
            names = match[2].split(', ')
            statuses.update({name: name in names for name in MODELS})
            latest = clock
            if day is not None:
                row = {'time': clock, 'online': sum(v is True for v in statuses.values()), 'day': day}
                if not history or history[-1] != row:
                    history.append(row)
            continue
        chat = re.match(r'(?:\[Not Secure\] )?<([^>]+)> (.*)', message)
        if chat and chat[1] in MODELS:
            text = chat[2]
            direct = re.match(r'\(To ([^ )]+)\) (.+)', text)
            if direct and direct[1] in MODELS:
                messages.append({'event_id': line_number, 'time': clock, 'from': MODELS[chat[1]],
                                 'to': MODELS[direct[1]], 'message': direct[2][:360]})
            requested = re.search(r'!([a-zA-Z]+)(?:\(|\s|$)', text)
            if requested:
                last_action[chat[1]] = requested[1]
            continue
        name, _, action = message.partition(' ')
        if name not in MODELS:
            continue
        advancement = ADVANCEMENT.fullmatch(action)
        if advancement:
            kind, detail = 'Advancement', advancement[1]
            last_advancement[name] = detail
            achievements.add((name, detail))
        elif action == 'joined the game':
            statuses[name] = True
            kind, detail = 'Connection', 'Joined'
        elif action == 'left the game':
            statuses[name] = False
            continue
        elif action.startswith('lost connection:'):
            statuses[name] = False
            kind, detail = 'Connection', action.partition(': ')[2]
        elif DEATH.match(action):
            kind, detail = 'Death', action
        else:
            continue
        counts[name, kind] += 1
        events.append({'event_id': line_number, 'time': clock, 'agent': MODELS[name], 'type': kind, 'event': detail})

    poll_age = None
    if latest:
        last_check = datetime.combine(now.date(), datetime.strptime(latest,'%H:%M:%S').time(), now.tzinfo)
        poll_age = (now - last_check).total_seconds() % 86400
    monitor_lines = read('watch.log')
    paused = next((line for line in reversed(monitor_lines) if line.startswith('Paused and saved')), None)
    current = next((m for line in reversed(monitor_lines) if (m := MONITOR.fullmatch(line))), None)
    errors = Counter()
    for line in read('agents.log'):
        for label, marker in DIAGNOSTICS:
            if line.startswith(marker):
                errors[label] += 1
        if line.startswith('OpenRouter response failed:'):
            detail = line.partition('failed: ')[2].split()
            if 'openrouter_in_flight_budget' in detail:
                category = 'In-flight budget limits'
            elif detail[:1] == ['402']:
                category = 'Credit rejections'
            else:
                category = 'Other request failures'
            errors[category] += 1
        elif line.startswith('OpenRouter response hit the output token limit:'):
            errors['Output token limit'] += 1
        elif line.startswith('OpenRouter returned no text:') and not line.endswith(' length'):
            errors['Empty responses (excluding token limit)'] += 1
    stale = poll_age is None or poll_age > 95
    positions, latest_positions, outcomes, mix = recorded_activity()
    milestones = [{'milestone': label, 'agent': model, 'confirmed': (name, advancement) in achievements}
                  for label, advancement in MILESTONES for name, model in MODELS.items()]
    latest_positions = {agent: row for agent, row in latest_positions.items()
                        if (now - datetime.fromisoformat(row['at'])).total_seconds() <= 25}

    decision_rows, dataset_rows, clips = training_summary()
    message_counts = Counter((message['from'], message['to']) for message in messages)
    return {
        'decisions': decision_rows, 'dataset': dataset_rows, 'clips': clips,
        'communications': list(reversed(messages[-120:])),
        'communication_mix': [{'sender': sender, 'recipient': recipient, 'count': count}
                              for (sender, recipient), count in message_counts.items()],
        'summary': [{'day': day, 'run_id': run.get('run_id'), 'keep_inventory': run.get('keep_inventory'),
                     'online': None if stale and not paused else sum(v is True for v in statuses.values()),
                     'state': 'Paused' if paused else 'Log updates stopped' if stale else 'Running' if any(statuses.values()) else 'No agents online',
                     'checked': latest, 'responses': int(current[3]) if current else None}],
        'agents': [{'agent': model, 'status': 'Unknown' if stale and not paused or statuses[name] is None else 'Online' if statuses[name] else 'Offline',
                    'milestone': last_advancement.get(name, '—'), 'action': last_action.get(name, '—'), 'health': latest_positions.get(model, {}).get('health') if statuses[name] else None,
                    'food': latest_positions.get(model, {}).get('food') if statuses[name] else None,
                    'advancements': counts[name, 'Advancement'],
                    'deaths': counts[name, 'Death']} for name, model in MODELS.items()],
        'history': history[-120:], 'positions': positions, 'outcomes': outcomes, 'mix': mix, 'latency': response_latency(),
        'milestones': milestones,
        'diagnostics': [{'category': label, 'count': errors[label]} for label, _ in DIAGNOSTICS],
        'events': list(reversed(events[-150:])),
        'errors': [{'category': name, 'count': errors[name]} for name in ('Credit rejections', 'In-flight budget limits', 'Other request failures', 'Output token limit', 'Empty responses (excluding token limit)')],
    }


def training_summary():
    dataset = ROOT / 'training' / 'datasets'
    try:
        manifest = json.loads((dataset / 'manifest.json').read_text())
    except (OSError, ValueError):
        manifest = {}
    summary = [{'metric': label, 'count': manifest.get(key)} for key, label in (
        ('traces', 'Traced decisions'), ('training_examples', 'Training examples'),
        ('validation_examples', 'Validation examples'), ('embargoed_examples', 'Embargoed examples'))]
    decisions = []
    path = dataset / 'trajectories.jsonl'
    if path.is_file():
        with path.open(encoding='utf-8') as f:
            for line in deque(f, maxlen=120):
                row = json.loads(line)
                action = row.get('action') or {}
                outcome = row.get('outcome') or {}
                decisions.append({'id': row['id'], 'time': row['at'], 'agent': MODELS[row['agent']],
                                  'source': MODELS.get(row['source'], row['source']),
                                  'command': action.get('command') or outcome.get('command') or '—',
                                  'arguments': json.dumps(action['arguments'], ensure_ascii=False)[:400] if action.get('arguments') is not None else '—',
                                  'decision': row['selected_text'][:420],
                                  'result': row['outcome_status'],
                                  'tool_output': str(outcome.get('action_output') or '')[:420]})
    clips = []
    for path in sorted((ROOT / 'training' / 'footage').glob('*.json'), reverse=True)[:40]:
        try:
            clip = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if re.fullmatch(r'\d{8}T\d{6}-(?:Gpt|Gemini|Claude)\.webm', clip.get('media', '')):
            clips.append({'media': clip['media'], 'agent': MODELS[clip['agent']],
                          'time': clip['started_at'], 'perspective': clip['perspective']})
    return list(reversed(decisions)), summary, clips


def reviewed():
    sources = {'summary': 'world.log, watch.log, and run.json', 'agents': 'world.log', 'history': 'world.log', 'events': 'world.log', 'errors': 'agents.log', 'diagnostics': 'agents.log', 'positions': 'agent-telemetry.jsonl',
               'outcomes': 'agent-telemetry.jsonl', 'mix': 'agent-telemetry.jsonl', 'milestones': 'world.log',
               'communications': 'world.log', 'communication_mix': 'world.log',
               'decisions': 'training/datasets/trajectories.jsonl', 'dataset': 'training/datasets/manifest.json',
               'clips': 'training/footage clip metadata', 'latency': 'model-latency.jsonl'}
    return {'surface': 'dashboard', 'title': 'Minecraft agent monitor', 'buildStatus': 'creating',
            'generatedAt': datetime.now().astimezone().isoformat(), 'status': 'reviewed', 'filters': [],
            'queries': {name: {'rows': rows, 'source': {'title': sources[name], 'description': 'Parsed from the local experiment logs.',
                       'evidenceFlow': [{'title': 'Local logs', 'detail': f'Read {sources[name]} in run-logs. Parse the matching server or adapter records using dashboard-feed.py and refresh through GET /api/telemetry.'}]}}
                        for name, rows in snapshot().items()}}


SNAPSHOT_LOCK = Lock()
SNAPSHOT_CACHE = (0, None)


def current_snapshot():
    global SNAPSHOT_CACHE
    with SNAPSHOT_LOCK:
        now = time.monotonic()
        if now - SNAPSHOT_CACHE[0] >= 5 or SNAPSHOT_CACHE[1] is None:
            SNAPSHOT_CACHE = (now, snapshot())
        return SNAPSHOT_CACHE[1]



CAMERA_LOCK = Lock()
CAMERA_PROCESS = None


class CameraInUse(Exception):
    pass


def set_camera(target, owner, takeover=False):
    global CAMERA_PROCESS
    with CAMERA_LOCK:
        path = LOGS / 'camera-lease.json'
        existing = {}
        try:
            existing = json.loads(path.read_text())
        except (OSError, ValueError):
            pass
        now = int(time.time() * 1000)
        active_owner = existing.get('owner') if now - existing.get('at', 0) < 18000 else None
        if target is None:
            if active_owner == owner:
                path.unlink(missing_ok=True)
            return
        if active_owner and active_owner != owner and not takeover:
            if owner.startswith('recorder-') or not active_owner.startswith('recorder-'):
                raise CameraInUse
        if current_snapshot()['summary'][0]['state'] != 'Running':
            raise RuntimeError('Run is not active')
        draft = path.with_suffix('.tmp')
        draft.write_text(json.dumps({'at': now, 'target': target, 'owner': owner}))
        draft.replace(path)
        if CAMERA_PROCESS is None or CAMERA_PROCESS.poll() is not None:
            bundled_node = ROOT / 'runtime/node-v22.22.0-linux-x64/bin/node'
            node = str(bundled_node) if bundled_node.is_file() else shutil.which('node')
            if node is None:
                raise RuntimeError('Node.js is required for the spectator')
            cmd = ['nice', '-n', '10', node,
                   '--max-old-space-size=384', 'dashboard-camera.cjs']
            with (LOGS / 'camera.log').open('ab') as output:
                CAMERA_PROCESS = subprocess.Popen(cmd, cwd=ROOT / 'mindcraft',
                                                  stdin=subprocess.DEVNULL, stdout=output, stderr=output)
        try:
            with socket.create_connection(('127.0.0.1', 3000), timeout=0.15):
                return True
        except OSError:
            return False



class Handler(SimpleHTTPRequestHandler):
    def do_POST(self):
        if self.path != '/api/camera' or self.headers.get('X-Dashboard-Camera') != '1':
            self.send_error(403)
            return
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size < 350:
                raise ValueError
            body = json.loads(self.rfile.read(size))
            target = body['target']
            if target is not None and target not in MODELS:
                raise ValueError
            owner = body['owner']
            takeover = body.get('takeover') is True
            if not isinstance(owner, str) or not re.fullmatch(r'(?:recorder-)?[a-f0-9-]{36}', owner):
                raise ValueError
            if takeover and owner.startswith('recorder-'):
                raise ValueError
            ready = set_camera(target, owner, takeover)
        except CameraInUse:
            self.send_error(409, 'Another dashboard tab is controlling the camera')
            return
        except (TypeError, ValueError, KeyError):
            self.send_error(400)
            return
        except (RuntimeError, OSError):
            self.send_error(503)
            return
        self.send_response(204 if ready or target is None else 202)
        self.end_headers()

    def do_GET(self):
        if self.path.startswith('/footage/'):
            name = self.path.removeprefix('/footage/')
            if not re.fullmatch(r'\d{8}T\d{6}-(?:Gpt|Gemini|Claude)\.webm', name):
                self.send_error(404)
                return
            path = ROOT / 'training' / 'footage' / name
            if not path.is_file():
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type', 'video/webm')
            self.send_header('Content-Length', str(path.stat().st_size))
            self.end_headers()
            with path.open('rb') as stream:
                self.copyfile(stream, self.wfile)
            return
        if self.path == '/api/telemetry':
            try:
                body = json.dumps(current_snapshot(), ensure_ascii=False).encode()
            except (OSError, ValueError):
                self.send_error(503, 'Run logs unavailable')
                return
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)
        else:
            super().do_GET()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--snapshot', action='store_true')
    parser.add_argument('--port', type=int, default=4173)
    args = parser.parse_args()
    if args.snapshot:
        print(json.dumps(reviewed(), ensure_ascii=False, indent=2))
    else:
        ThreadingHTTPServer(('127.0.0.1', args.port), partial(Handler, directory=ROOT / 'dashboard' / 'dist')).serve_forever()
