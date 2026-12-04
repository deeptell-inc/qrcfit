"""Convergence and consistency checks of the simulated models. Writes $QRCFIT_RESULTS/model_checks.jsonl (one record
per job, resumable). Sections (run all, or name some on the command line after the worker count):
  split   : dissipative spin reservoirs, sequential channel (k = 1, the map) against k = 2, 4, 8(, 16) substeps, and
            against the exact Lindblad propagator for one configuration (4^6-dimensional Liouville space)
  replay  : projective-readout replay: features and test error when every step is re-run from the initial state over
            the last W inputs only (W = 10, 30, 100; 300 for the Kerr delay line), against the full-history run of the map
  kerr    : quantum Kerr delay line: Fock cutoff refinement, interpolation-grid refinement of the continuous drive
            (65 against 129 nodes), chi = 0 against the mean-field model (exact for the three moments at chi = 0),
            the tuned draws of tune_qkerr.json at 32 Fock levels, and the Fock cutoff of the single- and two-mode reservoirs
  weakeq  : six-qubit zz readout, projective with same-shot covariance (S = 1e4, W = 30) for comparison with the online
            weak readout at the equal expenditure S = 3e5, W = 1 (those cells are in map.jsonl)
Usage: python scripts/model_checks.py [workers] [sections...]"""
import json, os, sys
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from qrcfit.tasks import get_task
from qrcfit.reservoirs import SpinReset, SpinHamEnc, KerrDelayQ, KerrCV, TwoModeCV, quantum_configs
from qrcfit.evaluate import fit_predict, shot_curve

ROOT = os.environ.get("QRCFIT_RESULTS") or os.path.join(HERE, "..", "results")
OUT = os.path.join(ROOT, "model_checks.jsonl")
SPIN = {  # name -> (class, kwargs) exactly as in qrcfit.reservoirs.quantum_configs
    "spin_reset_rand_N6_z": (SpinReset, dict(N=6, kind="random", jt=1.0, V=1, readout="z")),
    "spin_reset_chain_N6_z": (SpinReset, dict(N=6, kind="chain", jt=1.0, V=1, readout="z")),
    "spin_reset_rand_N6_zz": (SpinReset, dict(N=6, kind="random", jt=1.0, V=1, readout="z+zz")),
    "spin_reset_rand_N8_z": (SpinReset, dict(N=8, kind="random", jt=1.0, V=1, readout="z")),
    "spin_reset_rand_N6_z_T1": (SpinReset, dict(N=6, kind="random", jt=1.0, V=1, readout="z", T1=5.0, T2=5.0)),
    "spin_hamenc_rand_N6_xyz_V5": (SpinHamEnc, dict(N=6, kind="random", jt=1.0, V=5, readout="xyz", T1=3.0, T2=2.0)),
    "spin_hamenc_chain_N6_xyz_V5": (SpinHamEnc, dict(N=6, kind="chain", jt=1.0, V=5, readout="xyz", T1=3.0, T2=2.0)),
    "spin_hamenc_rand_N6_xyz_V5_noT": (SpinHamEnc, dict(N=6, kind="random", jt=1.0, V=5, readout="xyz")),
    "spin_hamenc_rand_N6_xyz_V10_weakT": (SpinHamEnc, dict(N=6, kind="random", jt=1.0, V=10, readout="xyz", T1=30.0, T2=10.0, amp=np.pi / 4)),
}
TASKS = ["narma10", "narma20", "mc30", "mg10"]


def make(name, seed, **extra):
    cls, kw = SPIN[name]
    return cls(seed=seed, **kw, **extra)


def dev(X, Xref, task):
    """Largest feature deviation over the scored steps (train and test), in units of the feature's spread."""
    sl = slice(task["washout"], None)
    return float(np.max(np.abs(X[sl] - Xref[sl]) / np.maximum(Xref[sl].std(0), 1e-12)))


