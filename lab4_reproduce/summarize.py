"""Reproduce weighted Lab4 tables from native stats and passive event logs.

Only Python's standard library is required. This script never feeds results
back into the simulator. Run it after the requested simulations finish.
"""
import argparse
import csv
import heapq
import json
import math
from pathlib import Path

from event_metrics import analyze, iter_csv

NATIVE = {'NODE_INST_COUNT', 'NODE_CYCLE', 'DCACHE_MISS_ONPATH',
          'DCACHE_MISS_LD_ONPATH', 'MLC_MISS_ONPATH', 'MLC_MISS_ONPATH_DFETCH'}
HEADERS = ['Workload', 'Baseline IPC', 'IPC', 'Speedup',
           'Baseline cache misses', 'Cache misses', 'Coverage (%)',
           'Accuracy (%)', 'Timeliness (%)']


def ratio(n, d, scale=1):
    return scale * n / d if d else None


def aggregate(records, weights):
    lookup = {}
    for r in records:
        key = (r['workload'], int(r['simpoint']), r['config'])
        if key in lookup:
            raise ValueError(f'Duplicate run: {key}')
        lookup[key] = r
    expected = {(w, int(c), cfg) for w, points in weights.items()
                for c in points for cfg in ('baseline', 'final')}
    if set(lookup) != expected:
        raise ValueError('Missing or extra run records for the selected weights')
    tables = {'DCACHE': [], 'MLC': []}
    workload_audit = []
    speedups = []
    for workload, raw in sorted(weights.items()):
        total = sum(raw.values())
        if total <= 0 or any(not math.isfinite(v) or v < 0 for v in raw.values()):
            raise ValueError(f'Invalid weights: {workload}')
        normalized = {int(c): v / total for c, v in raw.items()}
        def native(config, key):
            return sum(w * lookup[workload, c, config]['native'][key]
                       for c, w in normalized.items())
        def quality(level, key):
            return sum(w * lookup[workload, c, 'final']['observer']['metrics'][level][key]
                       for c, w in normalized.items())
        base_ipc = native('baseline', 'NODE_INST_COUNT') / native('baseline', 'NODE_CYCLE')
        ipc = native('final', 'NODE_INST_COUNT') / native('final', 'NODE_CYCLE')
        speedup = ipc / base_ipc
        speedups.append(speedup)
        audit = dict(workload=workload, baseline_ipc=base_ipc, ipc=ipc,
                     speedup=speedup, levels={})
        for level, miss in [('DCACHE', 'DCACHE_MISS_ONPATH'), ('MLC', 'MLC_MISS_ONPATH')]:
            baseline_misses = native('baseline', miss)
            misses = native('final', miss)
            allocated = quality(level, 'allocated_prefetches')
            timely = quality(level, 'timely')
            late = quality(level, 'late')
            useful = timely + late
            coverage = ratio(baseline_misses - misses, baseline_misses, 100)
            accuracy = ratio(useful, allocated, 100)
            timeliness = ratio(timely, useful, 100)
            tables[level].append([workload, base_ipc, ipc, speedup,
                                  baseline_misses, misses, coverage, accuracy, timeliness])
            audit['levels'][level] = dict(baseline_misses=baseline_misses, misses=misses,
                coverage_pct=coverage, accuracy_pct=accuracy, timeliness_pct=timeliness,
                allocated_prefetches=allocated, timely=timely, late=late, useful=useful,
                unused_within_interval=allocated-useful)
        workload_audit.append(audit)
    return dict(headers=HEADERS, tables=tables, workloads=workload_audit,
                geomean_speedup=math.exp(sum(math.log(s) for s in speedups) / len(speedups)))


def read_run(folder, config, workload, cluster):
    stats = {}
    for filename in ('core.stat.0.out', 'memory.stat.0.out'):
        for line in (folder / filename).read_text().splitlines():
            parts = line.split()
            if parts and parts[0] in NATIVE:
                stats[parts[0]] = int(parts[1])
    if set(stats) != NATIVE or min(stats['NODE_CYCLE'], stats['NODE_INST_COUNT']) <= 0:
        raise ValueError(f'Incomplete native counters: {folder}')
    paths = [folder / f'lab4c_{name}_events.csv' for name in ('memory', 'dcache')]
    paths = [p for p in paths if p.is_file()]
    if config == 'final' and not paths and (
            stats['DCACHE_MISS_ONPATH'] or stats['MLC_MISS_ONPATH']):
        raise ValueError(f'Missing observer logs: {folder}')
    events = heapq.merge(*(iter_csv(p) for p in paths), key=lambda e: int(e['seq']))
    observer = analyze(events)
    if sum(observer['events'].values()) != observer['last_sequence']:
        raise ValueError(f'Missing event sequence numbers: {folder}')
    for level, q in observer['metrics'].items():
        if q['allocated_prefetches'] != q['timely'] + q['late'] + q['unused_within_interval']:
            raise ValueError(f'Allocation accounting mismatch: {folder}')
        if config == 'baseline' and q['allocated_prefetches']:
            raise ValueError(f'Baseline issued prefetches: {folder}')
        if level == 'MLC' and q['allocated_prefetches']:
            raise ValueError(f'Unexpected MLC-target allocations: {folder}')
    return dict(config=config, workload=workload, simpoint=cluster,
                native=stats, observer=observer)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--descriptor', type=Path, default=Path('lab4exp.json'))
    parser.add_argument('--results-root', type=Path, required=True,
                        help='Experiment directory containing baseline/ and final/')
    parser.add_argument('--weights', type=Path,
                        default=Path(__file__).with_name('simpoint_weights.json'))
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    descriptor = json.loads(args.descriptor.read_text())
    if set(descriptor['configurations']) != {'baseline', 'final'}:
        raise ValueError('Expected exactly baseline and final configurations')
    weights = json.loads(args.weights.read_text())
    sims = descriptor['simulations']
    actual = [(s['workload'], int(s['cluster_id'])) for s in sims]
    expected = {(w, int(c)) for w, points in weights.items() for c in points}
    if len(actual) != len(set(actual)) or set(actual) != expected:
        raise ValueError('Descriptor and preserved SimPoint selection differ')
    records = []
    for s in sims:
        if (s['suite'], s['subsuite'], s['simulation_type']) != ('spec2017', 'rate_int_v2', 'memtrace'):
            raise ValueError('Unexpected simulation type')
        for config in ('baseline', 'final'):
            folder = args.results_root / config / s['suite'] / s['subsuite'] / s['workload'] / str(s['cluster_id'])
            records.append(read_run(folder, config, s['workload'], s['cluster_id']))
        print(f"Read {s['workload']}/{s['cluster_id']}", flush=True)
    result = aggregate(records, weights)
    result['records'] = records
    args.output.mkdir(parents=True, exist_ok=True)
    for level, rows in result['tables'].items():
        with (args.output / f'{level}_Results.csv').open('w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(HEADERS)
            writer.writerows(['N/A' if v is None else v for v in row] for row in rows)
    (args.output / 'reproduction_audit.json').write_text(json.dumps(result, indent=2) + '\n')
    print(f"Geometric mean IPC improvement: {(result['geomean_speedup']-1)*100:.6f}%")
    print('Saved tables and audit to', args.output)


if __name__ == '__main__':
    main()
