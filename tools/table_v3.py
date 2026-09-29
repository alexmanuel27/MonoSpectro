#!/usr/bin/env python3
"""Every number in the V3 letter (25-nm input smoothing chosen by LOO, clip at zero where stated).
    python3 tools/table_v3.py"""
import sys, numpy as np
sys.path.insert(0, "tools")
import reanalysis_clean as R, calibration_transfer as ct
E, S, LIM = R.EVAL, 25, 1.5
X13, Y13 = np.vstack([R.XTR, R.XTE]), np.vstack([R.YTR, R.YTE])

def score(P, Y, lim=None):
    out = []
    for p, y in zip(P, Y[:, E]):
        m = np.ones_like(y, bool) if lim is None else y < lim
        out.append(ct.rmse(p[m], y[m]))
    return np.array(out)

def lodo(kind, clip, lim=None):
    return np.array([score(R.fit_predict(kind, np.delete(X13, i, 0), np.delete(Y13, i, 0), X13[i:i+1], E, S, clip),
                           Y13[i:i+1], lim)[0] for i in range(13)])

rows = [("Scalar gain", "M1 scalar gain"), ("Gain+offset", "M2 gain+offset (const)"),
        ("Linear gain Eq3", "M3 linear gain, no offset"), ("Linear gain+offset", "M4 linear gain+offset"),
        ("Degree 2", "M5 quadratic (6)"), ("Degree 3", "M6 cubic (8)"), ("Per wavelength", R.PW)]
b = score(R.XTE[:, E], R.YTE); bl = np.array([ct.rmse(x[E][y[E] < LIM], y[E][y[E] < LIM]) for x, y in zip(X13, Y13)])
ba = np.array([ct.rmse(x[E], y[E]) for x, y in zip(X13, Y13)])
print(f"{'None':20s} val {b.mean():.3f}/  -    LODO {ba.mean():.3f}+-{ba.std(ddof=1):.3f}  LODO<{LIM} {bl.mean():.3f}+-{bl.std(ddof=1):.3f}")
for lab, k in rows:
    vu = score(R.fit_predict(k, R.XTR, R.YTR, R.XTE, E, S, False), R.YTE)
    vc = score(R.fit_predict(k, R.XTR, R.YTR, R.XTE, E, S, True), R.YTE)
    l = lodo(k, True); ll = lodo(k, True, LIM)
    print(f"{lab:20s} val {vu.mean():.3f}/{vc.mean():.3f}  LODO {l.mean():.3f}+-{l.std(ddof=1):.3f}"
          f"  LODO<{LIM} {ll.mean():.3f}+-{ll.std(ddof=1):.3f}   per dye (clip) {np.round(vc,3)}")

k = "M3 linear gain, no offset"
print("\nablation (validation mean):", "gain %.3f" % score(R.fit_predict(k, R.XTR, R.YTR, R.XTE, E, 0, False), R.YTE).mean(),
      " gain+clip %.3f" % score(R.fit_predict(k, R.XTR, R.YTR, R.XTE, E, 0, True), R.YTE).mean(),
      " (with 25-nm smoothing + clip %.3f)" % score(R.fit_predict(k, R.XTR, R.YTR, R.XTE, E, 25, True), R.YTE).mean())
W = R.FULL[E]; t = 2*(W-W[0])/(W[-1]-W[0])-1; A, B = R.sm(R.XTR, S)[:, E], R.YTR[:, E]
c, *_ = np.linalg.lstsq(np.stack([A.ravel(), (A*np.tile(t, (9, 1))).ravel()], 1), B.ravel(), rcond=None)
print(f"gain a0={c[0]:.3f} a1={c[1]:.3f}: {c[0]-c[1]:.2f} at 420 nm, {c[0]+c[1]:.2f} at 780 nm")
P = np.vstack([R.fit_predict(k, np.delete(R.XTR, i, 0), np.delete(R.YTR, i, 0), R.XTR[i:i+1], E, 0, True) for i in range(9)])
print("LOO relative error in calibration, by A_ref:")
for lo, hi in [(0.1, 0.5), (0.5, 1.0), (1.0, 1.5), (1.5, 2.0), (2.0, 3.5)]:
    m = (B >= lo) & (B < hi); r = (P[m]-B[m])/B[m]
    print(f"  {lo}-{hi}: median {np.median(r)*100:+.0f} %  median |.| {np.median(np.abs(r))*100:.0f} %  n={m.sum()}")
print("compression A_ref/A_dev (raw):")
x, y = A.ravel(), B.ravel()
for lo, hi in [(0.2, 0.5), (0.5, 1.0), (1.0, 1.5), (1.5, 2.0), (2.0, 3.5)]:
    m = (y >= lo) & (y < hi) & (x > 0.02); print(f"  {lo}-{hi}: {np.median(y[m]/x[m]):.2f}  max A_dev {x[m].max():.2f}")
print("physical gamma+s (from reanalysis_v3, unsmoothed):")
import reanalysis_v3 as V
V.S = 0
g, s, _ = V.fit_phys(A, B); print(f"  gamma={g:.3f} s={s:.4f}")