def job_split(name, tn, seed, ks=(1, 2, 4, 8)):
    t = get_task(tn, seed, False)
    X = {k: make(name, seed, substeps=k).run(t["u"])[0] for k in ks}
    kmax = max(ks)
    rec = dict(nmse={k: fit_predict(X[k], t) for k in X}, dev_vs_finest={k: dev(X[k], X[kmax], t) for k in X if k != kmax})
    if name == "spin_reset_rand_N6_z_T1" and tn == "narma10" and seed == 0:  # anchor: k -> infinity is the exact propagator
        Xe = make(name, seed, exact_lindblad=True).run(t["u"])[0]
        rec["exact"] = dict(nmse=fit_predict(Xe, t), dev_k1=dev(X[1], Xe, t), dev_finest=dev(X[kmax], Xe, t))
    return rec


def run_replay(R, u, W):
    T = len(u); d = 2 ** R.Nt; X = np.zeros((T, R.F)); k = len(R.obs)
    for t in range(T):
        rho = np.zeros((d, d), complex); rho[0, 0] = 1
        for s in range(max(0, t - W + 1), t + 1):
            rho = R._encode(rho, u[s])
            for v in range(R.V):
                rho = R._evolve(rho)
                if s == t:
                    X[t, v * k:(v + 1) * k] = R._measure(rho)[0]
    return X


def job_replay(name, tn, seed, Ws):
    t = get_task(tn, seed, False); R = make(name, seed)
    Xf, V = R.run(t["u"])
    rec = dict(full=dict(nmse=fit_predict(Xf, t), nmse_1e4=shot_curve(Xf, V, t, np.random.default_rng(seed + 7), [1e4])[1e4]))
    for W in Ws:
        Xw = run_replay(R, t["u"], W)
        rec[f"W{W}"] = dict(nmse=fit_predict(Xw, t), nmse_1e4=shot_curve(Xw, V, t, np.random.default_rng(seed + 7), [1e4])[1e4], dev=dev(Xw, Xf, t))
    return rec


# name -> KerrDelayQ parameters as in quantum_configs, plus the refined Fock cutoff "dref" used for the check
KERR = {"D30_chi0.3": dict(chi=0.3, kappa=0.05, eps0=0.5, dim=16, dref=32), "D30_chi1": dict(chi=1.0, kappa=0.05, eps0=0.5, dim=16, dref=32),
        "D30_chi0.1_bright": dict(chi=0.1, kappa=0.05, eps0=1.5, dim=32, dref=40),
        "D30_chi0": dict(chi=0.0, kappa=0.05, eps0=0.5, dim=16, dref=32)}  # chi = 0: the map uses the closed form; here the Fock-space code is run (fock=True) as a control


def meanfield(R, chi, kappa, eps0, u, dt=0.005):  # the mean-field model of scripts/kerr_twin.py
    D = R.D; T = len(u); al = np.zeros(D, complex); X = np.zeros((T, 3 * D))
    for t in range(T):
        inp = float(np.clip(np.mean(u[t]), 0, 1)); al = np.roll(al, 1); eps = eps0 * inp * R.mask
        for _ in range(int(round(1 / dt))):
            f = lambda a: -2j * chi * np.abs(a) ** 2 * a - 0.5 * kappa * a + eps
            k1 = f(al); al = al + dt * f(al + 0.5 * dt * k1)
        X[t] = np.stack([np.sqrt(2) * al.real, np.sqrt(2) * al.imag, np.abs(al) ** 2], 1).reshape(-1)
    return X


def job_kerr(name, tn, seed):
    t = get_task(tn, seed, False); p = dict(KERR[name]); d0 = p.pop("dim"); dr = p.pop("dref")
    R = {k: KerrDelayQ(D=30, dim=dim, levels=levels, seed=seed, fock=True, **p) for k, (dim, levels) in dict(map=(d0, 129), grid65=(d0, 65), dref=(dr, 129)).items()}
    X = {k: r.run(t["u"])[0] for k, r in R.items()}
    rec = dict(nmse={k: fit_predict(x, t) for k, x in X.items()}, dev=dict(grid65=dev(X["grid65"], X["map"], t), dref=dev(X["map"], X["dref"], t)),
               dims=[d0, dr], max_photon=float(X["dref"][:, 2::3].max()))
    if p["chi"] == 0.0:  # linear control: the mean field is exact for the three moments (KerrDelayQ orders features per pulse (x, p, n); same order here)
        Xm = meanfield(R["map"], p["chi"], p["kappa"], p["eps0"], t["u"])
        rec["meanfield"] = dict(nmse=fit_predict(Xm, t), dev_map=dev(X["map"], Xm, t), dev_dref=dev(X["dref"], Xm, t))
    return rec


