"""Offline, issue-cohort quality metrics. No state feeds the simulator.

An issue is a newly allocated hardware data-prefetch request (not a generated
candidate or a merged duplicate submission). It retains its ORIGINAL destination.
Only issues during measurement enter the cohort. A first demand at the target
while resident is timely; a demand joining the still-pending request is late.
An allocated request can contribute at most one useful event. When two issued
prefetches coalesce, the earliest cohort request per destination retains credit.
Demand usefulness includes speculative demands, consistently at both levels.
Warmup-origin issues are excluded; unresolved issues at interval end remain
unused within the finite observation window. N/A is used for zero denominators.
"""
import argparse
import csv
import heapq
import json
from collections import Counter
from pathlib import Path

def analyze(events):
    pending = {}
    resident = {}
    tokens = []
    counts = Counter()
    previous = 0
    def late(ids):
        # Coalesced candidates at the same destination receive one credit.
        selected = {}
        for i in sorted(ids):
            t = tokens[i]
            if not t['done'] and t['outcome'] is None:
                selected.setdefault(t['level'], i)
        for i in selected.values():
            tokens[i]['outcome'] = 'late'
    def consolidate(ids):
        keep = {}
        for i in sorted(ids):
            t = tokens[i]
            if t['done']:
                continue
            if t['level'] in keep:
                t['done'] = True
                t['redundant'] = True
            else:
                keep[t['level']] = i
        return set(keep.values())
    for e in events:
        seq = int(e['seq'])
        if seq <= previous:
            raise ValueError('Event order is not strictly increasing')
        previous = seq
        event = e['event']; core = int(e['core']); level = int(e['level'])
        req = (core, e['request']); other = (core, e['other'])
        addr = int(e['addr'], 16); victim = int(e['victim'], 16)
        location = (core, level, addr)
        counts[event] += 1
        if event == 'RESET':
            pending.pop(req, None)
        elif event == 'ISSUE':
            if level not in (1, 4):
                raise ValueError('Unexpected prefetch target')
            if pending.get(req):
                raise ValueError('Request reused without RESET')
            i = len(tokens)
            tokens.append(dict(level=level, addr=addr, outcome=None,
                               done=False, redundant=False))
            pending[req] = {i}
        elif event == 'LATE':
            late(pending.get(req, set()))
        elif event == 'MERGE':
            left = pending.pop(req, set()); right = pending.pop(other, set())
            flags = int(e['detail'])
            if flags & 1: late(right)
            if flags & 2: late(left)
            merged = consolidate(left | right)
            if merged: pending[req] = merged
        elif event in ('FILL', 'OTHER_FILL'):
            if victim: resident.pop((core, level, victim), None)
            resident.pop(location, None)
            if event == 'FILL':
                ids = pending.get(req, set())
                target = sorted(i for i in ids if tokens[i]['level'] == level)
                if target:
                    chosen = target[0]
                    for i in target:
                        if tokens[i]['addr'] != addr:
                            raise ValueError('Request/address tracking mismatch')
                        tokens[i]['done'] = True
                        if i != chosen: tokens[i]['redundant'] = True
                    if tokens[chosen]['outcome'] is None:
                        resident[location] = chosen
                    remaining = ids-set(target)
                    if remaining: pending[req] = remaining
                    else: pending.pop(req, None)
        elif event == 'EVICT':
            resident.pop(location, None)
        elif event == 'HIT':
            i = resident.get(location)
            if i is not None and tokens[i]['outcome'] is None:
                tokens[i]['outcome'] = 'timely'
        else:
            raise ValueError(f'Unknown event: {event}')
    results = {}
    for level, name in ((1, 'DCACHE'), (4, 'MLC')):
        cohort = [t for t in tokens if t['level'] == level]
        issued = len(cohort)
        timely = sum(t['outcome'] == 'timely' for t in cohort)
        delayed = sum(t['outcome'] == 'late' for t in cohort)
        useful = timely+delayed
        assert 0 <= useful <= issued
        results[name] = dict(allocated_prefetches=issued, timely=timely,
            late=delayed, useful=useful, unused_within_interval=issued-useful,
            accuracy_pct=100*useful/issued if issued else None,
            timely_pct=100*timely/useful if useful else None,
            coalesced_redundant=sum(t['redundant'] for t in cohort))
    return dict(metrics=results, events=dict(counts), last_sequence=previous)

def iter_csv(path):
    with path.open(newline='') as f:
        yield from csv.DictReader(f)

