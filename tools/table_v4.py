#!/usr/bin/env python3
"""Every number in the V4 letter: three validation dyes (bromothymol blue excluded),
model A_ref = (g0 + g1 t) A_dev + h A_dev^2 (M7), 25-nm input smoothing, clip at zero.
    python3 tools/table_v4.py"""
import sys, numpy as np
sys.path.insert(0, "tools")
import reanalysis_clean as R, calibration_transfer as ct
E, S, LIM = R.EVAL, 25, 1.5
XV, YV = R.XTE[:3], R.YTE[:3]                       # MB, CR, RhB
X12, Y12 = np.vstack([R.XTR, XV]), np.vstack([R.YTR, YV])
K = "M7 linear gain + A^2 (3)"

def score(P, Y, lim=None):
    return np.array([ct.rmse(p[(y < lim) if lim else slice(None)], y[(y < lim) if lim else slice(None)])
                     for p, y in zip(P, Y[:, E])])
def lodo(kind, lim=None):
    return np.array([score(R.fit_predict(kind, np.delete(X12, i, 0), np.delete(Y12, i, 0), X12[i:i+1], E, S, True),
                           Y12[i:i+1], lim)[0] for i in range(len(X12))])
def r2(P, Y):
    y, p = Y[:, E].ravel(), P.ravel(); return 1 - np.sum((y-p)**2)/np.sum((y-y.mean())**2)
def loo(kind):
    return np.mean([score(R.fit_predict(kind, np.delete(R.XTR, i, 0), np.delete(R.YTR, i, 0), R.XTR[i:i+1], E, S, True),
                          R.YTR[i:i+1])[0] for i in range(9)])

b = score(XV[:, E], YV); ba = np.array([ct.rmse(x[E], y[E]) for x, y in zip(X12, Y12)])
bl = np.array([ct.rmse(x[E][y[E] < LIM], y[E][y[E] < LIM]) for x, y in zip(X12, Y12)])
print(f"{'None':20s} val {b.mean():.3f}/  -   per dye {np.round(b,3)}  R2 {r2(XV[:,E],YV):.3f}  LODO12 {ba.mean():.3f}+-{ba.std(ddof=1):.3f}  <{LIM} {bl.mean():.3f}")
rows = [("Scalar gain", "M1 scalar gain"), ("Gain+offset", "M2 gain+offset (const)"),
        ("Linear gain", "M3 linear gain, no offset"), ("Lin gain + A^2", K),
        ("Linear gain+offset", "M4 linear gain+offset"), ("Degree 2", "M5 quadratic (6)"),
        ("Degree 3", "M6 cubic (8)"), ("Per wavelength", R.PW)]
for lab, k in rows:
    Pu = R.fit_predict(k, R.XTR, R.YTR, XV, E, S, False); Pc = np.maximum(Pu, 0)
    vu, vc = score(Pu, YV), score(Pc, YV); l = lodo(k); ll = lodo(k, LIM)
    print(f"{lab:20s} val {vu.mean():.3f}/{vc.mean():.3f} per dye {np.round(vc,3)} R2 {r2(Pc,YV):.3f}  "
          f"LODO12 {l.mean():.3f}+-{l.std(ddof=1):.3f}  <{LIM} {ll.mean():.3f}  LOO9 {loo(k):.3f}")
A, B = R.sm(R.XTR, S)[:, E], R.YTR[:, E]; W = R.FULL[E]; t = 2*(W-W[0])/(W[-1]-W[0])-1
T = np.tile(t, (9, 1)); c, *_ = np.linalg.lstsq(np.stack([A.ravel(), (A*T).ravel(), (A**2).ravel()], 1), B.ravel(), rcond=None)
print(f"\ncoefficients g0={c[0]:.3f} g1={c[1]:.3f} h={c[2]:.3f}; linear part {c[0]-c[1]:.2f} at 420 nm, {c[0]+c[1]:.2f} at 780 nm")
print("ablation (3 dyes):", "gain-only(M7, no smooth, no clip) %.3f" % score(R.fit_predict(K, R.XTR, R.YTR, XV, E, 0, False), YV).mean(),
      " +clip %.3f" % score(R.fit_predict(K, R.XTR, R.YTR, XV, E, 0, True), YV).mean(),
      " +smooth+clip %.3f" % score(R.fit_predict(K, R.XTR, R.YTR, XV, E, S, True), YV).mean())
P = np.vstack([R.fit_predict(K, np.delete(R.XTR, i, 0), np.delete(R.YTR, i, 0), R.XTR[i:i+1], E, S, True) for i in range(9)])
print("LOO relative error in calibration by A_ref (M7):")
for lo, hi in [(0.1, 0.5), (0.5, 1.0), (1.0, 1.5), (1.5, 2.0), (2.0, 3.5)]:
    m = (B >= lo) & (B < hi); r = (P[m]-B[m])/B[m]; print(f"  {lo}-{hi}: median {np.median(r)*100:+.0f} %")
