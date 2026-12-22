"""Same-seed input contrasts for one locked build, stored as a triangle.

Index zero is the selected input, indices 1..K are the named alternatives in
the same order as actions.cases. Row i-1, column j is the change j -> i (j<i).
This module never supplies candidates or scores to search.
"""
from itertools import combinations
from math import isfinite, sqrt
from statistics import fmean, stdev

from ..model import require


def triangle(reference, controls):
    n = len(reference)
    columns = [reference, *controls]
    require(n >= 2 and controls and all(len(x) == n for x in columns), 'unequal paired samples')
    require(all(isfinite(v) and v > 0 for x in columns for v in x), 'invalid paired samples')
    result = []
    for i, data in enumerate(columns[1:], 1):
        row = []
        for baseline in columns[:i]:
            delta = [y-x for x, y in zip(baseline, data)]
            row.append([round(fmean(delta), 3), round(1.96*stdev(delta)/sqrt(n), 3)])
        result.append(row)
    return result


def contrast(pairs, source, target):
    require(type(source) is int and type(target) is int and
            0 <= source <= len(pairs) and 0 <= target <= len(pairs), 'unknown input')
    if source == target:
        return 0., 0.
    i, j = max(source, target), min(source, target)
    delta, half = pairs[i-1][j]
    return (delta if target == i else -delta), half


def comparisons(lab):
    """Iterate all pairs, including the checks against the locked build."""
    names = ['入选手法'] + [case['name'] for case in lab['cases']]
    means = [lab['reference']] + [case['mean'] for case in lab['cases']]
    for a, b in combinations(range(len(names)), 2):
        delta, half = contrast(lab['pairs'], a, b)
        require(abs(means[b]-means[a]-delta) <= .00101, 'inconsistent pair')
        yield names[a], names[b], means[a], means[b], delta, half


def check_pairs(lab):
    cases, pairs = lab['cases'], lab['pairs']
    require(len(cases) == len(pairs), 'missing control')
    for i, row in enumerate(pairs):
        require(len(row) == i+1 and row[0] == [cases[i]['delta'], cases[i]['half']],
                'baseline differences')
        require(all(len(cell) == 2 and isfinite(cell[0]) and isfinite(cell[1]) and cell[1] >= 0
                    for cell in row), 'invalid paired statistic')
    return sum(1 for _ in comparisons(lab))


def measure(rec):
    """Compute from aligned individual values, never from rounded standard errors."""
    lab = rec['detail']['actions']
    rows = rec['inputValues']
    pairs = triangle(rec['values'][0][:lab['n']], rows)
    require(len(pairs) == len(lab['cases']), 'incomplete set of comparisons')
    for i, case in enumerate(lab['cases']):
        require(pairs[i][0] == [case['delta'], case['half']], 'different validation prefix')
    if 'pairs' in lab:
        require(pairs == lab['pairs'], 'wrong matched differences')
    return pairs
