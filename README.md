# qrcfit — a resource map of quantum reservoir computing against tuned classical baselines

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23589289.svg)](https://doi.org/10.5281/zenodo.23589289)

Archived snapshots (code, results and manuscript PDF): all versions https://doi.org/10.5281/zenodo.23589289 (resolves to
the latest); earlier snapshots v0.1.1 10.5281/zenodo.23663395 and v0.1.0 10.5281/zenodo.23589290. This tree is v0.2.0.

Companion code and data for *"Resource map of quantum reservoir computing against tuned classical baselines"*
(manuscript sources not included in this repository). The package evaluates 57 quantum reservoir configurations on
49 tasks (23 with classical or quantum input, 26 with oracle input) against classical baselines that receive the
same tuning budget and the same readout and are selected on validation data, counting measurement shots, oracle
queries and experiment restarts explicitly. `results/map.jsonl` holds 3675 cells.

**Headline (v0.2.0).** All statements are limited to the configurations and tuning budgets tested.

- *Classical- and quantum-input tasks.* No configuration is below the validation-selected classical model in every
  seed (0 of 989 configuration×task pairs; 64 pairs have ten seeds, 925 have three). 21 pairs beat the classical
  model of equal readout size; none of them also meets the shot and classical-size conditions (★ 0). The closest
  pairs are few-photon Kerr delay lines on the two few-data tasks, ahead in up to 8 of 10 seeds with exact
  expectation values.
- *Shot noise.* Every expectation-value readout, spin or continuous-variable, loses accuracy at the 3×10⁵
  shot-operation budget in the cells where it is accurate with exact expectations.
- *Kerr delay line.* It is level with or ahead of its mean-field twin at identical and at tuned parameters, and level
  with the tuned semiclassical delay line.
- *Oracle-input Forrelation tasks.* The fixed 2-query circuit beats every implemented black-box classical estimator
  at up to ten times its query count, in every one of ten seeds, on 8 of 26 tasks: fresh uniform random pairs at
  n = 16, 18, 20, affine-masked Maiorana–McFarland pairs at n = 14, 16, unmasked Maiorana–McFarland pairs at n = 16
  and Kloosterman pairs at n = 18, 20. The query count at which the all-pairs sampling estimator matches the circuit
  grows roughly as √N; reading both tables (2N queries) is exact and is in the rival set whenever it fits the
  budget. No lower bound is proved for these ensembles. The structured families fall to classical shortcuts
  outside the black-box set (a degree-2 learning attack on Gold pairs, an adaptive attack on unmasked
  Maiorana–McFarland pairs, known-f importance sampling on public Kloosterman pairs, amortised reading of a fixed
  f), which leaves the fresh random and masked pairs as the winning cells.

## Layout