def job_kerr_tuned(tn, seed, D, params):
    """The draw selected by scripts/tune_qkerr.py (16 Fock levels) re-simulated with 32 levels."""
    t = get_task(tn, seed, False); chi, kappa, eps0 = params
    rng = np.random.default_rng(seed + 777)  # replay the search of scripts/tune_qkerr.py to recover the selected draw (it sets the mask seed)
    draws = [(10 ** rng.uniform(-1.5, 0.5), 10 ** rng.uniform(-1.7, -0.3), 10 ** rng.uniform(-0.7, 0.3)) for _ in range(20)]
    b = int(np.argmin([abs(d[0] - chi) + abs(d[1] - kappa) + abs(d[2] - eps0) for d in draws])); assert np.allclose(draws[b], params)
    run = lambda dim: KerrDelayQ(D=D, chi=chi, kappa=kappa, eps0=eps0, dim=dim, seed=seed * 100 + b).run(t["u"])[0]
    X0 = run(16); Xd = run(32)
    return dict(nmse=dict(map=fit_predict(X0, t), dref=fit_predict(Xd, t)), dev=dict(dref=dev(X0, Xd, t)), max_photon=float(Xd[:, 2::3].max()), params=params)


CVKW = {"cv_kerr_chi0.3": (KerrCV, dict(chi=0.3)), "cv_kerr_chi1_V4": (KerrCV, dict(chi=1.0, V=4)),  # as in quantum_configs
        "cv2_cascade_kerr0.5_moments": (TwoModeCV, dict(chi=0.5, coupling="cascade", readout="moments"))}  # chi = 0 configurations are closed forms without a cutoff


def job_cvdim(name, tn, seed, dref):
    """Fock-cutoff check of the single-mode (20 levels) and two-mode (8 levels per mode) reservoirs: same configuration with dref levels."""
    t = get_task(tn, seed, False); cls, kw = CVKW[name]
    R0 = cls(seed=seed, **kw); X0 = R0.run(t["u"])[0]; Xd = cls(seed=seed, dim=dref, **kw).run(t["u"])[0]
    return dict(nmse=dict(map=fit_predict(X0, t), dref=fit_predict(Xd, t)), dev=dict(dref=dev(X0, Xd, t)), dims=[R0.dim, dref])


def job_replay_cv(name, tn, seed, Ws):
    """Replay check for the continuous-variable reservoirs: every step re-run from vacuum over the last W inputs."""
    t = get_task(tn, seed, False); R = quantum_configs()[name](seed); u = t["u"]
    Xf, V = R.run(u)
    rec = dict(full=dict(nmse=fit_predict(Xf, t), nmse_1e4=shot_curve(Xf, V, t, np.random.default_rng(seed + 7), [1e4])[1e4]))
    for W in Ws:
        Xw = np.array([R.run(u[max(0, s - W + 1):s + 1])[0][-1] for s in range(len(u))])
        rec[f"W{W}"] = dict(nmse=fit_predict(Xw, t), nmse_1e4=shot_curve(Xw, V, t, np.random.default_rng(seed + 7), [1e4])[1e4], dev=dev(Xw, Xf, t))
    return rec


def job_weakeq(tn, seed):
    t = get_task(tn, seed, False)
    X, C = SpinReset(6, "random", 1.0, 1, "z+zz", seed=seed, shotcov=True).run(t["u"])  # projective, same-shot covariance
    Vd = np.einsum("tii->ti", C)
    c_cov = shot_curve(X, C, t, np.random.default_rng(seed + 7), [1e4, 1e5, 1e6])
    c_ind = shot_curve(X, Vd, t, np.random.default_rng(seed + 7), [1e4, 1e5, 1e6])
    return dict(projective_cov={f"{S:.0e}": v for S, v in c_cov.items()}, projective_indep={f"{S:.0e}": v for S, v in c_ind.items()}, exact=fit_predict(X, t))


