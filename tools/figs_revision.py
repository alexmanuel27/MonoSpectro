#!/usr/bin/env python3
"""Figures and numbers for the revised letter: the two-coefficient gain model
(a(lambda) = a0 + a1*t, no offset) with the choices made by LOO on the
calibration set only (see reanalysis_clean.py): 420-780 nm, 25-nm input
smoothing, clip at zero.

    python3 tools/figs_revision.py OUTDIR
"""
import sys, numpy as np
sys.path.insert(0, "tools")
import reanalysis_clean as R, calibration_transfer as ct

out = sys.argv[1] if len(sys.argv) > 1 else "."
K, S, E = "M3 linear gain, no offset", 25, R.EVAL
w = R.FULL[E]; t = 2*(w - w[0])/(w[-1] - w[0]) - 1

# the fitted gain itself
A, B = R.sm(R.XTR, S)[:, E], R.YTR[:, E]
T = np.tile(t, (len(A), 1))
c, *_ = np.linalg.lstsq(np.stack([A.ravel(), (A*T).ravel()], 1), B.ravel(), rcond=None)
gain = c[0] + c[1]*t
print(f"gain a(lambda): {gain[0]:.2f} at 420 nm -> {gain[-1]:.2f} at 780 nm (a0={c[0]:.3f}, a1={c[1]:.3f})")
pa, pb = np.zeros(len(w)), np.zeros(len(w))
for j in range(len(w)):
    pa[j], pb[j] = np.polyfit(A[:, j], B[:, j], 1)
ct.plot_response(w, gain, np.zeros_like(w), w, pa, pb, f"{out}/fig2_response_function.png",
                 column=True, joint_label="gain model (2 coefficients)")

# validation figure
P = R.fit_predict(K, R.XTR, R.YTR, R.XTE, E, S, True)
v = R.score(P, R.YTE, E)
ct.plot_validation(w, R.NAMES, R.XTE[:, E], P, R.YTE[:, E], f"{out}/fig4_test_validation.png",
                   0, 0, column=True)
print("validation per dye", dict(zip(R.NAMES, np.round(v, 3))), "mean %.3f" % np.mean(v))

print("\nablation, two-coefficient model, validation mean RMSE")
for lab, s, clip in [("gain only", 0, False), ("smoothing + gain", S, False),
                     ("gain + clip", 0, True), ("smoothing + gain + clip", S, True)]:
    print(f"  {lab:26s} {np.mean(R.score(R.fit_predict(K, R.XTR, R.YTR, R.XTE, E, s, clip), R.YTE, E)):.3f}")

print("\ncompression: median A_ref/A_dev over calibration points, by reference absorbance")
x, y = R.sm(R.XTR, S)[:, E].ravel(), R.YTR[:, E].ravel()
for lo, hi in [(0.2, 0.5), (0.5, 1.0), (1.0, 1.5), (1.5, 2.0), (2.0, 3.5)]:
    m = (y >= lo) & (y < hi) & (x > 0.02)
    print(f"  A_ref {lo}-{hi}: n={m.sum():4d}  median A_ref/A_dev {np.median(y[m]/x[m]):.2f}  max A_dev {x[m].max():.2f}")