| path | content |
|---|---|
| `qrcfit/tasks.py` | task generators (NARMA, Mackey–Glass, Lorenz, memory capacity, cross-time products, delayed XOR, noisy variants, quantum-input collision-model streams, Forrelation oracle streams) |
| `qrcfit/reservoirs.py` | exact density-matrix / covariance simulators: spin qubit-reset, Hou-style Hamiltonian encoding, pseudomode embedding, weak measurement, Gaussian CV, single/two-mode Kerr, quantum Kerr delay line, tuned variants |
| `qrcfit/forrelation.py` | GF(2^n) tables, Kloosterman and Gold pairs, two-FWHT Forrelation, query-limited classical estimators (naive, √N all-pairs, degree-2 ANF attack, white-box, known-f importance sampling), Forrelation feature map, drift-monitoring task, fresh-pair regeneration |
| `scripts/forr_knownf.py`, `scripts/forr_mm_attack.py`, `scripts/tune_meanfield.py` | white-box known-f attack on the fixed-f tasks; adaptive attack on unmasked Maiorana–McFarland pairs; tuned ODE mean-field twin of the quantum Kerr delay line |
| `qrcfit/baselines.py` | tuned classical baselines (echo-state networks, polynomial NARX, semiclassical Kerr delay line) and the shared readout tuner |
| `qrcfit/evaluate.py` | ridge readout with validation-tuned regularisation, NMSE, finite-shot emulation |
| `scripts/run_map.py`, `scripts/extend_seeds.py` | build `results/map.jsonl` (resumable, parallel); extend the pairs in `scripts/ten_seed_pairs.txt` to ten seeds |
| `scripts/refresh_map.py` | re-derive an existing map against changed baselines and rerun selected configurations into another results directory |
| `scripts/model_checks.py` | model checks behind the manuscript appendix: integrator splitting, replay length, Fock cutoff and drive convergence, weak readout at equal expenditure (`results/model_checks.jsonl`) |
| `scripts/make_report.py` | recomputes all win criteria and writes `results/map.md`, `results/map.png` |
| `scripts/forr_report.py`, `scripts/presub_report.py` | matched-query tables for the Forrelation tasks and the pre-submission aggregate |
| `scripts/kerr_twin.py`, `scripts/tune_qkerr.py` | quantum Kerr delay vs mean-field twin; equal-tuning-effort test |
| `scripts/apps_demo.py`, `scripts/tuning_sensitivity.py` | application demos; classical tuning-budget sensitivity |
| `scripts/advantage_demo.py`, `docs/advantage_explainer_ja.md` | one-minute demo of the winning setting (gate-level circuit check, √N query scaling, reservoir task at N = 2^16) and its general-audience explainer (Japanese) |
| `scripts/paper_figures.py`, `scripts/feasibility_units.py` | the four manuscript figures, the generated tables and `numbers.json` (every quoted number with its source file) from `results/`, written to a `paper/` directory they create; physical-unit feasibility estimate |
| `results/` | all raw cells, baselines, tables and figures used in the manuscript (see `results/README.md`) |
| `tests/` | smoke tests (`python -m pytest tests -q`, ~5 s) |

## Reproduction

```bash
pip install -e .            # numpy, scipy, matplotlib; Python >= 3.10
python -m pytest tests -q   # 16 tests
bash scripts/reproduce_all.sh   # full pipeline, several hours on 12 cores; see the script for the stage list
```

Every stage is resumable: `run_map.py` skips cells already present in `results/map.jsonl`, and classical
baselines are cached per task and seed in `results/baselines.json`. To rebuild only the tables and figures
from the shipped results:

```bash
python scripts/make_report.py && python scripts/forr_report.py && python scripts/presub_report.py && python scripts/paper_figures.py
```

Every script reads and writes `results/` unless `QRCFIT_RESULTS=<dir>` is set. The manuscript figures use the
single-column layout: `QRCFIT_NARROW=1 python scripts/paper_figures.py`.

## Accounting rule (what "win" means)

- **Model selection**: every classical candidate is selected by its validation error and reported by its test error; the retrospective minimum over test errors is kept in `results/baselines.json` for comparison. A pair counts as a win only if the inequality holds in every seed.
- **A**: quantum NMSE with exact expectations below the selected classical model of any size.
- **a**: below the selected classical model with no more readout features than the quantum one.
- **S\***: smallest shot count reaching a/A; **W**: experiment restarts per step (30 for projective readout, 1 for online weak measurement or the memoryless Forrelation circuit); shot-ops = S\*·W.
- **★**: a, shot-ops ≤ 3×10⁵, and the ESN size needed to match the quantum exact-expectation NMSE is ≥ 10× the quantum feature count (or unreachable up to 1000 nodes). Not evaluated on oracle tasks (their classical side is query-budgeted, not size-budgeted).
- **✚** (Forrelation tasks): quantum at 2m oracle queries beats every implemented black-box classical estimator using ≤ 20m queries, at m = 10² and 10³, in every seed. The exhaustive read of both tables (2N queries, exact) is one of these estimators whenever 2N ≤ 20m.

Definitions are implemented in `scripts/make_report.py` and `scripts/forr_report.py`; changing them and rerunning the two scripts re-derives every table from the raw cells.

## Environment used for the shipped results

Python 3.13.9, numpy 2.2.6, scipy 1.17.1, matplotlib 3.10.6, macOS 27 (Apple silicon), 16 cores. Seeds: 3 per
pair for classical- and quantum-input tasks (10 for the 64 pairs in `scripts/ten_seed_pairs.txt`), 10 for the 26 oracle-input tasks; all random streams are seeded.

## License

MIT (see `LICENSE`). Please cite the manuscript and the Zenodo archive (`CITATION.cff`, DOI 10.5281/zenodo.23589289).
