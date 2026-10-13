#!/usr/bin/env python3
"""Las 3 graficas de pruebas/: comercial, cruda y calibrada con A_ref = (g0+g1 t) A + h A^2.
    python3 pruebas/_archivo/graficas.py      (desde la raiz del repo)"""
import sys, numpy as np
sys.path.insert(0, "tools")
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
import reanalysis_clean as R, calibration_transfer as ct
E = R.EVAL; W = R.FULL[E]; t = 2*(W - W[0])/(W[-1] - W[0]) - 1
def cols(X): return [X, X*np.tile(t, (len(X), 1)), X**2]
A, B, Xt = R.sm(R.XTR, 25)[:, E], R.YTR[:, E], R.sm(R.XTE, 25)[:, E]
c, *_ = np.linalg.lstsq(np.stack([q.ravel() for q in cols(A)], 1), B.ravel(), rcond=None)
P = np.maximum((np.stack([q.ravel() for q in cols(Xt)], 1) @ c).reshape(Xt.shape), 0)
r2 = lambda p, y: 1 - np.sum((y - p)**2)/np.sum((y - y.mean())**2)
print("coef g0 g1 h:", np.round(c, 3))
for i in (0, 1, 2):
    y, x = R.YTE[i, E], R.XTE[i, E]
    fig, ax = plt.subplots(figsize=(6, 3.8))
    ax.plot(W, y, color="#222", lw=2, ls="--", label="Comercial (K Lab Alpha)")
    ax.plot(W, x, color="#eb6834", lw=1, label=f"MonoSpectro cruda (RMSE {ct.rmse(x, y):.3f})")
    ax.plot(W, P[i], color="#1f4e9c", lw=2, label=f"MonoSpectro calibrada (RMSE {ct.rmse(P[i], y):.3f})")
    ax.set_title(R.NAMES[i], loc="left"); ax.set_xlabel("Longitud de onda (nm)"); ax.set_ylabel("Absorbancia")
    ax.set_xlim(W[0], W[-1]); ax.grid(alpha=0.3); ax.legend(frameon=False, fontsize=8)
    fig.tight_layout(); fig.savefig(f"pruebas/{i+1}_{R.NAMES[i].replace(' ', '_')}.png", dpi=200)
    print(f"{R.NAMES[i]}: RMSE {ct.rmse(x, y):.3f} -> {ct.rmse(P[i], y):.3f}  R2 {r2(x, y):.3f} -> {r2(P[i], y):.3f}")
