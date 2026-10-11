#!/usr/bin/env python3
"""
Clean re-analysis for the revised letter (reviewer points C1-C4, C7).

Rules, so that nothing is tuned on the validation dyes:
  * every choice (model, input smoothing, clipping, range) is made by
    leave-one-out (LOO) inside the nine calibration samples only;
  * the four validation dyes are scored once, with those choices;
  * the reference spectrum is never smoothed;
  * results are reported with and without the non-negativity clip, and the
    clip is a plain max(0, x) with no tuned width.
Uncertainty: leave-one-dye-out (LODO) over all 13 solutions (fit on 12,
predict the one left out), mean +- SD.

    python3 tools/reanalysis_clean.py            (paths below are the project's)
"""
import sys, itertools, numpy as np
sys.path.insert(0, "tools")
import calibration_transfer as ct

D = "DATOS DE ARAMIS 19-5"
FULL = np.arange(300, 801, 1.0)
_, XTR, YTR = ct.load_side(f"{D}/14_04_26/nuestro", f"{D}/14_04_26/commercial", FULL, None)
NAMES = ["Methylene blue", "Congo red", "Rhodamine B", "Bromothymol blue"]
_, XTE, YTE = ct.load_side(f"{D}/test_samples190526/test.xls",
                           f"{D}/comercial_samples190526/samples.xls", FULL, NAMES)

RANGES = [(400, 750), (400, 780), (410, 780), (420, 780), (420, 750)]
SMOOTHS = [0, 15, 25, 45, 65]
CLIPS = [False, True]
# name -> (columns builder, n coefficients); t is wavelength scaled to [-1, 1]
def cols(X, T, kind):
    one = np.ones_like(X)
    return {"M1 scalar gain":           [X],
            "M2 gain+offset (const)":   [X, one],
            "M3 linear gain, no offset":[X, X*T],
            "M4 linear gain+offset":    [X, X*T, one, T],
            "M5 quadratic (6)":         [X, X*T, X*T**2, one, T, T**2],
            "M6 cubic (8)":             [X, X*T, X*T**2, X*T**3, one, T, T**2, T**3],
            "M7 linear gain + A^2 (3)": [X, X*T, X**2]}[kind]
NC = {"M1 scalar gain":1, "M2 gain+offset (const)":2, "M3 linear gain, no offset":2,
      "M4 linear gain+offset":4, "M5 quadratic (6)":6, "M6 cubic (8)":8, "M7 linear gain + A^2 (3)":3}
PW = "PW per-wavelength (722)"
PW_SMOOTH = [0, 31, 61, 101]

def sm(X, s): return np.array([ct.savgol(r, s) for r in X]) if s else X

def fit_predict(kind, Xtr, Ytr, Xte, band, s, clip, pw_s=0):
    A, B, Xt = sm(Xtr, s)[:, band], Ytr[:, band], sm(Xte, s)[:, band]
    w = FULL[band]; t = 2*(w - w[0])/(w[-1] - w[0]) - 1
    if kind == PW:
        a = np.zeros(len(w)); b = np.zeros(len(w))
        for j in range(len(w)):
            a[j], b[j] = np.polyfit(A[:, j], B[:, j], 1)
        if pw_s: a, b = ct.savgol(a, pw_s), ct.savgol(b, pw_s)
        P = a*Xt + b
    else:
        T = np.tile(t, (len(A), 1))
        M = np.stack([c.ravel() for c in cols(A, T, kind)], 1)
        c, *_ = np.linalg.lstsq(M, B.ravel(), rcond=None)
        Tt = np.tile(t, (len(Xt), 1))
        P = (np.stack([q.ravel() for q in cols(Xt, Tt, kind)], 1) @ c).reshape(Xt.shape)
    return np.maximum(P, 0) if clip else P

def score(P, Y, band): return [ct.rmse(P[i], Y[i, band]) for i in range(len(P))]

def loo(kind, band, s, clip, pw_s=0):
    e = []
    for i in range(len(XTR)):
        tr = [j for j in range(len(XTR)) if j != i]
        P = fit_predict(kind, XTR[tr], YTR[tr], XTR[i:i+1], band, s, clip, pw_s)
        e.append(score(P, YTR[i:i+1], band)[0])
    return float(np.mean(e))

EVAL = (FULL >= 420) & (FULL <= 780)          # all comparisons scored on one range