def jobs(sections):
    J = []
    if "weakeq" in sections:
        J += [("weakeq", job_weakeq, (tn, s)) for tn in ["narma10", "narma20", "mg10", "mg20", "mc30", "xor", "xprod", "lorenz_uni"] for s in range(3)]
    if "kerr" in sections:  # keys carry the section name: kerrc (continuous-drive model)
        J += [("kerrc", job_kerr, (c, tn, s)) for c in KERR for tn in ["narma10", "mg10", "mc30", "xor_n5"] for s in range(2 if "bright" in c else 3)]  # bright: 40-level reference runs are slow
        J += [("cvdim", job_cvdim, (c, tn, s, 40 if c.startswith("cv_kerr") else 12)) for c in CVKW for tn in ["narma10", "mg10"] for s in range(2)]
        tq_path = os.path.join(ROOT, "tune_qkerr.json")
        if os.path.exists(tq_path):
            tq = json.load(open(tq_path))
            J += [("kerrc_tuned", job_kerr_tuned, (tn, s, D, tq[f"{tn}|D{D}|s{s}"]["params"])) for D in (30, 100) for tn in ["narma10", "mg10", "mc30", "xor_n5"] for s in range(3)]
    if "split" in sections:  # job cost = sum(ks) map runs
        J += [("split", job_split, ("spin_reset_rand_N6_z_T1", tn, s, (1, 2, 4, 8, 16))) for tn in TASKS for s in range(3)]
        J += [("split", job_split, (c, tn, s)) for c in ["spin_hamenc_rand_N6_xyz_V5", "spin_hamenc_chain_N6_xyz_V5"] for tn in ["narma10", "mg10", "mc30"] for s in range(2)]
        J += [("split", job_split, ("spin_hamenc_rand_N6_xyz_V10_weakT", tn, 0, (1, 2, 4))) for tn in ["narma10", "mg10"]]
    if "replay" in sections:  # job cost = sum(Ws) map runs
        J += [("replay", job_replay, (c, tn, s, (10, 30, 100))) for c in ["spin_reset_rand_N6_z", "spin_reset_chain_N6_z", "spin_reset_rand_N6_zz", "spin_hamenc_rand_N6_xyz_V5_noT"] for tn in TASKS for s in range(3)]
        J += [("replay", job_replay, (c, tn, s, (30,))) for c in ["spin_reset_rand_N8_z", "spin_reset_rand_N6_z_T1"] for tn in TASKS for s in range(3)]
        J += [("replay", job_replay, ("spin_hamenc_rand_N6_xyz_V5", tn, s, (30,))) for tn in ["narma10", "mg10", "mc30"] for s in range(2)]
        J += [("replay", job_replay_cv, (c, tn, s, (30, 100))) for c in ["cv_gauss_N4", "cv_kerr_chi0.3"] for tn in ["narma10", "mg10"] for s in range(2)]
        J += [("replay", job_replay_cv, ("qkerr_delay_D30_chi0.3", tn, s, (30, 100, 300))) for tn in ["narma10", "mg10"] for s in range(2)]
    return J


if __name__ == "__main__":
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    sections = sys.argv[2:] or ["split", "replay", "kerr", "weakeq"]
    done = set()
    if os.path.exists(OUT):
        done = {json.loads(l)["key"] for l in open(OUT)}
    with ProcessPoolExecutor(workers) as ex, open(OUT, "a") as fo:
        futs = {}
        for sec, fn, args in jobs(sections):
            key = sec + "|" + "|".join(str(a) for a in args[:3])
            if key not in done:
                futs[ex.submit(fn, *args)] = (sec, key)
        for f in as_completed(futs):
            sec, key = futs[f]; rec = dict(section=sec, key=key, **f.result())
            fo.write(json.dumps(rec) + "\n"); fo.flush(); print(key, json.dumps({k: v for k, v in rec.items() if k in ("nmse", "dev", "dev_vs_finest")})[:300], flush=True)
    print("DONE")
