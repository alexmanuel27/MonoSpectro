#!/usr/bin/env python3
"""Fit the absorbance response model and write response.json for the app.

    python3 tools/fit_response.py MONOSPECTRO_DIR REFERENCE_DIR [-o response.json]

MONOSPECTRO_DIR holds the CSVs saved by the app (Save Abs), REFERENCE_DIR the same
samples measured on the reference instrument, as .xlsx/.csv with wavelength in the
first column and absorbance in the second. Files are paired by name (lime.csv with
lime.xlsx). Model: A_ref = (g0 + g1 t) A_dev [+ h A_dev^2 with --quadratic],
25-nm Savitzky-Golay on A_dev, 420-780 nm, fitted where A_ref <= --max-ref.
Load the resulting JSON from the web interface (Abs correction card) or copy it next
to app.py as response.json.
It prints leave-one-out RMSE next to the do-nothing baseline: check it before using
the file."""
import argparse, glob, io, json, os, sys, time
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import spectro_math as sm

LO, HI, SMOOTH = 420, 780, 25
FULL = np.arange(300, 801, 1.0)
E = (FULL >= LO) & (FULL <= HI)
T = 2 * (FULL[E] - LO) / (HI - LO) - 1


BLACK_LEVEL = 64.0   # OV9281 RAW10 black level; measured 64.0 +/- 0.1 at gain 1


def read_device(path):
    """Absorbance recomputed from the raw intensities in the CSV. A sample saved
    without a dark (I_dark all zero) gets the sensor black level subtracted, since
    leaving it in compresses every absorbance."""
    d = pd.read_csv(path, comment="#").sort_values("Wavelength_nm")
    if {"I_sample", "I_blank"} <= set(d.columns):
        dark = d["I_dark"] if "I_dark" in d and d["I_dark"].abs().max() > 0 else BLACK_LEVEL
        if np.isscalar(dark):
            print(f"  {os.path.basename(path)}: no dark in the file, subtracting black level {BLACK_LEVEL:.0f}")
        a = sm.absorbance(d["I_sample"], d["I_blank"], dark)
    else:
        a = d["abs"].to_numpy()                       # older files: absorbance only
    return np.interp(FULL, d["Wavelength_nm"], a)


def read_reference(path):
    """Two columns, wavelength then absorbance. Skips instrument preambles such as
    the Optizen's 'Scan,... / Mode,ABS / ...' lines before the header."""
    if path.lower().endswith((".xls", ".xlsx")):
        d = pd.read_excel(path)
    else:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
        start = next((k for k, l in enumerate(lines) if l.strip().lower().startswith("wavelength")), None)
        d = pd.read_csv(io.StringIO("\n".join(lines[start:] if start is not None else lines)))
    d = d.iloc[:, :2].apply(pd.to_numeric, errors="coerce").dropna()
    d = d.sort_values(d.columns[0])
    return np.interp(FULL, d.iloc[:, 0], d.iloc[:, 1])


def fit(X, Y, max_ref, quad):
    """Least squares on the points where the reference is below max_ref: above it
    MonoSpectro's absorbance flattens (stray light) and no gain model can follow it."""
    A = np.array([sm.savgol(x, SMOOTH)[E] for x in X]); B = Y[:, E]
    m = B <= max_ref
    t = np.broadcast_to(T, A.shape)
    cols = [A[m], (A * t)[m]] + ([(A ** 2)[m]] if quad else [])
    c = np.linalg.lstsq(np.stack(cols, 1), B[m], rcond=None)[0]
    return np.append(c, 0.0) if not quad else c


def predict(c, x):
    a = sm.savgol(x, SMOOTH)[E]
    return np.maximum((c[0] + c[1] * T) * a + c[2] * a ** 2, 0)


def rmse(p, y):
    return float(np.sqrt(np.mean((p - y) ** 2)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("device")
    ap.add_argument("reference")
    ap.add_argument("-o", "--out", default="response.json")
    ap.add_argument("--max-ref", type=float, default=1.2,
                    help="fit and score only where the reference absorbance is at most this (default 1.2)")
    ap.add_argument("--quadratic", action="store_true",
                    help="also fit the h*A^2 term (needed for the old 8-bit ISP data, not for RAW)")
    a = ap.parse_args()
    refs = {os.path.splitext(os.path.basename(f))[0]: f for f in glob.glob(os.path.join(a.reference, "*"))
            if f.lower().endswith((".xlsx", ".xls", ".csv"))}
    names, X, Y = [], [], []
    for f in sorted(glob.glob(os.path.join(a.device, "*.csv"))):
        n = os.path.splitext(os.path.basename(f))[0]
        if n.startswith(("dark_", "blank_")):
            continue
        if n not in refs:
            print(f"  {n}: no reference file, skipped")
            continue
        names.append(n); X.append(read_device(f)); Y.append(read_reference(refs[n]))
    if len(names) < 3:
        sys.exit(f"need at least 3 pairs, found {len(names)}")
    if len(names) < 6:
        print(f"  only {len(names)} pairs: the fit works, but treat the error estimate as rough")
    X, Y = np.array(X), np.array(Y)
    c = fit(X, Y, a.max_ref, a.quadratic)
    ok = [Y[i, E] <= a.max_ref for i in range(len(X))]
    loo = [rmse(predict(fit(np.delete(X, i, 0), np.delete(Y, i, 0), a.max_ref, a.quadratic), X[i])[ok[i]],
                Y[i, E][ok[i]]) for i in range(len(X))]
    base = [rmse(sm.savgol(X[i], SMOOTH)[E][ok[i]], Y[i, E][ok[i]]) for i in range(len(X))]
    print(f"{len(names)} pairs: {', '.join(names)}")
    print(f"g0={c[0]:.3f} g1={c[1]:.3f} h={c[2]:.3f}")
    print(f"leave-one-out RMSE {np.mean(loo):.3f}   (no correction {np.mean(base):.3f}),"
          f" scored where A_ref <= {a.max_ref}")
    for n, l, b in zip(names, loo, base):
        print(f"  {n:12s} {b:.3f} -> {l:.3f}")
    model = {"g0": float(c[0]), "g1": float(c[1]), "h": float(c[2]), "lambda_min": LO, "lambda_max": HI,
             "smooth_nm": SMOOTH, "max_ref": a.max_ref, "pairs": names,
             "rmse_loo": round(float(np.mean(loo)), 4), "rmse_uncorrected": round(float(np.mean(base)), 4),
             "fitted": time.strftime("%Y-%m-%d")}
    with open(a.out, "w") as f:
        json.dump(model, f, indent=1)
    print(f"wrote {a.out} - load it from the web interface (Abs correction card, Load .json)")


if __name__ == "__main__":
    main()
