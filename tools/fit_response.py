#!/usr/bin/env python3
"""Fit the absorbance response model and write response.json for the app.

    python3 tools/fit_response.py MONOSPECTRO_DIR REFERENCE_DIR [-o response.json]

MONOSPECTRO_DIR holds the CSVs saved by the app (Save Abs), REFERENCE_DIR the same
samples measured on the reference instrument, as .xlsx/.csv with wavelength in the
first column and absorbance in the second. Files are paired by name (lime.csv with
lime.xlsx). Model, smoothing and range are the paper's:
    A_ref = (g0 + g1 t) A_dev + h A_dev^2,  25-nm Savitzky-Golay on A_dev, 420-780 nm.
It prints leave-one-out RMSE next to the do-nothing baseline: check it before using
the file."""
import argparse, glob, json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import spectro_math as sm

LO, HI, SMOOTH = 420, 780, 25
FULL = np.arange(300, 801, 1.0)
E = (FULL >= LO) & (FULL <= HI)
T = 2 * (FULL[E] - LO) / (HI - LO) - 1


def read_device(path):
    d = pd.read_csv(path, comment="#").sort_values("Wavelength_nm")
    return np.interp(FULL, d["Wavelength_nm"], d["abs"])


def read_reference(path):
    d = pd.read_excel(path) if path.lower().endswith((".xls", ".xlsx")) else pd.read_csv(path)
    d = d.iloc[:, :2].apply(pd.to_numeric, errors="coerce").dropna()
    d = d.sort_values(d.columns[0])
    return np.interp(FULL, d.iloc[:, 0], d.iloc[:, 1])


def fit(X, Y):
    A = np.array([sm.savgol(x, SMOOTH)[E] for x in X])
    B = Y[:, E]
    M = np.stack([A.ravel(), (A * T).ravel(), (A ** 2).ravel()], 1)
    return np.linalg.lstsq(M, B.ravel(), rcond=None)[0]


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
    a = ap.parse_args()
    refs = {os.path.splitext(os.path.basename(f))[0]: f for f in glob.glob(os.path.join(a.reference, "*"))
            if f.lower().endswith((".xlsx", ".xls", ".csv"))}
    names, X, Y = [], [], []
    for f in sorted(glob.glob(os.path.join(a.device, "*.csv"))):
        n = os.path.splitext(os.path.basename(f))[0]
        if n not in refs:
            print(f"  {n}: no reference file, skipped")
            continue
        names.append(n); X.append(read_device(f)); Y.append(read_reference(refs[n]))
    if len(names) < 4:
        sys.exit(f"need at least 4 pairs, found {len(names)}")
    X, Y = np.array(X), np.array(Y)
    c = fit(X, Y)
    loo = [rmse(predict(fit(np.delete(X, i, 0), np.delete(Y, i, 0)), X[i]), Y[i, E]) for i in range(len(X))]
    base = [rmse(X[i, E], Y[i, E]) for i in range(len(X))]
    print(f"{len(names)} pairs: {', '.join(names)}")
    print(f"g0={c[0]:.3f} g1={c[1]:.3f} h={c[2]:.3f}")
    print(f"leave-one-out RMSE {np.mean(loo):.3f}   (no correction {np.mean(base):.3f})")
    for n, l, b in zip(names, loo, base):
        print(f"  {n:12s} {b:.3f} -> {l:.3f}")
    model = {"g0": float(c[0]), "g1": float(c[1]), "h": float(c[2]), "lambda_min": LO, "lambda_max": HI,
             "smooth_nm": SMOOTH, "pairs": names}
    with open(a.out, "w") as f:
        json.dump(model, f, indent=1)
    print(f"wrote {a.out} - copy it next to app.py on the Pi and restart the app")


if __name__ == "__main__":
    main()
