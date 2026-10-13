#!/usr/bin/env python3
"""Aplicar la calibracion de Hg (DATOS_V3/calibration_hg.json) a los datos de abril y mayo.
La camara/ROI no estaban en la misma posicion que hoy (el pixel 378 era ~505 nm en abril y es 404.7 nm hoy),
asi que la curva de Hg no se puede aplicar en pixeles absolutos. Se usa su FORMA (ley de dispersion):
    lambda_nueva(i) = P_hg(i + delta_sesion)
con delta_sesion elegido para que coincida lo mejor posible con la calibracion que la propia sesion
tenia en 420-780 nm. No se usa ningun espectro de referencia para elegir delta."""
import sys, glob, json, numpy as np, pandas as pd
sys.path.insert(0, "tools")
import reanalysis_clean as R, calibration_transfer as ct
D = "DATOS DE ARAMIS 19-5"
P_HG = json.load(open("DATOS_V3/calibration_hg.json"))["coeffs"]

def new_axis(w):
    i = np.arange(len(w)); m = (w >= 420) & (w <= 780)
    ds = np.arange(-1500, 1500, 0.25)
    err = [np.mean((np.polyval(P_HG, i[m] + d) - w[m])**2) for d in ds]
    d = ds[int(np.argmin(err))]
    return np.polyval(P_HG, i + d), d, float(np.sqrt(min(err)))

def num(s): return pd.to_numeric(s.astype(str).str.replace("|", "", regex=False).str.strip(), errors="coerce")

# abril: un archivo por colorante, mismo orden que R.XTR (glob ordenado)
rows, info = [], None
for f in sorted(glob.glob(f"{D}/14_04_26/nuestro/*.xlsx")):
    d = pd.read_excel(f).iloc[:, :2].values.astype(float)
    w2, delta, dif = new_axis(d[:, 0]); info = (delta, dif, d[:, 0])
    rows.append(np.interp(R.FULL, w2, d[:, 1]))
XTR = np.array(rows)
# mayo: columnas en el orden de test.xls, igual que R.XTE
t = pd.read_excel(f"{D}/test_samples190526/test.xls")
w = num(t.iloc[:, 0]); keep = w.notna(); w = w[keep].values
w2, dm, difm = new_axis(w)
XTE = np.array([np.interp(R.FULL, w2, num(t.iloc[:, k])[keep].values) for k in range(1, 5)])
YTR, YTE = R.YTR, R.YTE

if __name__ == "__main__":
    for name, (d, e, wold) in [("abril", info), ("mayo", (dm, difm, w))]:
        wn = new_axis(wold)[0]; m = (wold >= 400) & (wold <= 800)
        print(f"{name}: delta={d:.2f} px, rms vs eje antiguo en 420-780 = {e:.1f} nm; "
              f"diferencia nueva-antigua en 420/550/700 nm: " +
              " ".join(f"{np.interp(x, wold, wn)-x:+.1f}" for x in (420, 550, 700)))
