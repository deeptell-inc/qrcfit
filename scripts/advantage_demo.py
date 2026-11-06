"""Minimal runnable demo of the one setting in the map where quantum reservoir computing wins on both axes:
oracle-input Forrelation with a fresh random pair (f_t, g_t) at every step (tasks.forrelation_random_stream).

  1. circuit check  : gate-level statevector simulation of the 2-query Hadamard-test circuit at n=6; asserts
                      P(accept) = (1+Phi)/2 against the defining double sum.
  2. scaling        : per-step RMS error of Phi_hat. Quantum: M shots (2M queries). Classical: the sqrt(N)
                      all-pairs estimator at Q queries. Q_match = classical queries reaching the quantum error
                      (log-log interpolation on the Q grid).
  3. reservoir task : one full stream at n=16; the quantum p_hat(m) stream and the classical Phi_hat(Q) streams
                      get the same tuned readout (readout_best); test NMSE on the targets
                      [Phi_t, hidden YES/NO state, NARMA-type memory of Phi].
Outputs: results/apps/advantage_demo.md/.png/.json.   Usage: python scripts/advantage_demo.py [n ...]
The quantum side is emulated classically (exact P(accept) from one FWHT, then binomial shots): the query
counts are those of a device, the wall-clock time of this script is not.
"""
import json, os, sys
from functools import reduce
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from qrcfit.tasks import forrelation_random_stream
from qrcfit.forrelation import classical_estimates, ForrelationQRC, _parity
from qrcfit.baselines import forr_classical_stream

OUT = os.path.join(os.path.dirname(__file__), "..", "results", "apps")
os.makedirs(OUT, exist_ok=True)
M = 100                                     # quantum shots per step (2 oracle queries each)
QS = [200, 632, 2000, 6325, 20000, 63246]   # classical oracle queries per step


def circuit_check(n=6, seed=0):
    """Control qubit + n-qubit register as explicit matrices. Returns (Phi from the definition, P(accept))."""
    rng = np.random.default_rng(seed); N = 1 << n
    H1 = np.array([[1, 1], [1, -1]]) / np.sqrt(2); Hn = reduce(np.kron, [H1] * n); Z = np.zeros((N, N))
    f = 1.0 - 2.0 * rng.integers(0, 2, N); g = np.where(Hn @ f >= 0, 1.0, -1.0)   # a YES pair
    psi = np.zeros(2 * N); psi[0] = 1                                # |0>_c |0^n>
    psi = np.kron(H1, Hn) @ psi                                      # Hadamard on every qubit
    psi = np.block([[Hn @ np.diag(f), Z], [Z, np.diag(g)]]) @ psi    # c=0: query f, then H^n;  c=1: query g
    psi = np.kron(H1, np.eye(N)) @ psi                               # Hadamard on the control
    p_acc = float(np.sum(psi[:N] ** 2))                              # P(control = 0)
    x = np.arange(N)
    phi = float(f @ (1 - 2 * _parity(x[:, None] & x[None, :])) @ g) / N ** 1.5
    assert abs(p_acc - (1 + phi) / 2) < 1e-12, (p_acc, phi)
    return phi, p_acc


def scaling(ns, seed=0):
    rows = []
    for n in ns:
        task = forrelation_random_stream(n, T_train=200, T_test=100, seed=seed); phi = task["phi"]
        rng = np.random.default_rng(seed + 7)
        rmse = lambda est: float(np.sqrt(np.mean((est - phi) ** 2)))
        eq = rmse(2 * rng.binomial(M, (1 + phi) / 2) / M - 1)
        ec = [rmse(classical_estimates(task, "pairs", Q, rng)) for Q in QS]
        # classical error falls with Q; beyond the grid the match is reported as inf
        qm = float(np.exp(np.interp(-np.log(eq), -np.log(ec), np.log(QS)))) if ec[-1] <= eq else np.inf
        rows.append(dict(n=n, N=1 << n, rmse_quantum=eq, rmse_classical=dict(zip(QS, ec)), q_match=qm, ratio=qm / (2 * M)))
        print(f"n={n:2d} N={1 << n:8d} quantum({2 * M} q) rmse {eq:.3f} | classical rmse " + " ".join(f"{e:.3f}" for e in ec)
              + f" | Q_match {qm:.0f} = {qm / (2 * M):.0f}x", flush=True)
    return rows


