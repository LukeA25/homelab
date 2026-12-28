"""Offline hybrid prototype. Sparse word vectors learned from memory/category co-occurrence.

Evaluation only. No daemon, external service or automatic prompt injection.
"""
from collections import Counter, defaultdict
from math import sqrt
import re

STOP = set("what about into have want would could this that where when just with from something tell okay please".split())


def words(text):
    return {w for w in re.findall(r"\w+", text.casefold()) if len(w) >= 4 and w not in STOP}


def unit(counts):
    scale = sqrt(sum(v*v for v in counts.values())) or 1
    return {k:v/scale for k,v in counts.items()}


class Index:
    def __init__(self, records):
        self.space = defaultdict(Counter)
        self.rows = []
        for r in records:
            tags = set(t.casefold() for t in r["topics"])
            terms = words(r["text"])
            self.rows.append((r["id"],r["revision"],terms,unit(Counter(tags))))
            for token in terms:
                self.space[token].update(tags)

    def rank(self, query, supplied, *, hybrid=True):
        tokens = words(query)
        if not tokens or tokens & {"light","lights","switch"}:
            return []
        vector = Counter()
        for term in tokens:
            vector.update(self.space.get(term, {}))
        query_vec = unit(vector)
        ranked = []
        for key, rev, terms, tags in self.rows:
            if supplied.get(key) == rev:
                continue
            exact = len(terms & tokens) / len(tokens)
            association = sum(v*query_vec.get(t,0) for t,v in tags.items()) if hybrid else 0
            score = exact + .55*association
            if score >= .5:
                ranked.append((score,key,rev))
        return sorted(ranked, reverse=True)[:3]
