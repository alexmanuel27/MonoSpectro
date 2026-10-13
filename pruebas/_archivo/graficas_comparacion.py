#!/usr/bin/env python3
"""Azul de metileno y bromotimol: modelo actual (2 coef) frente a A_ref = (g0+g1 t) A + h A^2 (3 coef)."""
import sys, numpy as np
sys.path.insert(0, "tools"); sys.path.insert(0, "pruebas")
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
import reanalysis_clean as R, calibration_transfer as ct, prueba_no_lineal as N
E = R.EVAL; W = R.FULL[E]
P1, P2 = N.fitpred(R.XTR, R.YTR, R.XTE, (1,)), N.fitpred(R.XTR, R.YTR, R.XTE, (1, 0))
for i in (0, 3):
    y, x = R.YTE[i, E], R.XTE[i, E]
    fig, ax = plt.subplots(figsize=(6, 3.8))
    ax.plot(W, y, color="#222", lw=2, ls="--", label="Comercial")
    ax.plot(W, x, color="#eb6834", lw=1, label="Cruda")
    ax.plot(W, P1[i], color="#9bbbe8", lw=1.8, label=f"Actual, 2 coef (RMSE {ct.rmse(P1[i], y):.3f})")
    ax.plot(W, P2[i], color="#1f4e9c", lw=2, label=f"+ término A² , 3 coef (RMSE {ct.rmse(P2[i], y):.3f})")
    ax.set_title(R.NAMES[i], loc="left"); ax.set_xlabel("Longitud de onda (nm)"); ax.set_ylabel("Absorbancia")
    ax.set_xlim(W[0], W[-1]); ax.grid(alpha=0.3); ax.legend(frameon=False, fontsize=8)
    fig.tight_layout(); fig.savefig(f"pruebas/comparacion_{R.NAMES[i].replace(' ', '_')}.png", dpi=200)
