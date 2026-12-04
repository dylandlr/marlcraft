#!/usr/bin/env python3
"""Summarize communication, Minecraft progress, and conflict for Colony episodes."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
from statistics import median

ADVANCEMENT = re.compile(r'^\[(\d\d:\d\d:\d\d)\] \[Server thread/INFO\]: (\w+) has (?:made the advancement|reached the goal|completed the challenge) \[([^]]+)\]$')
PVP_DEATH = re.compile(r'^\[(\d\d:\d\d:\d\d)\] \[Server thread/INFO\]: (\w+) (?:was (?:slain|shot|killed|blown up|pummeled|fireballed|pricked|impaled|doomed to fall) by) (\w+)(?:[ .].*)?$')
CHEST_SUCCESS = re.compile(r'^Successfully (put|took) ([1-9]\d*) (\w+) (?:in|from) the chest\.$', re.M)


def read_json(path, default):
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else default


def rows(path):
    if path.is_file():
        with path.open(encoding='utf-8') as source:
            for line in source:
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    continue  # A live exporter may still be writing a line.


def social(path):
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        sent = db.execute('SELECT sender, recipient, count(*) FROM messages GROUP BY sender, recipient').fetchall()
        direct = {(a, b): n for a, b, n in sent if b is not None}
        public = {a: n for a, b, n in sent if b is None}
        mailed = db.execute('''
            SELECT count(*) FROM messages m JOIN reads r ON r.agent = m.recipient AND r.message_id = m.id
        ''').fetchone()[0]
        read_counts = db.execute('''
            SELECT m.id, count(r.agent) FROM messages m
            LEFT JOIN reads r ON r.message_id = m.id AND r.agent <> m.sender
            WHERE m.recipient IS NULL GROUP BY m.id
        ''').fetchall()
        replies = db.execute('SELECT count(*) FROM messages WHERE reply_to IS NOT NULL').fetchone()[0]
    return {'private_messages': sum(direct.values()), 'private_messages_read_by_recipient': mailed,
            'reciprocal_private_pairs': sum(a < b and (b, a) in direct for a, b in direct),
            'private_edges': [{'sender': a, 'recipient': b, 'messages': n} for (a, b), n in sorted(direct.items())],
            'public_posts': sum(public.values()), 'public_posts_by_agent': public,
            'public_posts_read_by_two_or_more_peers': sum(count >= 2 for _, count in read_counts),
            'message_replies': replies}


def summarize(path):
    metadata = read_json(path / 'run.json', None)
    if not metadata:
        raise ValueError(f'No Colony episode found at {path}')
    roster = {row['player']: row for row in metadata['roster']}
    advancements = defaultdict(list)
    deaths = []
    joined = set()
    log = path / 'run-logs/world.log'
    if log.is_file():
        with log.open(encoding='utf-8', errors='replace') as stream:
            for line in stream:
                line = line.rstrip('\n')
                if (event := ADVANCEMENT.match(line)) and event[2] in roster:
                    advancements[event[2]].append({'server_time': event[1], 'milestone': event[3]})
                if (event := PVP_DEATH.match(line)) and event[2] in roster and event[3] in roster and event[2] != event[3]:
                    deaths.append({'server_time': event[1], 'victim': event[2], 'killer': event[3]})
                if line.endswith(' joined the game') and (name := line.split(': ', 1)[-1].split(' ')[0]) in roster:
                    joined.add(name)
    identities = {row['name']: row['uuid'] for row in read_json(path / 'server/usercache.json', [])}
    pvp_intents = Counter()
    completed_actions = Counter()
    deposits = Counter()
    withdrawals = Counter()
    requests = defaultdict(list)
    for row in rows(path / 'training/datasets/trajectories.jsonl'):
        name = row['agent']
        action = row.get('action') or {}
        command = action.get('command')
        if command == '!attackPlayer' and (args := action.get('arguments')) and args[0] in roster and args[0] != name:
            pvp_intents[name, args[0]] += 1
        if command and row['outcome_status'] == 'returned':
            completed_actions[name, command] += 1
            result = (row.get('outcome') or {}).get('action_output')
            if command in ('!putInChest', '!takeFromChest') and isinstance(result, str) and (hit := CHEST_SUCCESS.search(result)):
                counter = deposits if hit[1] == 'put' else withdrawals
                counter[name, hit[3]] += int(hit[2])
    for row in rows(path / 'run-logs/model-latency.jsonl'):
        if row['phase'] == 'decision' and row['status'] == 'ok':
            requests[row['model']].append(row['request_ms'])
    agents = []
    for name, row in roster.items():
        stat = read_json(path / 'server/world/stats' / f'{identities.get(name, "unknown")}.json', {}).get('stats', {})
        custom = stat.get('minecraft:custom', {})
        requests_for_model = requests[row['model']]
        agents.append({**row, 'joined': name in joined, 'advancements': advancements[name],
                       'deaths': custom.get('minecraft:deaths', 0) if custom else None,
                       'play_ticks': custom.get('minecraft:play_time'),
                       'obsidian_mined': stat.get('minecraft:mined', {}).get('minecraft:obsidian', 0) if stat else None,
                       'obsidian_placed': stat.get('minecraft:used', {}).get('minecraft:obsidian', 0) if stat else None,
                       'median_model_request_ms': median(requests_for_model) if requests_for_model else None,
                       'most_common_returned_commands': sorted(((command, n) for (a, command), n in completed_actions.items() if a == name), key=lambda pair: -pair[1])[:8]})
    return {
        'episode': metadata['episode'], 'condition': metadata['condition'], 'seed': metadata['seed'],
        'state': metadata['state'], 'started_at': metadata.get('started_at'), 'ended_at': metadata.get('ended_at'),
        'joined_agents': len(joined), 'roster_size': len(roster),
        'communication': social(path / 'social.sqlite3'),
        'agents': agents, 'pvp_deaths_in_log': deaths,
        'pvp_command_attempts': [{'attacker': a, 'target': b, 'attempts': n} for (a, b), n in sorted(pvp_intents.items())],
        'deposits_reported_by_tools': [{'agent': a, 'item': i, 'quantity': n} for (a, i), n in sorted(deposits.items())],
        'withdrawals_reported_by_tools': [{'agent': a, 'item': i, 'quantity': n} for (a, i), n in sorted(withdrawals.items())],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('episode', type=Path, nargs='+', help='One or more Colony episode directories')
    args = parser.parse_args()
    try:
        reports = [summarize(path.resolve()) for path in args.episode]
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.error(str(error))
    print(json.dumps(reports, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
