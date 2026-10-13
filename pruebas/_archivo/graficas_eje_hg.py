#!/usr/bin/env python3
"""Azul de metileno, rojo Congo y rodamina B con el modelo A^2 (3 coef): eje antiguo frente a eje Hg."""
import sys, numpy as np
sys.path.insert(0, "tools"); sys.path.insert(0, "pruebas")
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
import reanalysis_clean as R, calibration_transfer as ct, eje_hg as H, eje_hg_modelos as M
E = R.EVAL; W = R.FULL[E]
Pa = M.fitpred(R.XTR, R.YTR, R.XTE, True); Ph = M.fitpred(H.XTR, R.YTR, H.XTE, True)
for i in (0, 1, 2):
    y = R.YTE[i, E]
    fig, ax = plt.subplots(figsize=(6, 3.8))
    ax.plot(W, y, color="#222", lw=2, ls="--", label="Comercial")
    ax.plot(W, R.XTE[i, E], color="#eb6834", lw=1, label="Cruda (eje antiguo)")
    ax.plot(W, Pa[i], color="#1f4e9c", lw=2, label=f"Calibrada, eje antiguo (RMSE {ct.rmse(Pa[i], y):.3f})")
    ax.plot(W, Ph[i], color="#2a9d8f", lw=1.6, label=f"Calibrada, eje Hg (RMSE {ct.rmse(Ph[i], y):.3f})")
    ax.set_title(f"{R.NAMES[i]} — modelo con término A² (3 coef)", loc="left", fontsize=10)
    ax.set_xlabel("Longitud de onda (nm)"); ax.set_ylabel("Absorbancia")
    ax.set_xlim(W[0], W[-1]); ax.grid(alpha=0.3); ax.legend(frameon=False, fontsize=8)
    fig.tight_layout(); fig.savefig(f"pruebas/ejeHg_{i+1}_{R.NAMES[i].replace(' ', '_')}.png", dpi=200)
