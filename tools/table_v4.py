#!/usr/bin/env python3
"""Every number in the letter, all on the three validation dyes (bromothymol blue excluded),
model A_ref = (g0 + g1 t) A_dev + h A_dev^2 (M7), 25-nm input smoothing, clip at zero.
    python3 tools/table_v4.py"""
import sys, numpy as np
sys.path.insert(0, "tools")
import reanalysis_clean as R, calibration_transfer as ct
E, S = R.EVAL, 25
XV, YV = R.XTE[:3], R.YTE[:3]                       # MB, CR, RhB
NAMES, W, Y = R.NAMES[:3], R.FULL[E], YV[:, E]
K = "M7 linear gain + A^2 (3)"

def score(P): return np.array([ct.rmse(p, y) for p, y in zip(P, Y)])
def r2(P, Yr=Y): y, p = Yr.ravel(), P.ravel(); return 1 - np.sum((y-p)**2)/np.sum((y-y.mean())**2)
def loo(kind):
    return np.mean([ct.rmse(R.fit_predict(kind, np.delete(R.XTR, i, 0), np.delete(R.YTR, i, 0), R.XTR[i:i+1], E, S, True)[0],
                            R.YTR[i, E]) for i in range(9)])

Xr, Xs = XV[:, E], R.sm(XV, S)[:, E]
print(f"{'None':20s} RMSE {score(Xr).mean():.3f}/  -    per dye {np.round(score(Xr),3)}  R2 {r2(Xr):.3f}/  -")
rows = [("Scalar gain", "M1 scalar gain"), ("Gain+offset", "M2 gain+offset (const)"),
        ("Linear term only", "M3 linear gain, no offset"), ("Eq. (2)", K),
        ("Linear gain+offset", "M4 linear gain+offset"), ("Degree 2", "M5 quadratic (6)"),
        ("Degree 3", "M6 cubic (8)"), ("Per wavelength", R.PW)]
for lab, k in rows:
    Pu = R.fit_predict(k, R.XTR, R.YTR, XV, E, S, False); Pc = np.maximum(Pu, 0)
    print(f"{lab:20s} RMSE {score(Pu).mean():.3f}/{score(Pc).mean():.3f} per dye {np.round(score(Pc),3)}  "
          f"R2 {r2(Pu):.3f}/{r2(Pc):.3f}  LOO9 {loo(k):.3f}")
A, B = R.sm(R.XTR, S)[:, E], R.YTR[:, E]; t = 2*(W-W[0])/(W[-1]-W[0])-1
c, *_ = np.linalg.lstsq(np.stack([A.ravel(), (A*np.tile(t, (9, 1))).ravel(), (A**2).ravel()], 1), B.ravel(), rcond=None)
print(f"\ncoefficients g0={c[0]:.3f} g1={c[1]:.3f} h={c[2]:.3f}")
print("ablation:", "model only %.3f" % score(R.fit_predict(K, R.XTR, R.YTR, XV, E, 0, False)).mean(),
      " +clip %.3f" % score(R.fit_predict(K, R.XTR, R.YTR, XV, E, 0, True)).mean(),
      " +smooth+clip %.3f" % score(R.fit_predict(K, R.XTR, R.YTR, XV, E, S, True)).mean())
P = np.maximum(R.fit_predict(K, R.XTR, R.YTR, XV, E, S, False), 0)
print(f"\npooled over {Y.size} points")
for i, n in enumerate(NAMES):
    j = np.argmax(Y[i])
    print(f"{n:15s} R2 {r2(Xr[i], Y[i]):+.2f} -> {r2(P[i], Y[i]):.2f}   maxima ref {Y[i].max():.2f}, raw {Xr[i].max():.2f}, "
          f"corrected {P[i].max():.2f} ({100*(P[i].max()/Y[i].max()-1):+.0f} %)   "
          f"band max offset raw {W[np.argmax(Xr[i])]-W[j]:+.0f} nm, corrected {W[np.argmax(P[i])]-W[j]:+.0f} nm")
for lo, hi in [(0.1, 0.5), (0.5, 1.0), (1.0, 1.6), (0.5, 1.6)]:
    m = (Y >= lo) & (Y < hi)
    print(f"A_ref {lo}-{hi}: n={m.sum():3d}  median A_ref/A_dev {np.median(Y[m]/Xs[m]):.1f}  "
          f"median rel. error raw {np.median(Xr[m]/Y[m]-1)*100:+.0f} %, corrected {np.median(P[m]/Y[m]-1)*100:+.0f} %")

# leave-one-dye-out over all 12 solutions: the check independent of the post-hoc A^2 choice
X12, Y12 = np.vstack([R.XTR, XV]), np.vstack([R.YTR, YV])
lodo = lambda k: np.mean([ct.rmse(R.fit_predict(k, np.delete(X12, i, 0), np.delete(Y12, i, 0), X12[i:i+1], E, S, True)[0], Y12[i, E])
                          for i in range(len(X12))])
print("\nLODO over 12: none %.2f;" % np.mean([ct.rmse(x[E], y[E]) for x, y in zip(X12, Y12)]),
      ", ".join(f"{lab} {lodo(k):.3f}" for lab, k in rows))

# Sec. III: calibration-set compression that motivates the quadratic term, and coefficient uncertainty
for lo, hi in [(0.1, 0.5), (2.0, 4.0)]:
    m = (B >= lo) & (B < hi); print(f"calibration A_ref {lo}-{hi}: median A_ref/A_dev {np.median(B[m]/A[m]):.1f}")
def fit3(idx):
    a, b = A[idx], B[idx]; T = np.tile(t, (len(idx), 1))
    return np.linalg.lstsq(np.stack([a.ravel(), (a*T).ravel(), (a**2).ravel()], 1), b.ravel(), rcond=None)[0]
bs = np.array([fit3(r) for r in np.random.default_rng(0).integers(0, 9, (2000, 9))])
print("bootstrap sd g0,g1,h", np.round(bs.std(0), 2), " r(g0,h) %.2f" % np.corrcoef(bs[:, 0], bs[:, 2])[0, 1],
      " local slope at A_dev=0.3: 420 nm %.1f, 780 nm %.1f" % (c[0]-c[1]+0.6*c[2], c[0]+c[1]+0.6*c[2]))
# Sec. V: RMSE after aligning the corrected band maxima with the reference
al = [ct.rmse(np.interp(W, W + (W[np.argmax(Y[i])] - W[np.argmax(P[i])]), P[i]), Y[i]) for i in range(3)]
print("RMSE with maxima aligned %.3f (was %.3f)" % (np.mean(al), score(P).mean()))
