"""Join exact Mindcraft traces and export local ML-ready JSONL files."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parent / 'training'
MODELS = {'Gpt', 'Gemini', 'Claude'}
BUCKET_SECONDS = 900


def write_atomic(directory, name, rows, ndjson=True):
    path = directory / name
    tmp = path.with_suffix(path.suffix + '.tmp')
    with tmp.open('w', encoding='utf-8') as f:
        if ndjson:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False, separators=(',', ':')) + '\n')
        else:
            json.dump(rows, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def recover(root=ROOT, agents=MODELS):
    records = {}
    for name in sorted(agents):
        path = root / 'raw' / f'{name}.jsonl'
        if not path.exists():
            continue
        with path.open(encoding='utf-8') as source:
            for line in source:
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                record = records.setdefault(row['id'], {})
                record[row['kind']] = row
    result = []
    for key, pieces in records.items():
        decision = pieces.get('decision')
        if not decision:
            continue
        action = pieces.get('action', {})
        outcome = pieces.get('outcome', {})
        result.append({**decision, 'action': action or None, 'outcome': outcome or None,
                       'outcome_status': outcome.get('status', 'no recorded outcome')})
    return sorted(result, key=lambda row: (row['at'], row['id']))


def export(root=ROOT, agents=MODELS):
    rows = recover(root, agents)
    directory = root / 'datasets'
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    def epoch(row):
        return int(datetime.fromisoformat(row['at']).timestamp())
    eligible = [row for row in rows if row['outcome_status'] in ('returned', 'spoken')
                and row['finish_reason'] != 'length' and row['selected_text'].strip()]
    # Reserve the latest 15-minute time block for validation once older evidence exists.
    # An embargo reduces adjacent conversational overlap; this is still one shared world.
    blocks = sorted({epoch(row) // BUCKET_SECONDS for row in eligible})
    cutoff = blocks[-1] * BUCKET_SECONDS if len(blocks) >= 2 else None
    sft = {'train': [], 'validation': []}
    embargo = 0
    for row in eligible:
        t = epoch(row)
        if cutoff is not None and abs(t - cutoff) < 60:
            embargo += 1
            continue
        split = 'validation' if cutoff is not None and t >= cutoff else 'train'
        sft[split].append({'messages': [*row['input']['messages'],
                                        {'role': 'assistant', 'content': row['selected_text']}],
                           'trace_id': row['id'], 'agent': row['agent']})
    write_atomic(directory, 'trajectories.jsonl', rows)
    for name, examples in sft.items():
        write_atomic(directory, f'sft-{name}.jsonl', examples)
    write_atomic(directory, 'manifest.json', {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'capture_started_at': rows[0]['at'] if rows else None,
        'training_examples': len(sft['train']), 'validation_examples': len(sft['validation']),
        'embargoed_examples': embargo, 'traces': len(rows),
        'by_agent': dict(Counter(row['agent'] for row in rows)),
        'outcomes': dict(Counter(row['outcome_status'] for row in rows)),
        'validation_cutoff_utc': datetime.fromtimestamp(cutoff, timezone.utc).isoformat() if cutoff else None,
        'validation_note': 'Temporal holdout in the same run, with a 60-second embargo on each side. Use another independent run for generalization validation.',
        'sft_note': 'Messages are API-shaped. Remove trace_id and agent if the trainer accepts only messages. Returned actions include negative outcomes; filter trajectories for success-only variants.',
    }, ndjson=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--watch', action='store_true')
    parser.add_argument('--root', type=Path, default=ROOT, help='Training data directory for this run')
    parser.add_argument('--agent', action='append', help='Agent trace filename stem. Repeat for each agent.')
    args = parser.parse_args()
    while True:
        export(args.root, args.agent or MODELS)
        if not args.watch:
            break
        time.sleep(30)
