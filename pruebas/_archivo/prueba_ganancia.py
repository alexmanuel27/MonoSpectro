#!/usr/bin/env python3
"""Ganancia sin offset, polinomio de grado k en lambda: A_ref = (c0 + c1 t + ... + ck t^k) A_dev.
Grado y suavizado elegidos por LOO en las 9 de calibracion; mayo puntuado una vez."""
import sys, numpy as np
sys.path.insert(0, "tools")
import reanalysis_clean as R, calibration_transfer as ct
E = R.EVAL; W = R.FULL[E]; t = 2*(W - W[0])/(W[-1] - W[0]) - 1
def fitpred(Xtr, Ytr, Xte, k, s):
    A, B, Xt = R.sm(Xtr, s)[:, E], Ytr[:, E], R.sm(Xte, s)[:, E]
    T = np.tile(t, (len(A), 1)); M = np.stack([(A*T**j).ravel() for j in range(k+1)], 1)
    c, *_ = np.linalg.lstsq(M, B.ravel(), rcond=None)
    return np.maximum(sum(c[j]*t**j for j in range(k+1))*Xt, 0)
for s in (15, 25, 45):
    for k in range(0, 6):
        loo = np.mean([ct.rmse(fitpred(np.delete(R.XTR, i, 0), np.delete(R.YTR, i, 0), R.XTR[i:i+1], k, s)[0], R.YTR[i, E])
                       for i in range(len(R.XTR))])
        v = [ct.rmse(p, y) for p, y in zip(fitpred(R.XTR, R.YTR, R.XTE, k, s), R.YTE[:, E])]
        print(f"s={s:2d} grado={k}  LOO {loo:.3f}   val MB {v[0]:.3f} CR {v[1]:.3f} RB {v[2]:.3f} BB {v[3]:.3f}  media {np.mean(v):.3f}")
