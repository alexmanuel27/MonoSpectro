#!/usr/bin/env python3
"""Eje antiguo frente a eje con forma de Hg, modelo actual (2 coef) y con termino A^2 (3 coef)."""
import sys, numpy as np
sys.path.insert(0, "tools"); sys.path.insert(0, "pruebas")
import reanalysis_clean as R, calibration_transfer as ct, eje_hg as H
E = R.EVAL; W = R.FULL[E]; t = 2*(W - W[0])/(W[-1] - W[0]) - 1
def fitpred(Xtr, Ytr, Xte, quad, s=25):
    A, B, Xt = R.sm(Xtr, s)[:, E], Ytr[:, E], R.sm(Xte, s)[:, E]
    def cols(X): T = np.tile(t, (len(X), 1)); return [X, X*T] + ([X**2] if quad else [])
    c, *_ = np.linalg.lstsq(np.stack([q.ravel() for q in cols(A)], 1), B.ravel(), rcond=None)
    return np.maximum((np.stack([q.ravel() for q in cols(Xt)], 1) @ c).reshape(Xt.shape), 0)
def loo(X, Y, quad):
    return np.mean([ct.rmse(fitpred(np.delete(X, i, 0), np.delete(Y, i, 0), X[i:i+1], quad)[0], Y[i, E]) for i in range(len(X))])
if __name__ == "__main__":
    for eje, Xtr, Xte in [("antiguo", R.XTR, R.XTE), ("Hg", H.XTR, H.XTE)]:
        for quad in (False, True):
            v = [ct.rmse(p, y) for p, y in zip(fitpred(Xtr, R.YTR, Xte, quad), R.YTE[:, E])]
            print(f"eje {eje:7s} {'A^2 (3 coef)' if quad else 'actual (2 coef)':15s} LOO {loo(Xtr, R.YTR, quad):.3f}  "
                  f"MB {v[0]:.3f} CR {v[1]:.3f} RB {v[2]:.3f} BB {v[3]:.3f}  media(MB,CR,RB) {np.mean(v[:3]):.3f}")
