import numpy as np
from qrcfit.tasks import narma, memory_capacity
from qrcfit.reservoirs import SpinReset, SpinHamEnc, SpinQInput, GaussianCV, KerrCV, TwoModeCV, KerrDelayQ, _local_kraus, _relax_kraus, _weak_kraus
from qrcfit.tasks import quantum_input, with_noise, cross_products
from qrcfit.evaluate import fit_predict, shot_curve
from qrcfit.baselines import tune


def test_trace_and_hermiticity_preserved():
    for R in [SpinReset(4, "random", 1.0, 2, "z+zz", T1=3.0, T2=2.0), SpinHamEnc(4, "chain", 1.0, 2, "xyz", T1=3.0, T2=2.0)]:
        rho = np.zeros((16, 16), complex); rho[0, 0] = 1
        for u in [0.1, 0.7, 0.3]:
            rho = R._encode(rho, u); rho = R._evolve(rho)
        assert abs(np.trace(rho) - 1) < 1e-10 and np.allclose(rho, rho.conj().T)
        assert np.linalg.eigvalsh(rho).min() > -1e-10


def test_kraus_is_cptp():
    Ks = _relax_kraus(2.0, 1.5, 0.3)
    S = sum(K.conj().T @ K for K in Ks)
    assert np.allclose(S, np.eye(2))


def test_spin_reset_has_memory_and_kerr_is_normalised():
    t = memory_capacity(10, T_train=300, T_test=150)
    X, V = SpinReset(5, "random").run(t["u"])
    assert fit_predict(X, t) < 0.9  # some linear memory beyond the trivially present current input
    k = KerrCV(chi=0.5, dim=12, levels=8)
    X, V = k.run(t["u"][:50])
    assert np.all(np.isfinite(X)) and np.all(V >= 0)


def test_shot_noise_monotone_and_baseline_runs():
    t = narma(5, T_train=300, T_test=150)
    X, V = GaussianCV(4).run(t["u"])
    c = shot_curve(X, V, t, np.random.default_rng(0), shots=[1e2, 1e6, np.inf])
    assert c[1e2] >= c[np.inf] - 1e-9
    nm, F, val = tune(t, "esn", 30, 3, 0)
    assert 0 < nm < 1.0 and F == 30 and val > 0


def test_exact_lindblad_matches_trotter_kraus_for_small_dt():
    a = SpinReset(3, "random", 0.05, 1, "xyz", T1=2.0, T2=1.5, seed=1)   # exact superoperator path
    b = SpinReset(3, "random", 0.05, 1, "xyz", T1=2.0, T2=1.5, seed=1); b.P = None  # Trotter-Kraus path
    rho = np.zeros((8, 8), complex); rho[0, 0] = 1
    ra = rb = a._encode(rho, 0.4)
    for _ in range(3):
        ra, rb = a._evolve(ra), b._evolve(rb)
    assert abs(np.trace(ra) - 1) < 1e-10 and np.abs(ra - rb).max() < 5e-3  # Trotter split error only; single-qubit channels agree to 1e-16


def test_wave2_pseudomode_and_quantum_input_preserve_trace():
    R = SpinReset(4, "random", 1.0, 1, "z+zz", pm=dict(g=0.5, T1=5.0))
    assert R.Nt == 5 and R.F == 4 + 6
    rho = np.zeros((32, 32), complex); rho[0, 0] = 1
    for u in [0.2, 0.9]:
        rho = R._evolve(R._encode(rho, u))
    assert abs(np.trace(rho) - 1) < 1e-10 and np.linalg.eigvalsh(rho).min() > -1e-10
    t = quantum_input(T_train=60, T_test=30, access="local")
    assert t["u"].shape[1] == 6 and t["rho_seq"].shape == (len(t["u"]), 4, 4)
    assert np.all(t["y"][:, 1] >= 0) and np.all(t["y"][:, 0] <= 1 + 1e-9)
    Q = SpinQInput(4, "random", 1.0, 1, "z+zz")
    X, V = Q.run(t["u"][:20], t["rho_seq"][:20])
    assert np.all(np.isfinite(X)) and X.shape == (20, Q.F)
    tf = quantum_input(T_train=60, T_test=30, access="full")
    assert tf["u"].shape[1] == 15