def reservoir_task(n=16, seed=0):
    task = forrelation_random_stream(n, seed=seed)
    q = ForrelationQRC(seed).shot_curve_task(task, [1e2, 1e3])
    from qrcfit.baselines import readout_best
    c = {Q: readout_best(forr_classical_stream(task, "pairs", Q, seed), task, seed)[0] for Q in (200, 2000, 20000)}
    return dict(n=n, quantum={int(2 * m): v for m, v in q.items()}, classical=c)


if __name__ == "__main__":
    ns = [int(a) for a in sys.argv[1:]] or [10, 12, 14, 16, 18]
    phi, p_acc = circuit_check()
    print(f"circuit check (n=6): Phi = {phi:.4f}, P(accept) = {p_acc:.4f} = (1+Phi)/2", flush=True)
    rows = scaling(ns)
    res = reservoir_task()
    json.dump(dict(shots=M, scaling=rows, reservoir=res), open(os.path.join(OUT, "advantage_demo.json"), "w"), indent=1)

    L = ["# Advantage demo: fresh-random-pair Forrelation stream (the both-axes win of the map)", "",
         f"Circuit check (n=6, gate-level): Phi = {phi:.4f}, P(accept) = {p_acc:.4f} = (1+Phi)/2.", "",
         f"## Scaling: per-step RMS error of the Phi estimate (quantum: {M} shots = {2 * M} queries; 1 seed, 400 steps)", "",
         "| n | N | quantum, 200 queries | " + " | ".join(f"classical Q={Q}" for Q in QS) + " | classical queries matching quantum | ratio |",
         "|---|---|---|" + "---|" * (len(QS) + 2)]
    for r in rows:
        L.append(f"| {r['n']} | {r['N']} | {r['rmse_quantum']:.3f} | " + " | ".join(f"{e:.3f}" for e in r["rmse_classical"].values())
                 + f" | {r['q_match']:.0f} | {r['ratio']:.0f}× |")
    L += ["", f"## Reservoir task at n={res['n']} (test NMSE, same tuned readout on every stream; 1 seed)", "",
          "| feature stream | queries/step | NMSE |", "|---|---|---|"]
    L += [f"| quantum 2-query circuit | {Q} | {v:.4f} |" for Q, v in res["quantum"].items()]
    L += [f"| classical all-pairs estimator | {Q} | {v:.4f} |" for Q, v in res["classical"].items()]
    L += ["", "Query model only: the cost of implementing the oracles is not counted, and the quantum side is emulated "
          "(one FWHT per step). 10-seed versions of these cells are in `results/forr_matched.md`."]
    open(os.path.join(OUT, "advantage_demo.md"), "w").write("\n".join(L) + "\n")

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 4))
    Ns = np.array([r["N"] for r in rows], float)
    a1.loglog(Ns, [2 * M] * len(rows), "o-", label="quantum (2-query circuit)")
    a1.loglog(Ns, [r["q_match"] for r in rows], "s-", label="classical, same error")
    a1.loglog(Ns, rows[0]["q_match"] * np.sqrt(Ns / Ns[0]), ":", color="gray", label="∝ √N")
    a1.set_xlabel("size of the black box N"); a1.set_ylabel("questions (oracle queries) per step")
    a1.set_title("Questions needed for the same error"); a1.legend(fontsize=8)
    a2.loglog(list(res["quantum"]), list(res["quantum"].values()), "o-", label="quantum (2-query circuit)")
    a2.loglog(list(res["classical"]), list(res["classical"].values()), "s-", label="classical (all-pairs estimator)")
    a2.set_xlabel("questions (oracle queries) per step"); a2.set_ylabel("prediction error (NMSE)")
    a2.set_title(f"Reservoir task, N = 2^{res['n']}"); a2.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "advantage_demo.png"), dpi=150)
    print("\n".join(L))
