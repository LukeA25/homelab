"""Low-priority synthetic offline Phase 3 retrieval comparison."""
import os
from pathlib import Path
import resource
from statistics import median, quantiles
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"apps/assistant"))
from app.local_rank import Index

os.nice(15)
rows = [
    ("Indigo drone swarm", ["robotics"]),
    ("Build a weekend rover", ["robotics"]),
    ("VR software project", ["software"]),
    ("Bake a weekend cake", ["food"]),
]
rows.extend((f"archived fixture {i}",["archive"]) for i in range(500))
records = [dict(id=str(i),revision=1,text=t,topics=c) for i,(t,c) in enumerate(rows)]
cases = [("Indigo",{"0"}), ("build something this weekend",{"0","1","2"}),
         ("résumé accomplishments",{"0","2"}), ("lights on",set()), ("weather",set())]
for hybrid in (False,True):
    for cold in (True,False):
        times = []
        cpu = time.process_time()
        index = Index(records)
        for i in range(100):
            start = time.perf_counter()
            if cold:
                index = Index(records)
            index.rank(cases[i%len(cases)][0], {}, hybrid=hybrid)
            times.append((time.perf_counter()-start)*1000)
        print("hybrid" if hybrid else "lexical", "cold" if cold else "warm",
              "ms p50/p95",round(median(times),2),round(quantiles(times,n=20)[18],2),
              "CPU ms",round((time.process_time()-cpu)*1000), "RSS KiB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    for query, expected in cases:
        result = {key for _,key,_ in index.rank(query,{},hybrid=hybrid)}
        print(query, "misses",len(expected-result),"irrelevant",len(result-expected))