def test_wave2_two_mode_cv_is_normalised_and_noise_variant_differs():
    R = TwoModeCV(chi=0.5, dim=5, readout="fock", nmax=3)
    u = np.random.default_rng(0).uniform(0, 1, (6, 1))
    X, V = R.run(u)
    assert X.shape == (6, 9) and np.all(X >= -1e-12) and np.all(X.sum(1) <= 1 + 1e-9)
    R2 = TwoModeCV(chi=0.0, dim=5, readout="moments"); X2, V2 = R2.run(u)
    assert np.all(np.isfinite(X2)) and np.all(V2 >= 0)
    t = cross_products(T_train=50, T_test=20); tn = with_noise(t, 0.05, 0, "_n5")
    assert tn["name"] == "xprod_n5" and np.allclose(tn["y"], t["y"]) and not np.allclose(tn["u"], t["u"])


def test_wave3_kerr_delay_q_and_weak_measurement():
    R = KerrDelayQ(D=4, chi=0.3, kappa=0.05, eps0=0.5, dim=10, levels=9)
    u = np.random.default_rng(1).uniform(0, 1, (12, 1))
    X, V = R.run(u)
    assert X.shape == (12, 12) and np.all(np.isfinite(X)) and np.all(V >= 0) and np.all(X[:, 2::3] >= -1e-9)  # <n> >= 0
    Ks = _weak_kraus(0.3)
    assert np.allclose(sum(K.conj().T @ K for K in Ks), np.eye(2))
    W = SpinReset(4, "random", 1.0, 1, "z+zz", weak=0.3)
    rho = np.zeros((16, 16), complex); rho[0, 0] = 1
    rho = W._evolve(W._encode(rho, 0.4))
    e, var = W._measure(rho)
    assert abs(np.trace(rho) - 1) < 1e-10 and var.shape == (10, 10) and np.all(np.diag(var) >= (1 - 0.09) / 0.09 - 1e-9)  # covariance of the 4 z + 6 zz estimators
    t = quantum_input(T_train=40, T_test=20, target="entropy")
    assert t["name"] == "qin_local_S" and np.all(t["y"][:, 0] >= -1e-9) and np.all(t["y"][:, 0] <= 2 + 1e-9)


def test_wave4_forrelation_module():
    from qrcfit.forrelation import gf_tables, gf_trace_table, fwht, kloosterman_pair, gold_pair, phi_all_translations, is_quadratic, classical_estimates, anf2_queries, ForrelationQRC
    from qrcfit.tasks import forrelation_stream
    exp, log = gf_tables(10); N = 1 << 10
    a = np.arange(1, N); inv = exp[(-log[a]) % (N - 1)]
    prod = exp[(log[a] + log[inv]) % (N - 1)]
    assert np.all(prod == 1)                       # a * a^{-1} = 1
    v = np.random.default_rng(0).choice([-1.0, 1.0], N)
    assert np.allclose(fwht(fwht(v)) / N, v)       # involution
    f, g = kloosterman_pair(10); ph = phi_all_translations(f, g)
    assert 0.78 < ph[0] < 0.87 and np.abs(ph[1:]).max() < 0.2 and not is_quadratic(f, 10)
    fg, gg = gold_pair(10, np.random.default_rng(1)); pg = phi_all_translations(fg, gg)
    assert abs(pg[0] - 1) < 1e-9 and is_quadratic(fg, 10) and is_quadratic(gg, 10)
    t = forrelation_stream(10, "gold", T_train=60, T_test=30)
    rng = np.random.default_rng(0)
    assert np.allclose(classical_estimates(t, "anf2", anf2_queries(10), rng), t["phi"])          # exact on quadratic phases
    tk = forrelation_stream(10, "kloosterman", T_train=60, T_test=30)
    est = classical_estimates(tk, "naive", 2000, rng)
    assert abs(np.mean(est - tk["phi"])) < 0.2 and not np.allclose(classical_estimates(tk, "anf2", anf2_queries(10), rng), tk["phi"])
    tk2 = forrelation_stream(10, "kloosterman", T_train=300, T_test=100)
    c = ForrelationQRC().shot_curve_task(tk2, [1e2, np.inf])
    assert np.isfinite(c[1e2]) and c[np.inf] < 0.5