def lodo(kind, band, s, clip, pw_s=0):
    X = np.vstack([XTR, XTE]); Y = np.vstack([YTR, YTE]); e = []
    for i in range(len(X)):
        tr = [j for j in range(len(X)) if j != i]
        P = fit_predict(kind, X[tr], Y[tr], X[i:i+1], band, s, clip, pw_s)
        e.append(score(P, Y[i:i+1], band)[0])
    return np.array(e)

if __name__ == "__main__":
    print("\n=== C1(c): linearity of A_dev vs A_ref across the 9 calibration samples")
    for lam in (450, 550, 650, 750):
        j = int(np.where(FULL == lam)[0][0]); x, y = XTR[:, j], YTR[:, j]
        p1 = np.polyfit(x, y, 1); p2 = np.polyfit(x, y, 2)
        r1 = 1 - np.sum((y-np.polyval(p1, x))**2)/np.sum((y-y.mean())**2)
        r2 = 1 - np.sum((y-np.polyval(p2, x))**2)/np.sum((y-y.mean())**2)
        print(f"  {lam} nm: A_ref = {p1[0]:.2f} A_dev + {p1[1]:+.3f}  R2 lin {r1:.3f}  "
              f"R2 quad {r2:.3f}  (quad coef {p2[0]:+.2f}; A_dev range {x.min():.2f}-{x.max():.2f})")

    print("\n=== Baseline (no correction), 420-780 nm")
    base = score(XTE[:, EVAL], YTE, EVAL)
    print("  ", dict(zip(NAMES, np.round(base, 3))), "mean %.3f" % np.mean(base))

    print("\n=== C2/C4: each model with its hyperparameters chosen by LOO on calibration only")
    rows = []
    for kind in list(NC) + [PW]:
        grid = itertools.product(RANGES, SMOOTHS, CLIPS, PW_SMOOTH if kind == PW else [0])
        best = min(((loo(kind, (FULL >= lo) & (FULL <= hi), s, c, p), lo, hi, s, c, p)
                    for (lo, hi), s, c, p in grid), key=lambda r: r[0])
        l, lo, hi, s, c, p = best
        band = (FULL >= lo) & (FULL <= hi)
        # score once on validation, always on 420-780 so every row is comparable
        fitband = band & EVAL
        v = score(fit_predict(kind, XTR, YTR, XTE, fitband, s, c, p), YTE, fitband)
        vn = score(fit_predict(kind, XTR, YTR, XTE, fitband, s, False, p), YTE, fitband)
        e = lodo(kind, fitband, s, c, p)
        rows.append((kind, l, lo, hi, s, c, p, v, vn, e))
        print(f"  {kind:28s} LOO {l:.3f} | range {lo}-{hi} smooth {s} clip {int(c)}"
              f"{' pw_s '+str(p) if kind == PW else ''}")
        print(f"      validation per dye {np.round(v,3)} mean {np.mean(v):.3f}"
              f"   (unclipped mean {np.mean(vn):.3f})   LODO-13 {e.mean():.3f} +- {e.std(ddof=1):.3f}")

    print("\n=== C3: ablation with the proposed model (M4), 420-780 nm, validation mean RMSE")
    k = "M4 linear gain+offset"
    for lab, s, fit, clip in [("(a) none", 0, False, False), ("(b) smoothing only", 45, False, False),
                              ("(c) gain+offset only", 0, True, False), ("(d) smoothing + gain/offset", 45, True, False),
                              ("(e) (d) + clip at zero", 45, True, True), ("(f) (c) + clip, no smoothing", 0, True, True)]:
        if fit:
            v = score(fit_predict(k, XTR, YTR, XTE, EVAL, s, clip), YTE, EVAL)
        else:
            v = score(sm(XTE, s)[:, EVAL], YTE, EVAL)
        print(f"  {lab:32s} {np.round(v,3)} mean {np.mean(v):.3f}")

    print("\n=== C5/C7: band maxima and smoothing effect on peak height")
    for nm, x, y in zip(NAMES, XTE, YTE):
        m = EVAL
        lr, ld = FULL[m][np.argmax(y[m])], FULL[m][np.argmax(x[m])]
        ls = FULL[m][np.argmax(sm(x[None], 45)[0][m])]
        h = (sm(x[None], 45)[0][m].max() / x[m].max() - 1) * 100
        print(f"  {nm:17s} lambda_max ref {lr:.0f}  dev {ld:.0f} ({ld-lr:+.0f} nm)  dev smoothed {ls:.0f}"
              f"   peak height change from 45-nm smoothing {h:+.1f} %")
