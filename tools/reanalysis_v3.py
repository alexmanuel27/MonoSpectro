#!/usr/bin/env python3
"""Second-round re-analysis (reviewer V2, C1-C4): the inverted stray-light +
tone-curve model, the useful-range criterion, and the baseline questions.
Same protocol as reanalysis_clean.py: choices by LOO inside calibration only,
validation dyes scored once, LODO over all 13.

  A_ref = -log10[(1+s) 10^(-gamma*A_dev) - s]      (gamma, s global)

i.e. the device's reading is a tone-compressed (1/gamma) absorbance of a
signal that carries a stray-light fraction s. Fitted by grid search + local
refinement (no SciPy on the Pi)."""
import sys, numpy as np
sys.path.insert(0, "tools")
import reanalysis_clean as R, calibration_transfer as ct
E, S = R.EVAL, 25
W = R.FULL[E]; T = 2*(W - W[0])/(W[-1] - W[0]) - 1

def phys(x, g, s, s1=0.0):
    ss = s + s1*T                                  # optional linear-in-lambda stray light
    arg = (1 + ss)*10**(-g*x) - ss
    return -np.log10(np.clip(arg, 10**-4, None))   # cap at A = 4 where the model saturates

def fit_phys(X, Y, lin=False):
    def loss(p): return np.mean((phys(X, *p) - Y)**2)
    best = min(((loss((g, s, 0.0)), g, s, 0.0) for g in np.arange(1.0, 5.01, 0.1)
                for s in np.arange(0.0, 0.151, 0.005)), key=lambda r: r[0])
    p = np.array(best[1:]); step = np.array([0.05, 0.0025, 0.005 if lin else 0.0])
    for _ in range(200):                           # coordinate refinement
        improved = False
        for k in range(3 if lin else 2):
            for d in (-1, 1):
                q = p.copy(); q[k] += d*step[k]
                if q[1] >= 0 and loss(q) < loss(p): p, improved = q, True
        if not improved:
            step /= 2
            if step[0] < 1e-4: break
    return p

def pred(kind, Xtr, Ytr, Xte, clip, s=S, lim=None):
    A, B, Xt = R.sm(Xtr, s)[:, E], Ytr[:, E], R.sm(Xte, s)[:, E]
    if kind.startswith("phys"):
        p = fit_phys(A, B, lin=(kind == "phys-lin"))
        P = phys(Xt, *p)
    else:                                          # Eq. (3), optionally fitted below a limit
        Tt = np.tile(T, (len(A), 1)); m = np.ones_like(B, bool) if lim is None else (B < lim)
        M = np.stack([A[m], (A*Tt)[m]], 1)
        c, *_ = np.linalg.lstsq(M, B[m], rcond=None)
        P = (c[0] + c[1]*T)*Xt
    return np.maximum(P, 0) if clip else P

def rm(P, Y, lim=None):
    out = []
    for p, y in zip(P, Y[:, E]):
        m = np.ones_like(y, bool) if lim is None else (y < lim)
        out.append(ct.rmse(p[m], y[m]) if m.any() else np.nan)
    return np.array(out)

def loo(kind, clip, lim=None):
    return np.mean([rm(pred(kind, np.delete(R.XTR, i, 0), np.delete(R.YTR, i, 0), R.XTR[i:i+1], clip, lim=lim),
                       R.YTR[i:i+1])[0] for i in range(len(R.XTR))])

def lodo(kind, clip, lim=None, score_lim=None):
    X, Y = np.vstack([R.XTR, R.XTE]), np.vstack([R.YTR, R.YTE])
    return np.array([rm(pred(kind, np.delete(X, i, 0), np.delete(Y, i, 0), X[i:i+1], clip, lim=lim),
                        Y[i:i+1], score_lim)[0] for i in range(len(X))])

