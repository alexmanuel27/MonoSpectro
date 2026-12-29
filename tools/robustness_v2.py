#!/usr/bin/env python3
"""Robustness numbers for the V2 letter: calibration bootstrap of the validation RMSE, the
reference blurred to SpecToGo's bandwidth, and the corrected error by absorbance.
    python3 tools/robustness_v2.py"""
import sys, numpy as np
sys.path.insert(0, "tools")
import reanalysis_clean as R, calibration_transfer as ct
E, S = R.EVAL, 25
XV, YV = R.XTE[:3], R.YTE[:3]                      # MB, CR, RhB
K = "M7 linear gain + A^2 (3)"
MODELS = {"Eq2": K, "linear": "M3 linear gain, no offset", "scalar": "M1 scalar gain", "gain+offset": "M2 gain+offset (const)",
          "lin g+o": "M4 linear gain+offset", "deg2": "M5 quadratic (6)", "deg3": "M6 cubic (8)", "PW": R.PW}
def mean_rmse(k, Xtr, Ytr, Yv=YV):
    P = R.fit_predict(k, Xtr, Ytr, XV, E, S, True)
    return np.mean([ct.rmse(p, y) for p, y in zip(P, Yv[:, E])])

# A. bootstrap over the nine calibration samples
rng = np.random.default_rng(0); B = 1000; res = {m: [] for m in MODELS}
for _ in range(B):
    i = rng.integers(0, 9, 9)
    if len(set(i)) < 3: continue
    for m, k in MODELS.items(): res[m].append(mean_rmse(k, R.XTR[i], R.YTR[i]))
res = {m: np.array(v) for m, v in res.items()}
n = len(res["Eq2"]); print(f"A. bootstrap resamples used: {n}")
for m, v in res.items(): print(f"   {m:12s} median {np.median(v):.3f}  95% [{np.percentile(v,2.5):.3f}, {np.percentile(v,97.5):.3f}]")
few = np.max([res[m] for m in ["Eq2", "linear", "scalar", "gain+offset", "lin g+o"]], 0)
many = np.min([res[m] for m in ["deg2", "deg3", "PW"]], 0)
print(f"   Eq2 below each of deg2/deg3/PW: {np.mean((res['Eq2'] < many))*100:.0f} %;  best 1-4 coef below best >=6 coef: "
      f"{np.mean(np.min([res[m] for m in ['Eq2','linear','scalar','gain+offset','lin g+o']],0) < many)*100:.0f} %")
print(f"   Eq2 below linear term only: {np.mean(res['Eq2'] < res['linear'])*100:.0f} %")

# B. reference blurred to SpecToGo's bandwidth (Gaussian, FWHM 13.5 nm, minus the reference's 1 nm)
fw = np.sqrt(13.5**2 - 1.0**2); sg = fw / 2.3548; x = np.arange(-40, 41, 1.0); g = np.exp(-x**2/(2*sg**2)); g /= g.sum()
blur = lambda Y: np.array([np.convolve(np.pad(y, 40, mode="edge"), g, mode="valid") for y in Y])
YTRb, YVb = blur(R.YTR), blur(YV)
P0 = R.fit_predict(K, R.XTR, R.YTR, XV, E, S, True)
print(f"B. Eq2 as fitted, scored against blurred reference: {np.mean([ct.rmse(p, y) for p, y in zip(P0, YVb[:, E])]):.3f} "
      f"(against original {np.mean([ct.rmse(p, y) for p, y in zip(P0, YV[:, E])]):.3f})")
print(f"   Eq2 refitted and scored on blurred reference: {mean_rmse(K, R.XTR, YTRb, YVb):.3f}; "
      f"none vs blurred: {np.mean([ct.rmse(x_[E], y[E]) for x_, y in zip(XV, YVb)]):.3f}")
W = R.FULL[E]
print("   band max offsets vs blurred ref (raw, corrected):",
      [(int(W[np.argmax(XV[i, E])] - W[np.argmax(YVb[i, E])]), int(W[np.argmax(P0[i])] - W[np.argmax(YVb[i, E])])) for i in range(3)])

# C. corrected error by reference absorbance (validation, all points)
Y = YV[:, E]; rel = (P0 / Y - 1).ravel(); y = Y.ravel()
for lo, hi in [(0.1, 0.5), (0.5, 1.0), (1.0, 1.6), (0.1, 1.6)]:
    m = (y >= lo) & (y < hi)
    print(f"C. A_ref {lo}-{hi}: n={m.sum():3d} median rel {np.median(rel[m])*100:+.0f} %  median |rel| {np.median(abs(rel[m]))*100:.0f} %  "
          f"within 15 %: {np.mean(abs(rel[m]) <= 0.15)*100:.0f} %  within 20 %: {np.mean(abs(rel[m]) <= 0.20)*100:.0f} %")
print("   max reference absorbance in validation: %.2f" % Y.max())
