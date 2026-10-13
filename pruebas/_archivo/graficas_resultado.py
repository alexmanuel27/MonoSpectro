#!/usr/bin/env python3
"""Las 4 muestras de validacion (mayo): senal comercial, cruda y calibrada.
Modelo actual del paper (V3): M3 ganancia lineal sin offset, suavizado 25 nm, max(0,x), 420-780 nm.
    python3 pruebas/graficas_resultado.py        (desde la raiz del repo)"""
import sys, numpy as np
sys.path.insert(0, "tools")
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import reanalysis_clean as R, calibration_transfer as ct

K, E = "M3 linear gain, no offset", R.EVAL
W = R.FULL[E]
P = np.maximum(R.fit_predict(K, R.XTR, R.YTR, R.XTE, E, 25, False), 0)
raw, ref = R.XTE[:, E], R.YTE[:, E]
r2 = lambda p, y: 1 - np.sum((y - p)**2) / np.sum((y - y.mean())**2)

for i, name in enumerate(R.NAMES):
    fig, ax = plt.subplots(figsize=(6, 3.8))
    ax.plot(W, ref[i], color="#222", lw=2, ls="--", label="Comercial (K Lab Alpha)")
    ax.plot(W, raw[i], color="#eb6834", lw=1.2, label="MonoSpectro cruda")
    ax.plot(W, P[i], color="#2a78d6", lw=2, label="MonoSpectro calibrada")
    ax.set_title(f"{name}   RMSE {ct.rmse(raw[i], ref[i]):.3f} → {ct.rmse(P[i], ref[i]):.3f}   "
                 f"R² {r2(raw[i], ref[i]):.2f} → {r2(P[i], ref[i]):.2f}", fontsize=10, loc="left")
    ax.set_xlabel("Longitud de onda (nm)"); ax.set_ylabel("Absorbancia")
    ax.set_xlim(W[0], W[-1]); ax.grid(alpha=0.3); ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    f = f"pruebas/{i+1}_{name.replace(' ', '_')}.png"; fig.savefig(f, dpi=200); plt.close(fig)
    print(f"{name:17s} RMSE cruda {ct.rmse(raw[i], ref[i]):.3f}  calibrada {ct.rmse(P[i], ref[i]):.3f}   "
          f"R2 cruda {r2(raw[i], ref[i]):.3f}  calibrada {r2(P[i], ref[i]):.3f}   -> {f}")
