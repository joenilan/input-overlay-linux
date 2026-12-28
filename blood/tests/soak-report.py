"""Validate a completed soak and report paired medians, without discarding samples."""
import json
from pathlib import Path
from statistics import median
import sys


def summary(values):
    return f'{median(values):.2f} ({min(values):.2f}–{max(values):.2f})'


def report(rows, pairs, seconds):
    expected = [('original', 'blood') if i%2 else ('blood', 'original')
                for i in range(1, pairs+1)]
    assert [(row['pair'], row['sender']) for row in rows] == [
        (i, name) for i, order in enumerate(expected,1) for name in order
    ], 'Pair incomplete or out of order'
    print('| State | Value | Original | Blood | Median paired change |')
    print('| --- | --- | ---: | ---: | ---: |')
    for phase in ['idle', 'active']:
        metrics = {'PSS (MiB)': [[], []], 'RSS (MiB)': [[], []], 'CPU (% of one core)': [[], []]}
        if phase == 'active':
            metrics['Received records/s'] = [[], []]
        for row in rows:
            idx = int(row['sender'] == 'blood')
            data = row[phase]
            assert len(data['memory_mib']) == seconds and data['seconds'] >= seconds
            rss, pss = zip(*data['memory_mib'])
            metrics['PSS (MiB)'][idx].append(median(pss))
            metrics['RSS (MiB)'][idx].append(median(rss))
            metrics['CPU (% of one core)'][idx].append(data['cpu_pct'])
            if phase == 'active':
                assert data['records'] > 0 and data['records'] % 6 == 0
                metrics['Received records/s'][idx].append(data['records']/data['seconds'])
            else:
                assert data['records'] == 0
        for label, (a,b) in metrics.items():
            delta = median(y-x for x,y in zip(a,b))
            print(f'| {phase} | {label} | {summary(a)} | {summary(b)} | {delta:+.2f} |')


if __name__ == '__main__':
    path, pairs, seconds = sys.argv[1:]
    report([json.loads(line) for line in Path(path).read_text().splitlines()],
           int(pairs), int(seconds))
