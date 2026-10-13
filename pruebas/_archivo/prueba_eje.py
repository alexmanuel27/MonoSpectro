#!/usr/bin/env python3
"""Hipotesis: parte del error de azul de metileno y bromotimol es del eje lambda del equipo
(picos desplazados +18 nm en el azul y -8 nm en el rojo). Se corrige el eje con
d(lambda) = d0 + d1 t + d2 t^2 (nm), elegido SOLO con las 9 muestras de calibracion
(abril), y se aplica igual a las 4 de mayo. Modelo de absorbancia: Eq.3 (2 coef), 25 nm, max(0,x)."""
import sys, itertools, numpy as np
sys.path.insert(0, "tools")
import reanalysis_clean as R, calibration_transfer as ct
F, E = R.FULL, R.EVAL
W = F[E]; t = 2*(W - W[0])/(W[-1] - W[0]) - 1
tf = 2*(F - W[0])/(W[-1] - W[0]) - 1

def warp(X, d):                       # X'(lambda) = X(lambda + d(lambda))
    dl = d[0] + d[1]*tf + d[2]*tf**2
    return np.array([np.interp(F + dl, F, x) for x in X])

def fit(A, B):
    M = np.stack([A.ravel(), (A*np.tile(t, (len(A), 1))).ravel()], 1)
    c, *_ = np.linalg.lstsq(M, B.ravel(), rcond=None); return c
def apply(c, A): return np.maximum((c[0] + c[1]*t)*A, 0)
def prep(X, d): return R.sm(warp(X, d), 25)[:, E]

def best_warp(Xtr, Ytr, grid):
    B = Ytr[:, E]; best = None
    for d in grid:
        A = prep(Xtr, d); e = np.sqrt(np.mean((apply(fit(A, B), A) - B)**2))
        if best is None or e < best[0]: best = (e, d)
    return best[1]

g0 = np.arange(-20, 21, 2.0); g1 = np.arange(-20, 21, 4.0)
grids = {"sin correccion": [(0, 0, 0)],
         "desplazamiento": [(a, 0, 0) for a in g0],
         "lineal": [(a, b, 0) for a in g0 for b in g1],
         "cuadratica": [(a, b, c) for a in g0[::2] for b in g1 for c in g1]}
for name, grid in grids.items():
    loo = []
    for i in range(len(R.XTR)):
        tr = [j for j in range(len(R.XTR)) if j != i]
        d = best_warp(R.XTR[tr], R.YTR[tr], grid)
        c = fit(prep(R.XTR[tr], d), R.YTR[tr][:, E])
        loo.append(ct.rmse(apply(c, prep(R.XTR[i:i+1], d))[0], R.YTR[i, E]))
    d = best_warp(R.XTR, R.YTR, grid); c = fit(prep(R.XTR, d), R.YTR[:, E])
    v = [ct.rmse(p, y) for p, y in zip(apply(c, prep(R.XTE, d)), R.YTE[:, E])]
    print(f"{name:15s} d={tuple(float(x) for x in d)}  LOO calib {np.mean(loo):.3f}   validacion {np.round(v,3)} media {np.mean(v):.3f}", flush=True)
