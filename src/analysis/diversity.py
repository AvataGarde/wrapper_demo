from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable


def shannon_entropy(values: Iterable[str]) -> float:
    counts = Counter(value for value in values if value)
    total = sum(counts.values())
    if not total:
        return 0.0
    return -sum((count / total) * math.log(count / total) for count in counts.values())


def hhi(values: Iterable[str]) -> float:
    counts = Counter(value for value in values if value)
    total = sum(counts.values())
    if not total:
        return 0.0
    return sum((count / total) ** 2 for count in counts.values())


def effective_number(values: Iterable[str]) -> float:
    return math.exp(shannon_entropy(values))


def jaccard(a: Iterable[str], b: Iterable[str]) -> float:
    set_a = {value for value in a if value}
    set_b = {value for value in b if value}
    if not set_a and not set_b:
        return 1.0
    if not set_a or not set_b:
        return 0.0
    return len(set_a & set_b) / len(set_a | set_b)