if __name__ == "__main__":
    A, B = R.sm(R.XTR, S)[:, E], R.YTR[:, E]
    g, s, _ = fit_phys(A, B); print(f"C1a physical model on all 9 calibration samples: gamma={g:.3f}  s={s:.4f}"
                                    f"  (saturation A_dev = {np.log10((1+s)/s)/g:.3f})")
    gl = fit_phys(A, B, lin=True); print(f"    s linear in lambda: gamma={gl[0]:.3f} s={gl[1]:.4f} s1={gl[2]:+.4f}")
    for kind in ("phys", "phys-lin"):
        print(f"    LOO in calibration ({kind}): clip {loo(kind, True):.3f}  no clip {loo(kind, False):.3f}")
    print(f"    LOO in calibration (Eq.3):     clip {loo('eq3', True):.3f}  no clip {loo('eq3', False):.3f}")

    # C4: useful range from calibration LOO residuals, criterion |relative error| median < 10 %
    print("\nC4 relative error of LOO-corrected calibration points, by reference absorbance")
    for kind in ("eq3", "phys"):
        P = np.vstack([pred(kind, np.delete(R.XTR, i, 0), np.delete(R.YTR, i, 0), R.XTR[i:i+1], True)
                       for i in range(len(R.XTR))]); Y = R.YTR[:, E]
        for lo, hi in [(0.1, 0.5), (0.5, 1.0), (1.0, 1.5), (1.5, 2.0), (2.0, 2.5), (2.5, 3.5)]:
            m = (Y >= lo) & (Y < hi)
            print(f"  {kind:5s} A_ref {lo}-{hi}: n={m.sum():4d}  median |rel err| {np.median(np.abs(P[m]-Y[m])/Y[m])*100:5.1f} %"
                  f"  median rel err {np.median((P[m]-Y[m])/Y[m])*100:+6.1f} %")

    print("\nTable rows (validation mean RMSE unclipped / clipped, LODO-13 mean +- SD, LODO within A_ref<1.5)")
    rows = [("Eq.3 (all points)", "eq3", None), ("Eq.3 fitted on A_ref<1.5", "eq3", 1.5),
            ("gamma + s", "phys", None), ("gamma + s(lambda)", "phys-lin", None)]
    for lab, kind, lim in rows:
        vu = rm(pred(kind, R.XTR, R.YTR, R.XTE, False, lim=lim), R.YTE)
        vc = rm(pred(kind, R.XTR, R.YTR, R.XTE, True, lim=lim), R.YTE)
        l = lodo(kind, True, lim); lr = lodo(kind, True, lim, score_lim=1.5)
        print(f"  {lab:26s} val {vu.mean():.3f} / {vc.mean():.3f}  per dye {np.round(vc,3)}"
              f"   LODO {l.mean():.3f} +- {l.std(ddof=1):.3f}   LODO<1.5 {np.nanmean(lr):.3f} +- {np.nanstd(lr, ddof=1):.3f}")
    b = np.array([ct.rmse(x[E][y[E] < 1.5], y[E][y[E] < 1.5]) for x, y in zip(np.vstack([R.XTR, R.XTE]), np.vstack([R.YTR, R.YTE]))])
    print(f"  {'none':26s} LODO<1.5 baseline {b.mean():.3f} +- {b.std(ddof=1):.3f}")

    print("\nC2 baselines")
    for nm, x, y in zip(R.NAMES, R.XTE, R.YTE):
        m = R.FULL >= 650
        print(f"  {nm:17s} device (uncorrected) mean A>650 nm {x[m & E].mean():+.3f} min {x[E].min():+.3f}"
              f"   reference mean A>650 {y[m & E].mean():+.3f}")
    P = pred("eq3", R.XTR, R.YTR, R.XTE, True)
    i = R.NAMES.index("Congo red"); m = W >= 650; y = R.YTE[i, E]
    tot = ct.rmse(P[i], y); wo = ct.rmse(P[i][~m], y[~m])
    print(f"  Congo red RMSE {tot:.3f}; share of squared error from >650 nm: "
          f"{np.sum((P[i][m]-y[m])**2)/np.sum((P[i]-y)**2)*100:.0f} %")
