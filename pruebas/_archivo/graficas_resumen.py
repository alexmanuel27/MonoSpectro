#!/usr/bin/env python3
"""Las 3 graficas del resumen: azul de metileno, rojo Congo y rodamina B, eje original.
Comercial, cruda, modelo del paper (2 coef) y modelo con termino A^2 (3 coef)."""
import sys, numpy as np
sys.path.insert(0, "tools"); sys.path.insert(0, "pruebas")
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
import reanalysis_clean as R, calibration_transfer as ct, eje_hg_modelos as M
E = R.EVAL; W = R.FULL[E]
P2, P3 = M.fitpred(R.XTR, R.YTR, R.XTE, False), M.fitpred(R.XTR, R.YTR, R.XTE, True)
r2 = lambda p, y: 1 - np.sum((y - p)**2)/np.sum((y - y.mean())**2)
for i in (0, 1, 2):
    y, x = R.YTE[i, E], R.XTE[i, E]
    fig, ax = plt.subplots(figsize=(6, 3.8))
    ax.plot(W, y, color="#222", lw=2, ls="--", label="Comercial (K Lab Alpha)")
    ax.plot(W, x, color="#eb6834", lw=1, label=f"MonoSpectro cruda (RMSE {ct.rmse(x, y):.3f})")
    ax.plot(W, P2[i], color="#9bbbe8", lw=1.8, label=f"Calibrada, 2 coef (RMSE {ct.rmse(P2[i], y):.3f})")
    ax.plot(W, P3[i], color="#1f4e9c", lw=2, label=f"Calibrada, + A², 3 coef (RMSE {ct.rmse(P3[i], y):.3f})")
    ax.set_title(R.NAMES[i], loc="left"); ax.set_xlabel("Longitud de onda (nm)"); ax.set_ylabel("Absorbancia")
    ax.set_xlim(W[0], W[-1]); ax.grid(alpha=0.3); ax.legend(frameon=False, fontsize=8)
    fig.tight_layout(); fig.savefig(f"pruebas/resumen_{i+1}_{R.NAMES[i].replace(' ', '_')}.png", dpi=200)
    print(f"{R.NAMES[i]}|{ct.rmse(x,y):.3f}|{r2(x,y):.3f}|{ct.rmse(P2[i],y):.3f}|{r2(P2[i],y):.3f}|{ct.rmse(P3[i],y):.3f}|{r2(P3[i],y):.3f}")
Y = R.YTE[:3, E]
for lab, P in (("cruda", R.XTE[:3, E]), ("2coef", P2[:3]), ("3coef", P3[:3])):
    print(f"POOL {lab} R2 {r2(P.ravel(), Y.ravel()):.3f} n {Y.size}")
