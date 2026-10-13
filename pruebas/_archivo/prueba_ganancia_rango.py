#!/usr/bin/env python3
"""Igual que prueba_ganancia.py pero ajustando y puntuando el LOO solo donde A_ref < LIM
(rango util del equipo). La validacion de mayo se puntua en todo el espectro y tambien < LIM."""
import sys, numpy as np
sys.path.insert(0, "tools")
import reanalysis_clean as R, calibration_transfer as ct
E = R.EVAL; W = R.FULL[E]; t = 2*(W - W[0])/(W[-1] - W[0]) - 1
def fitpred(Xtr, Ytr, Xte, k, s, lim):
    A, B, Xt = R.sm(Xtr, s)[:, E], Ytr[:, E], R.sm(Xte, s)[:, E]
    T = np.tile(t, (len(A), 1)); m = (B < lim).ravel()
    M = np.stack([(A*T**j).ravel() for j in range(k+1)], 1)
    c, *_ = np.linalg.lstsq(M[m], B.ravel()[m], rcond=None)
    return np.maximum(sum(c[j]*t**j for j in range(k+1))*Xt, 0)
def r(p, y, lim): m = y < lim; return ct.rmse(p[m], y[m])
for lim in (1.0, 1.5, 2.0, 99):
    for k in range(0, 5):
        loo = np.mean([r(fitpred(np.delete(R.XTR, i, 0), np.delete(R.YTR, i, 0), R.XTR[i:i+1], k, 25, lim)[0], R.YTR[i, E], lim)
                       for i in range(len(R.XTR))])
        P = fitpred(R.XTR, R.YTR, R.XTE, k, 25, lim)
        v = [ct.rmse(p, y) for p, y in zip(P, R.YTE[:, E])]
        print(f"lim={lim:4} grado={k}  LOO {loo:.3f}   val MB {v[0]:.3f} CR {v[1]:.3f} RB {v[2]:.3f} BB {v[3]:.3f}  media {np.mean(v):.3f}")
