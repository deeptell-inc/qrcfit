# results/ inventory (v0.2.0)

| file | produced by | content |
|---|---|---|
| `map.jsonl` | `scripts/run_map.py`, `scripts/extend_seeds.py` | one JSON line per (config, task, seed): feature count F, NMSE at shots {1e2..1e6, 3e5, inf}, selected and retrospective-minimum classical references, simulation time; 3675 cells |
| `baselines.json` | `scripts/run_map.py` | tuned classical baselines per task and seed: validation and test NMSE of every candidate, feature count, family, size (and query budget / readout for Forrelation tasks, including the exhaustive 2N-query read) |
| `map.md`, `map.png` | `scripts/make_report.py` | all win criteria (A, a, S*, W, M*, ★, ◆) per pair; three-panel heatmap |
| `forr_matched.md` | `scripts/forr_report.py` | Forrelation tasks at matched query budgets, ✚ criterion, 10 seeds with IQR |
| `presubmission.md` | `scripts/presub_report.py` | √N trend of the classical query count, plus the Kerr and known-f reports below |
| `kerr_twin.json`, `kerr_twin.md` | `scripts/kerr_twin.py` | quantum Kerr delay line vs mean-field twin at identical parameters, 10 seeds |
| `tune_qkerr.json`, `tune_qkerr.md` | `scripts/tune_qkerr.py` | tuned quantum Kerr delay line vs tuned semiclassical delay line at matched depth, 10 seeds |
| `tune_meanfield.json` | `scripts/tune_meanfield.py` | tuned mean-field twin of the quantum Kerr delay line |
| `forr_knownf.json` | `scripts/forr_knownf.py` | known-f importance-sampling estimator on the fixed-f families |
| `forr_mm_attack.json` | `scripts/forr_mm_attack.py` | adaptive attack on unmasked and masked Maiorana–McFarland pairs |
| `model_checks.jsonl` | `scripts/model_checks.py` | one record per check: integrator splitting, replay length, Fock cutoff and drive convergence, weak readout at equal expenditure |
| `tuning_sensitivity.md` | `scripts/tuning_sensitivity.py` | ESN NMSE with 20 vs 50 tuning draws |
| `apps/` | `scripts/apps_demo.py`, `scripts/advantage_demo.py` | drift-monitoring demo (black-box vs white-box), exponential-sum scaling demo, one-minute demo of the winning setting |