def test_pairs_estimator_is_unbiased_and_sqrtN_efficient():
    from qrcfit.forrelation import classical_estimates
    from qrcfit.tasks import forrelation_stream
    tk = forrelation_stream(12, "kloosterman", T_train=100, T_test=50)
    rng = np.random.default_rng(3)
    est = classical_estimates(tk, "pairs", 2000, rng)   # Q=2000 ≈ 31 sqrt(N): variance ≈ 4/Q + 4N/Q^2 ≈ 0.006
    err = est - tk["phi"]
    assert abs(err.mean()) < 0.05 and err.std() < 0.2
    naive = classical_estimates(tk, "naive", 2000, rng) - tk["phi"]
    assert naive.std() > 3 * err.std()                   # naive variance N/Q ≈ 2 ≫ pairs


def test_fresh_random_forrelation_stream():
    from qrcfit.tasks import forrelation_random_stream
    from qrcfit.forrelation import classical_estimates, fresh_pair, phi_all_translations
    t = forrelation_random_stream(10, T_train=60, T_test=30)
    yes = t["e"][:len(t["phi"])] == 0
    assert 0.7 < np.median(t["phi"][yes]) < 0.9 and np.abs(t["phi"][~yes]).max() < 0.3
    f0, g0 = fresh_pair(t, 0); f1, g1 = fresh_pair(t, 1)
    assert not np.array_equal(f0, f1)                       # fresh pair every step
    assert abs(phi_all_translations(f0, g0)[0] - t["phi"][0]) < 1e-9
    rng = np.random.default_rng(0)
    assert np.isnan(classical_estimates(t, "wb", 200, rng)).all()
    est = classical_estimates(t, "pairs", 2000, rng)
    assert np.isfinite(est).all() and abs(np.mean(est - t["phi"])) < 0.1


def test_mm_pair_is_exact_dual_and_not_quadratic():
    from qrcfit.forrelation import mm_pair, phi_all_translations, is_quadratic
    from qrcfit.tasks import forrelation_mm_stream
    f, g = mm_pair(10, 7); ph = phi_all_translations(f, g)
    assert abs(ph[0] - 1) < 1e-9 and np.abs(ph[1:]).max() < 0.3 and not is_quadratic(f, 10)
    t = forrelation_mm_stream(10, T_train=40, T_test=20)
    assert abs(t["phi_yes"] - 1) < 1e-9 and t["family"] == "mm"


