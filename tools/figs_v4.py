#!/usr/bin/env python3
"""Figures 2 and 3 of the V4 letter: A_ref = (g0 + g1 t) A_dev + h A_dev^2, three
validation dyes, 25-nm input smoothing, clip at zero.
    python3 tools/figs_v4.py OUTDIR [PHOTO]"""
import sys, numpy as np
sys.path.insert(0, "tools")
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import reanalysis_clean as R, calibration_transfer as ct

out = sys.argv[1] if len(sys.argv) > 1 else "."
K, E, S = "M7 linear gain + A^2 (3)", R.EVAL, 25
W = R.FULL[E]; t = 2*(W - W[0])/(W[-1] - W[0]) - 1
A, B = R.sm(R.XTR, S)[:, E], R.YTR[:, E]
T = np.tile(t, (len(A), 1))
g0, g1, h = np.linalg.lstsq(np.stack([A.ravel(), (A*T).ravel(), (A**2).ravel()], 1), B.ravel(), rcond=None)[0]
g = g0 + g1*t
pa = np.array([np.polyfit(A[:, j], B[:, j], 1)[0] for j in range(len(W))])
# bootstrap over the nine calibration samples (as in table_v4.py): spread of g(lambda)
def fit3(idx):
    a, b = A[idx], B[idx]; Tt = np.tile(t, (len(idx), 1))
    return np.linalg.lstsq(np.stack([a.ravel(), (a*Tt).ravel(), (a**2).ravel()], 1), b.ravel(), rcond=None)[0]
bs = np.array([fit3(r) for r in np.random.default_rng(0).integers(0, 9, (2000, 9))])
gsd = np.std(bs[:, :1] + bs[:, 1:2]*t, axis=0)


SURFACE, INK, MUTED, GRID = "#ffffff", "#0b0b0b", "#52514e", "#e2e1dd"
C_J, C_P = "#2a78d6", "#eb6834"
fig, (a1, a2) = plt.subplots(2, 1, figsize=(3.4, 3.3), gridspec_kw=dict(height_ratios=[1, 1.25]))
for ax in (a1, a2):
    ax.grid(True, color=GRID, lw=0.5); ax.set_axisbelow(True)
    ax.tick_params(labelsize=5.4, colors=MUTED, length=2.5)
    for sd in ("top", "right"): ax.spines[sd].set_visible(False)
    for sd in ("left", "bottom"): ax.spines[sd].set_color(GRID)
for ax, lab in ((a1, "(a)"), (a2, "(b)")):
    ax.text(-0.13, 1.04, lab, transform=ax.transAxes, fontsize=7, fontweight="bold", color=INK, va="bottom")
a1.plot(W, pa, color=C_P, lw=1.0, ls=(0, (3.5, 2)))
a1.fill_between(W, g - gsd, g + gsd, color=C_J, alpha=0.18, lw=0)
a1.plot(W, g, color=C_J, lw=1.8)
a1.set_xlabel("Wavelength (nm)", fontsize=6.2, color=INK, fontweight="bold")
a1.set_ylabel("g", fontsize=7.7, fontweight="bold", fontstyle="italic", rotation=0, labelpad=8, va="center")
a1.legend(handles=[Line2D([], [], color=C_J, lw=1.8, label=r"$g(\lambda)$, Equation (2)"),
                   plt.Rectangle((0, 0), 1, 1, color=C_J, alpha=0.18, lw=0, label="$\\pm$1 s.d. (bootstrap)"),
                   Line2D([], [], color=C_P, lw=1.0, ls=(0, (3.5, 2)), label="per-wavelength gain")],
          frameon=False, fontsize=5.4, loc="upper right")
cols = ["#1f4e9c", "#2a9d8f", "#d4a017", "#b5446e"]
xx = np.linspace(0, 0.7, 60)
for lam, col in zip((450, 550, 650, 750), cols):
    j = int(np.where(W == lam)[0][0])
    a2.scatter(A[:, j], B[:, j], s=9, color=col, edgecolor="white", linewidth=0.4, zorder=3, label=f"{lam} nm")
    a2.plot(xx, g[j]*xx + h*xx**2, color=col, lw=0.9, zorder=2)
for k in (1, 2, 5):                                  # guide lines A_ref = k A_dev
    a2.plot(xx, k*xx, color=MUTED, lw=0.5, ls=":", zorder=1)
    xe = min(0.7, 3.4/k); a2.text(xe, k*xe, f"$\\times${k}", fontsize=5.0, color=MUTED, ha="left" if k == 1 else "right", va="bottom")
a2.set_xlim(-0.05, 0.72); a2.set_ylim(-0.1, 4.0); a2.set_yticks([0, 1, 2, 3])
a2.set_xlabel(r"$A_\mathrm{dev}$", fontsize=6.6, color=INK, fontweight="bold")
a2.set_ylabel(r"$A_\mathrm{ref}$", fontsize=6.6, color=INK, fontweight="bold")
h1, l1_ = a2.get_legend_handles_labels()
h1 += [Line2D([], [], color=INK, lw=0.9), Line2D([], [], color=MUTED, lw=0.5, ls=":")]
l1_ += ["Equation (2)", r"$A_\mathrm{ref} = k\,A_\mathrm{dev}$"]
a2.legend(h1, l1_, frameon=False, fontsize=5.0, loc="upper left", ncols=2, handletextpad=0.3, columnspacing=0.8)
fig.tight_layout(pad=0.4, h_pad=0.8)
fig.savefig(f"{out}/fig2_response_function.png", dpi=300, facecolor=SURFACE)
plt.close(fig)

ORDER = [0, 2, 1]                                  # methylene blue, rhodamine B, congo red: as in the photo
XV, YV = R.XTE[ORDER], R.YTE[ORDER]
P = np.maximum(R.fit_predict(K, R.XTR, R.YTR, XV, E, S, False), 0)
photo = sys.argv[2] if len(sys.argv) > 2 else None
ct.plot_validation(W, [R.NAMES[i] for i in ORDER], XV[:, E], P, YV[:, E], f"{out}/fig4_test_validation.png",
                   0, 0, column=True, photo=photo)
print(f"g0={g0:.3f} g1={g1:.3f} h={h:.3f}; per dye", np.round(R.score(P, YV, E), 3))
