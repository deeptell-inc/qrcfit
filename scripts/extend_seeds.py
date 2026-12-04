"""Extend given config:task pairs to more seeds (default 10): missing baselines are merged into
$QRCFIT_RESULTS/baselines.json and the new cells are appended to $QRCFIT_RESULTS/map.jsonl (resumable).
Usage: python scripts/extend_seeds.py [--seeds 10] [--workers 8] config:task [config:task ...]"""
import argparse, json, os, sys
from concurrent.futures import ProcessPoolExecutor, as_completed
sys.path.insert(0, os.path.dirname(__file__))
import run_map as rm

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("pairs", nargs="*"); ap.add_argument("--seeds", type=int, default=10); ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args(); pairs = [tuple(p.split(":")) for p in a.pairs]
    OUT = rm.OUT
    have = {(d["config"], d["task"], d["seed"]) for d in map(json.loads, open(OUT))}
    base = json.load(open(rm.BASE_CACHE))
    with ProcessPoolExecutor(a.workers) as ex, open(OUT, "a") as fo:
        for f in as_completed([ex.submit(rm.baseline_job, t, s, False) for t in sorted({t for _, t in pairs}) for s in range(a.seeds) if f"{t}|{s}" not in base]):
            t, s, b, dt = f.result(); base[f"{t}|{s}"] = b; rm._save_baselines(base); print(f"[baseline] {t} seed{s} {dt:.0f}s", flush=True)
        for f in as_completed([ex.submit(rm.quantum_job, c, t, s, False) for c, t in pairs for s in range(a.seeds) if (c, t, s) not in have]):
            r = f.result(); fo.write(json.dumps(rm.derive(r, base[f"{r['task']}|{r['seed']}"])) + "\n"); fo.flush(); print(f"[q] {r['config']} {r['task']} s{r['seed']}", flush=True)
    print("DONE")