def test_affine_masking_keeps_phi_and_hides_block_structure():
    from qrcfit.forrelation import mm_pair, masked_pair, phi_all_translations, random_gl2, apply_gl2, _gf2_inverse
    rng = np.random.default_rng(5)
    A, Ainv = random_gl2(8, rng)
    z = np.arange(256)
    assert np.array_equal(apply_gl2(Ainv, apply_gl2(A, z)), z)         # A^{-1} A = I
    f, g = mm_pair(10, 3); fm, gm = masked_pair(f, g, 10, rng)
    assert abs(phi_all_translations(fm, gm)[0] - 1) < 1e-9             # Phi(f o A, g o A^{-T}) = Phi(f, g) = 1
    # unmasked: f(x, y=0) is affine in x (the leak the attack uses); masked: restriction to the first block is not
    k = 5; x = np.arange(1 << k)
    row = ((1 - f[x]) // 2).astype(int); lin = row ^ row[0]
    assert all(lin[a ^ b] == (lin[a] ^ lin[b]) for a in x for b in x)  # affine on the unmasked block
    rowm = ((1 - fm[x]) // 2).astype(int); linm = rowm ^ rowm[0]
    assert not all(linm[a ^ b] == (linm[a] ^ linm[b]) for a in x for b in x)
    from qrcfit.tasks import forrelation_mm_stream
    t = forrelation_mm_stream(10, T_train=30, T_test=20, masked=True)
    assert t["name"] == "forr_mmx_n10" and abs(t["phi_yes"] - 1) < 1e-9


def test_weak_readout_covariance_matches_sampling():
    """_zcov against direct sampling of the two-outcome weak measurement, and its diagonal against the closed
    forms 1/g^2 - <Z>^2 (one-body) and 1/g^4 - <ZZ>^2 (two-body)."""
    from qrcfit.reservoirs import _zcov
    g = 0.3; R = SpinReset(3, "random", 1.0, 1, "z+zz", seed=1, weak=g)
    X, C = R.run(np.linspace(0.1, 0.9, 6)[:, None])
    assert C.shape == (6, 6, 6)
    assert np.allclose(np.diag(C[-1])[:3], 1 / g ** 2 - X[-1, :3] ** 2) and np.allclose(np.diag(C[-1])[3:], 1 / g ** 4 - X[-1, 3:] ** 2)
    rng = np.random.default_rng(0)
    pz = rng.dirichlet(np.ones(8)); n = 400000
    z = rng.choice(8, n, p=pz); zb = 1 - 2 * ((z[:, None] >> np.array([2, 1, 0])) & 1)  # qubit 0 = most significant bit
    r = np.where(rng.uniform(size=zb.shape) < (1 + g * zb) / 2, 1, -1)
    feats = np.stack([r[:, 0] / g, r[:, 1] / g, r[:, 2] / g, r[:, 0] * r[:, 1] / g ** 2, r[:, 0] * r[:, 2] / g ** 2, r[:, 1] * r[:, 2] / g ** 2], 1)
    Cth = _zcov(pz, R.masks, g); Cmc = np.cov(feats.T)
    exp = [np.sum(pz * np.array([(-1) ** bin(k & m).count("1") for k in range(8)])) for m in R.masks]
    assert np.allclose(feats.mean(0), exp, atol=6 * np.sqrt(np.diag(Cth) / n).max())
    assert np.allclose(Cmc, Cth, rtol=0.03, atol=0.03 * np.sqrt(np.outer(np.diag(Cth), np.diag(Cth))).max())
    t = narma(5, T_train=300, T_test=150)
    Xw, Cw = SpinReset(4, "random", 1.0, 1, "z+zz", seed=0, weak=0.3).run(t["u"])
    c = shot_curve(Xw, Cw, t, np.random.default_rng(0), shots=[1e3, np.inf])
    assert c[1e3] >= c[np.inf] - 1e-9


def test_linear_cv_closed_form_matches_fock_code():
    """chi = 0: the coherent-state solution used for the linear single-mode and delay-line reservoirs equals the Fock-space code."""
    from qrcfit.reservoirs import KerrCV, KerrDelayQ
    u = np.random.default_rng(0).uniform(0, 1, (40, 1))
    a = KerrCV(chi=0.0, eps0=0.2, V=2); b = KerrCV(chi=0.0, eps0=0.2, V=2); b.chi = 1e-300  # b takes the Fock path with the same propagators
    for x, y in zip(a.run(u), b.run(u)):
        assert np.allclose(x, y, atol=1e-8)
    for x, y in zip(KerrDelayQ(D=4, chi=0.0, eps0=0.2, dim=20).run(u), KerrDelayQ(D=4, chi=0.0, eps0=0.2, dim=20, fock=True).run(u)):
        assert np.allclose(x, y, atol=1e-8)
    a = TwoModeCV(chi=0.0, eps0=0.05, dim=6, coupling="cascade", readout="moments"); b = TwoModeCV(chi=0.0, eps0=0.05, dim=6, coupling="cascade", readout="moments"); b.lin = None
    for x, y in zip(a.run(u[:15]), b.run(u[:15])):  # weak drive: six Fock levels are converged
        assert np.allclose(x, y, atol=1e-6)


def test_kerr_delay_matches_direct_lindblad_propagation():
    """Real-basis interpolated propagator against a direct complex density-matrix propagation (constant drive, chi > 0)."""
    from scipy.linalg import expm
    d, chi, kappa, eps = 10, 0.7, 0.2, 0.3 * 0.37  # eps = eps0 * u * mask
    R = KerrDelayQ(D=1, chi=chi, kappa=kappa, eps0=0.3, dim=d, levels=33); R.mask[:] = 1.0
    X, V = R.run(np.full((4, 1), 0.37))
    a = np.diag(np.sqrt(np.arange(1, d)), 1); ad = a.T; n = ad @ a; Id = np.eye(d)
    H = chi * ad @ ad @ a @ a + 1j * eps * (ad - a)
    L = -1j * (np.kron(Id, H) - np.kron(H.T, Id)) + kappa * (np.kron(a.conj(), a) - 0.5 * np.kron(Id, n) - 0.5 * np.kron(n.T, Id))
    v = np.zeros(d * d, complex); v[0] = 1; P = expm(L); x = (a + ad) / np.sqrt(2); p = (a - ad) / (1j * np.sqrt(2))
    for t in range(4):
        v = P @ v; rho = v.reshape(d, d, order="F")
        ref = [np.trace(o @ rho).real for o in (x, p, n)]
        assert np.allclose(X[t], ref, atol=1e-7), (X[t], ref)
        assert np.allclose(V[t], [np.trace(o @ o @ rho).real - m ** 2 for o, m in zip((x, p, n), ref)], atol=1e-7)
