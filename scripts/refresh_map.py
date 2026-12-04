"""Recompute the classical baselines (with validation scores) for every (task, seed) of an existing map, rerun the
cells of the configurations given by --rerun (fnmatch patterns), copy the quantum curves of all other cells, and
re-derive every cell against the new baselines. Reads --src (default results/), writes $QRCFIT_RESULTS.
Resumable: baselines are merged into baselines.json, rerun cells are checkpointed in map_rerun.jsonl.
Usage: QRCFIT_RESULTS=results_new python scripts/refresh_map.py --rerun 'forr_qrc' '*weak0*' '*hybrid' [--workers 14]"""
import argparse, fnmatch, json, os, sys
from concurrent.futures import ProcessPoolExecutor, as_completed
sys.path.insert(0, os.path.dirname(__file__))
import run_map as rm

ap = argparse.ArgumentParser()
ap.add_argument("--src", default=os.path.join(os.path.dirname(__file__), "..", "results"))
ap.add_argument("--rerun", nargs="*", default=[])
ap.add_argument("--workers", type=int, default=14)
a = ap.parse_args()
assert os.path.abspath(a.src) != os.path.abspath(rm.ROOT), "set QRCFIT_RESULTS to a directory other than --src"
cells = [json.loads(l) for l in open(os.path.join(a.src, "map.jsonl"))]
keys = sorted({(c["task"], c["seed"]) for c in cells}, key=lambda k: (-int(k[0].rsplit("_n", 1)[1]) if k[0].startswith("forr_") else 0, k))  # largest Forrelation tasks first
base = json.load(open(rm.BASE_CACHE)) if os.path.exists(rm.BASE_CACHE) else {}
redo = lambda c: any(fnmatch.fnmatch(c["config"], p) for p in a.rerun)
CK = os.path.join(rm.ROOT, "map_rerun.jsonl")
done = {}
if os.path.exists(CK):
    for l in open(CK):
        d = json.loads(l); done[(d["config"], d["task"], d["seed"])] = d
if __name__ == "__main__":
    with ProcessPoolExecutor(a.workers) as ex:
        futs = [ex.submit(rm.quantum_job, c["config"], c["task"], c["seed"], False) for c in cells if redo(c) and (c["config"], c["task"], c["seed"]) not in done]
        futs += [ex.submit(rm.baseline_job, t, s, False) for t, s in keys if f"{t}|{s}" not in base]
        with open(CK, "a") as fo:
            for f in as_completed(futs):
                r = f.result()
                if isinstance(r, dict):
                    done[(r["config"], r["task"], r["seed"])] = r; fo.write(json.dumps(r) + "\n"); fo.flush()
                    print(f"[q] {r['config']} {r['task']} s{r['seed']} {r['sim_seconds']:.0f}s", flush=True)
                else:
                    t, s, b, dt = r; base[f"{t}|{s}"] = b; rm._save_baselines(base)
                    print(f"[baseline] {t} seed{s} {dt:.0f}s", flush=True)
    with open(rm.OUT, "w") as fo:
        for c in cells:
            k = (c["config"], c["task"], c["seed"])
            c = done[k] if redo(c) else dict(config=c["config"], task=c["task"], seed=c["seed"], F=c["F"], curve=c["curve"], sim_seconds=c["sim_seconds"])
            fo.write(json.dumps(rm.derive(dict(c), base[f"{c['task']}|{c['seed']}"])) + "\n")
    print("DONE", len(cells), "cells,", sum(map(redo, cells)), "rerun", flush=True)
