# Advantage demo: fresh-random-pair Forrelation stream (the both-axes win of the map)

Circuit check (n=6, gate-level): Phi = 0.7812, P(accept) = 0.8906 = (1+Phi)/2.

## Scaling: per-step RMS error of the Phi estimate (quantum: 100 shots = 200 queries; 1 seed, 400 steps)

| n | N | quantum, 200 queries | classical Q=200 | classical Q=632 | classical Q=2000 | classical Q=6325 | classical Q=20000 | classical Q=63246 | classical queries matching quantum | ratio |
|---|---|---|---|---|---|---|---|---|---|---|
| 10 | 1024 | 0.083 | 0.356 | 0.129 | 0.051 | 0.026 | 0.012 | 0.007 | 1084 | 5× |
| 12 | 4096 | 0.084 | 0.658 | 0.195 | 0.076 | 0.031 | 0.014 | 0.008 | 1771 | 9× |
| 14 | 16384 | 0.082 | 1.230 | 0.430 | 0.138 | 0.048 | 0.017 | 0.008 | 3543 | 18× |
| 16 | 65536 | 0.083 | 2.429 | 0.796 | 0.252 | 0.083 | 0.027 | 0.010 | 6303 | 32× |
| 18 | 262144 | 0.084 | 5.297 | 1.578 | 0.517 | 0.165 | 0.053 | 0.018 | 12592 | 63× |

## Reservoir task at n=16 (test NMSE, same tuned readout on every stream; 1 seed)

| feature stream | queries/step | NMSE |
|---|---|---|
| quantum 2-query circuit | 200 | 0.0109 |
| quantum 2-query circuit | 2000 | 0.0047 |
| classical all-pairs estimator | 200 | 1.0275 |
| classical all-pairs estimator | 2000 | 0.1597 |
| classical all-pairs estimator | 20000 | 0.0051 |

Query model only: the cost of implementing the oracles is not counted, and the quantum side is emulated (one FWHT per step). 10-seed versions of these cells are in `results/forr_matched.md`.
