#!/usr/bin/env python3
"""La ganancia depende de la absorbancia: A_ref = g(t) A_dev + h(t) A_dev^2 (+ h3 A_dev^3).
g, h polinomios en t (lambda escalada). Sin offset. LOO en calibracion; mayo una vez."""
import sys, numpy as np
sys.path.insert(0, "tools")
import reanalysis_clean as R, calibration_transfer as ct
E = R.EVAL; W = R.FULL[E]; t = 2*(W - W[0])/(W[-1] - W[0]) - 1
def cols(A, T, spec):            # spec: tuple of polynomial degrees in t for A^1, A^2, A^3 ...
    return [A**(p+1)*T**j for p, dg in enumerate(spec) for j in range(dg+1)]
def fitpred(Xtr, Ytr, Xte, spec, s=25):
    A, B, Xt = R.sm(Xtr, s)[:, E], Ytr[:, E], R.sm(Xte, s)[:, E]
    T = np.tile(t, (len(A), 1)); Tt = np.tile(t, (len(Xt), 1))
    M = np.stack([c.ravel() for c in cols(A, T, spec)], 1)
    c, *_ = np.linalg.lstsq(M, B.ravel(), rcond=None)
    P = (np.stack([q.ravel() for q in cols(Xt, Tt, spec)], 1) @ c).reshape(Xt.shape)
    return np.maximum(P, 0)
specs = [(1,), (1, 0), (1, 1), (2, 0), (2, 1), (1, 0, 0), (1, 1, 0)]
for spec in specs:
    loo = np.mean([ct.rmse(fitpred(np.delete(R.XTR, i, 0), np.delete(R.YTR, i, 0), R.XTR[i:i+1], spec)[0], R.YTR[i, E])
                   for i in range(len(R.XTR))])
    v = [ct.rmse(p, y) for p, y in zip(fitpred(R.XTR, R.YTR, R.XTE, spec), R.YTE[:, E])]
    print(f"spec={str(spec):10s} ncoef={sum(d+1 for d in spec)}  LOO {loo:.3f}   val MB {v[0]:.3f} CR {v[1]:.3f} RB {v[2]:.3f} BB {v[3]:.3f}  media {np.mean(v):.3f}")
