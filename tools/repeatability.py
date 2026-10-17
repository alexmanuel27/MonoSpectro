#!/usr/bin/env python3
"""Repeatability figures of the letter (Sec. V) from DATOS_V3/rep_*.csv (not in the repo).
RSD of the mean absorbance within +-5 nm of the band maximum.
    python3 tools/repeatability.py"""
import numpy as np
EXCLUDED = {("rojo", 5)}   # reading saved under the wrong label
def load(f):
    d = np.genfromtxt(f, delimiter=",", names=True); w = d["Wavelength_nm"]; m = (w >= 420) & (w <= 780)
    return w[m], d["abs"][m]
rsd = lambda v: 100*np.std(v, ddof=1)/np.mean(v)
for c in ["lima", "rojo", "uva"]:
    keep = [r for r in range(1, 6) if (c, r) not in EXCLUDED]
    w, _ = load(f"DATOS_V3/rep_{c}_prep1_r1.csv")
    A = np.array([load(f"DATOS_V3/rep_{c}_prep1_r{r}.csv")[1] for r in keep]); win = np.abs(w - w[np.argmax(A.mean(0))]) <= 5
    preps = [A.mean(0)[win].mean()] + [load(f"DATOS_V3/rep_{c}_prep{k}.csv")[1][win].mean() for k in (2, 3)]
    print(f"{c:5s} readings RSD {rsd(A[:, win].mean(1)):.2f} %   preparations RSD {rsd(preps):.2f} %")
