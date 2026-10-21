"""The numbers MonoSpectro computes, in one place so the app on the Pi and the
analysis on the desktop cannot drift apart: absorbance from averaged spectra,
the Savitzky-Golay smoother and the absorbance response model.

    python3 spectro_math.py      runs the self-check
"""
import numpy as np


def absorbance(sample, blank, dark=None):
    """A = log10((I0 - D) / (I - D)). Both terms are floored at one count so a
    column with no light gives a finite ceiling instead of infinity."""
    d = 0.0 if dark is None else np.asarray(dark, float)
    i0 = np.maximum(np.asarray(blank, float) - d, 1.0)
    i = np.maximum(np.asarray(sample, float) - d, 1.0)
    return np.log10(i0 / i)


def savgol(y, win, poly=2):
    """Savitzky-Golay smoother, polynomial-extrapolated at the edges
    (same as tools/calibration_transfer.py)."""
    y = np.asarray(y, float)
    if not win or win < 3 or win >= len(y):
        return y
    win |= 1
    half = win // 2
    xs = np.arange(-half, half + 1, dtype=float)
    V = np.vander(xs, poly + 1, increasing=True)
    out = np.convolve(y, np.linalg.pinv(V)[0][::-1], mode="same")
    for edge in (0, 1):
        seg = y[:win] if edge == 0 else y[-win:]
        c = np.linalg.lstsq(V, seg, rcond=None)[0]
        for k in (range(half) if edge == 0 else range(win - half, win)):
            out[k if edge == 0 else len(y) - win + k] = np.polynomial.polynomial.polyval(xs[k], c)
    return out


def apply_response(wl, a_dev, model):
    """A_ref = (g0 + g1*t)*A_dev + h*A_dev**2, clipped at zero.

    Same steps as the analysis: interpolate onto a 1 nm grid, smooth with a
    `smooth_nm`-point Savitzky-Golay window, apply the model, and map back to
    the pixel wavelengths. NaN outside [lambda_min, lambda_max], where the
    model was never fitted. `model` is the dict stored in response.json."""
    wl = np.asarray(wl, float)
    order = np.argsort(wl)
    w, a = wl[order], np.asarray(a_dev, float)[order]
    grid = np.arange(np.ceil(w[0]), np.floor(w[-1]) + 1)
    s = savgol(np.interp(grid, w, a), int(model.get("smooth_nm", 25)))
    lo, hi = float(model["lambda_min"]), float(model["lambda_max"])
    t = 2 * (grid - lo) / (hi - lo) - 1
    corr = np.maximum((model["g0"] + model["g1"] * t) * s + model["h"] * s ** 2, 0)
    out = np.interp(wl, grid, corr)
    out[(wl < lo) | (wl > hi)] = np.nan
    return out


if __name__ == "__main__":
    x = np.linspace(-3, 3, 200)
    assert np.allclose(savgol(1 + 2 * x - x ** 2, 25), 1 + 2 * x - x ** 2), "savgol must keep a parabola"
    assert np.allclose(absorbance([110, 20, 5], [1010, 1010, 1010], [10, 10, 10]), [1.0, 2.0, 3.0])
    assert np.allclose(absorbance([5], [100]), [np.log10(100 / 5)])
    wl = np.linspace(400, 800, 500)
    ident = {"g0": 1, "g1": 0, "h": 0, "lambda_min": 420, "lambda_max": 780, "smooth_nm": 25}
    out = apply_response(wl, 0.3 + 0 * wl, ident)
    inside = (wl >= 420) & (wl <= 780)
    assert np.allclose(out[inside], 0.3) and np.isnan(out[~inside]).all()
    quad = dict(ident, g0=2, h=1)
    assert np.allclose(apply_response(wl, 0.5 + 0 * wl, quad)[inside], 2 * 0.5 + 0.25)
    assert (apply_response(wl, -0.2 + 0 * wl, ident)[inside] == 0).all(), "clip at zero"
    print("spectro_math self-check OK")
