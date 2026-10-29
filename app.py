"""MonoSpectro — Flask server for the camera spectrometer.

A background thread captures frames continuously, so measuring never depends on
a browser showing the video. Frames come from the sensor's RAW stream (linear,
10-bit) when it is available, not from the ISP's processed image, whose tone
curve makes log10(I0/I) non-linear. A measurement averages N frames, subtracts
a dark spectrum and writes every setting it used into the CSV header.
"""

import json
import os
import threading
import time
from datetime import datetime

import cv2
import numpy as np
import pandas as pd
from flask import Flask, Response, jsonify, render_template, request

import spectro_math as sm

try:
    from picamera2 import Picamera2
except ImportError:                                   # dev machine without the Pi stack
    Picamera2 = None

app = Flask(__name__)

ROI_FILE, CAL_FILE, RESPONSE_FILE = "roi.json", "calibration.json", "response.json"
DEFAULT_ROI = {"x1": 100, "y1": 300, "x2": 1100, "y2": 420}
DEFAULT_EXPOSURE_MS, DEFAULT_GAIN = 50, 11.0          # manual from the first frame: no auto-exposure
MAX_FRAMES = 200

# Wavelengths assumed when nothing has been calibrated yet. A placeholder, not a
# measurement — the interface says so.
FALLBACK_MIN_NM, FALLBACK_MAX_NM = 350.0, 750.0

# A fit is rejected if it maps the middle of the sensor outside this band.
SANITY_MIN_NM, SANITY_MAX_NM = 200.0, 1100.0

_state_lock = threading.Lock()
frame, frame_meta, frame_seq = None, {}, 0
frame_w, frame_h = 1280, 800                          # replaced by the real frame at start-up
bits, pixel_format = 8, "none"
calibration_coeffs = None
selection = dict(DEFAULT_ROI)
response_model = None
refs = {}                                             # "dark" / "blank" -> values + the settings they were taken with
camera_error = None
picam2 = None


# --------------------------------------------------------------------- state
def sanitise_roi(raw):
    """Clamp a client-supplied ROI to the sensor, or raise ValueError."""
    try:
        x1, y1, x2, y2 = (int(raw[k]) for k in ("x1", "y1", "x2", "y2"))
    except (KeyError, TypeError, ValueError):
        raise ValueError("ROI needs integer x1, y1, x2 and y2")

    x1, x2 = sorted((x1, x2))
    y1, y2 = sorted((y1, y2))
    x1, x2 = max(0, x1), min(frame_w, x2)
    y1, y2 = max(0, y1), min(frame_h, y2)
    if x2 - x1 < 2 or y2 - y1 < 2:
        raise ValueError("ROI must be at least 2x2 pixels inside the frame")
    return {"x1": x1, "y1": y1, "x2": x2, "y2": y2}


def load_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def load_settings():
    global calibration_coeffs, selection, response_model
    coeffs = (load_json(CAL_FILE) or {}).get("coeffs")
    calibration_coeffs = list(coeffs) if coeffs else None
    try:
        selection = sanitise_roi(load_json(ROI_FILE))
    except (ValueError, TypeError):
        selection = sanitise_roi(DEFAULT_ROI)
    response_model = valid_model(load_json(RESPONSE_FILE))


def valid_model(model):
    """The response model if it has every coefficient as a finite number, else None."""
    needed = ("g0", "g1", "h", "lambda_min", "lambda_max")
    if not isinstance(model, dict) or not all(k in model for k in needed):
        return None
    try:
        vals = [float(model[k]) for k in needed] + [float(model.get("smooth_nm", 25))]
    except (TypeError, ValueError):
        return None
    if not all(np.isfinite(vals)) or vals[3] >= vals[4]:
        return None
    return model


def save_json(path, payload):
    """Write atomically so a power cut cannot leave a truncated settings file."""
    tmp = f"{path}.tmp"
    with open(tmp, "w") as f:
        json.dump(payload, f)
    os.replace(tmp, path)


# -------------------------------------------------------------------- camera
def unpack_raw10(a, w, h, fmt):
    """RAW10 arrives unpacked (2 bytes per pixel) or CSI-2 packed (4 pixels in 5 bytes)."""
    if "CSI2P" in fmt:
        b = a[:h, : w * 5 // 4].astype(np.uint16).reshape(h, w // 4, 5)
        px = (b[..., :4] << 2) | ((b[..., 4:5] >> np.array([0, 2, 4, 6], np.uint16)) & 3)
        return px.reshape(h, w)
    if a.dtype == np.uint8:
        a = a.view(np.uint16)
    return a[:h, :w]


def manual(cam):
    """Controls that switch auto-exposure off. Older libcamera knows AeEnable; 0.5+
    replaced it with ExposureTimeMode / AnalogueGainMode (1 = manual)."""
    known = cam.camera_controls
    if "ExposureTimeMode" in known:
        return {"ExposureTimeMode": 1, "AnalogueGainMode": 1}
    return {"AeEnable": False} if "AeEnable" in known else {}


def start_camera():
    """Prefer the linear RAW stream; fall back to the processed 8-bit image so the
    instrument still works (and says so) if the RAW stream cannot be configured."""
    global picam2, frame_w, frame_h, bits, pixel_format, camera_error
    if Picamera2 is None:
        camera_error = "picamera2 is not installed"
        return None
    try:
        cam = Picamera2()
        controls = {**manual(cam), "ExposureTime": DEFAULT_EXPOSURE_MS * 1000,
                    "AnalogueGain": DEFAULT_GAIN,
                    "FrameDurationLimits": (1000, 200_000)}   # allow exposures up to 200 ms
        try:
            cam.configure(cam.create_video_configuration(
                main={"size": (640, 400)}, raw={"format": "R10", "size": cam.sensor_resolution},
                controls=controls, buffer_count=4))
            raw = cam.camera_configuration()["raw"]
            fmt, (w, h) = str(raw["format"]), raw["size"]
            stream, convert, nbits = "raw", (lambda a: unpack_raw10(a, w, h, fmt)), 10
            label = f"RAW {fmt} (linear, 10-bit)"
        except Exception as exc:                      # noqa: BLE001
            print(f"RAW stream unavailable ({type(exc).__name__}: {exc}); using the processed image")
            cam.configure(cam.create_video_configuration(
                main={"size": (1280, 720), "format": "RGB888"}, controls=controls, buffer_count=4))
            w, h = 1280, 720
            stream, convert, nbits = "main", (lambda a: cv2.cvtColor(a, cv2.COLOR_RGB2GRAY)), 8
            label = "processed ISP image (8-bit, tone-curved)"
        cam.start()
        picam2, frame_w, frame_h, bits, pixel_format = cam, int(w), int(h), nbits, label
        return stream, convert
    except Exception as exc:                          # noqa: BLE001 - reported to the UI
        camera_error = f"{type(exc).__name__}: {exc}"
        print(f"Camera unavailable — {camera_error}")
        return None


def capture_loop(stream, convert):
    global frame, frame_meta, frame_seq
    while True:
        try:
            req = picam2.capture_request()
            try:
                img, md = convert(req.make_array(stream)), req.get_metadata()
            finally:
                req.release()
            with _state_lock:
                frame, frame_meta, frame_seq = img, md, frame_seq + 1
        except Exception as exc:                      # noqa: BLE001
            # Sleep before retrying: without this a persistent failure spins the CPU.
            print(f"Frame error — {type(exc).__name__}: {exc}")
            time.sleep(0.5)


def saturation():
    return (1 << bits) - 1


def wavelength_axis(roi, n, coeffs):
    pixels = np.linspace(roi["x1"], roi["x2"], n)
    if coeffs:
        return pixels, np.polyval(coeffs, pixels)
    return pixels, np.linspace(FALLBACK_MIN_NM, FALLBACK_MAX_NM, n)


def collect(n, roi, timeout_s):
    """Average the ROI over n frames captured after the request arrived."""
    with _state_lock:
        last = frame_seq + 1                          # skip the frame already being exposed
    spectra, peak, md = [], None, {}
    deadline = time.time() + timeout_s
    while len(spectra) < n:
        with _state_lock:
            img, seq, meta = frame, frame_seq, frame_meta
        if img is None or seq <= last:
            if time.time() > deadline:
                return None, None, md
            time.sleep(0.005)
            continue
        last, md = seq, meta
        band = img[roi["y1"]:roi["y2"], roi["x1"]:roi["x2"]].astype(float)
        spectra.append(band.mean(axis=0))
        col_max = band.max(axis=0)
        peak = col_max if peak is None else np.maximum(peak, col_max)
    return np.mean(spectra, axis=0), int((peak >= saturation()).sum()), md


load_settings()
_camera = start_camera()
if _camera:
    load_settings()                                   # re-clamp the ROI to the real frame size
    threading.Thread(target=capture_loop, args=_camera, daemon=True).start()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/video_feed")
def video_feed():
    def gen():
        last = -1
        while True:
            with _state_lock:
                img, seq = frame, frame_seq
            if img is None or seq == last:
                time.sleep(0.05)
                continue
            last = seq
            view = (img >> (bits - 8)).astype(np.uint8) if bits > 8 else img
            ok, buf = cv2.imencode(".jpg", view, [cv2.IMWRITE_JPEG_QUALITY, 50])
            if ok:
                yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + buf.tobytes() + b"\r\n")
            time.sleep(0.1)

    return Response(gen(), mimetype="multipart/x-mixed-replace; boundary=frame")


@app.route("/spectrum", methods=["POST"])
def get_spectrum():
    global selection
    data = request.get_json(silent=True) or {}

    if "selection" in data:
        try:
            new_roi = sanitise_roi(data["selection"])
        except ValueError as exc:
            return jsonify({"status": "error", "message": str(exc)}), 400
        with _state_lock:
            changed = new_roi != selection
            selection = new_roi
            if changed:
                refs.clear()                          # a dark or blank of another ROI is meaningless
        # Only touch the SD card when the value actually changed. The browser
        # posts its ROI five times a second; writing every time wears the card out.
        if changed:
            save_json(ROI_FILE, new_roi)

    with _state_lock:
        img, md = frame, frame_meta
        roi, coeffs = dict(selection), calibration_coeffs
        dark_at = refs.get("dark", {}).get("at")
        blank_at = refs.get("blank", {}).get("at")

    spectrum = (img[roi["y1"]:roi["y2"], roi["x1"]:roi["x2"]].mean(axis=0)
                if img is not None else np.array([]))
    n = len(spectrum)
    pixels, wavelengths = wavelength_axis(roi, n, coeffs) if n else (np.array([]), np.array([]))

    return jsonify({
        "wavelengths": wavelengths.tolist(),
        "intensities": np.round(spectrum, 2).tolist(),
        "pixels": pixels.tolist(),
        "is_calibrated": coeffs is not None,
        "coeffs": coeffs,
        "roi": roi,
        "frame": [frame_w, frame_h],
        "saturation": saturation(),
        "pixel_format": pixel_format,
        "exposure_us": md.get("ExposureTime"),
        "gain": md.get("AnalogueGain"),
        "dark_at": dark_at,
        "blank_at": blank_at,
        "response_model": response_model,
        "camera_error": camera_error,
    })


def same_settings(ref, roi, md):
    def close(a, b):
        return a is not None and b is not None and abs(a - b) <= 0.01 * max(abs(a), abs(b), 1e-9)
    return (ref["roi"] == roi and close(ref["exposure_us"], md.get("ExposureTime"))
            and close(ref["gain"], md.get("AnalogueGain")))


@app.route("/measure", methods=["POST"])
def measure():
    """kind = dark | blank | sample. Dark and blank are stored on the Pi; a sample
    comes back as a CSV with the settings of all three in its header."""
    d = request.get_json(silent=True) or {}
    kind = d.get("kind")
    if kind not in ("dark", "blank", "sample"):
        return jsonify({"status": "error", "message": "kind must be dark, blank or sample"}), 400
    try:
        n = int(d.get("frames", 20))
    except (TypeError, ValueError):
        n = 0
    if not 1 <= n <= MAX_FRAMES:
        return jsonify({"status": "error", "message": f"frames must be 1-{MAX_FRAMES}"}), 400
    if picam2 is None:
        return jsonify({"status": "error", "message": camera_error or "No camera"}), 503

    with _state_lock:
        roi, coeffs, model = dict(selection), calibration_coeffs, response_model
    mean, n_sat, md = collect(n, roi, timeout_s=5 + 0.5 * n)
    if mean is None:
        return jsonify({"status": "error", "message": "the camera produced no frames"}), 503
    info = {"at": datetime.now().isoformat(timespec="seconds"), "frames": n, "roi": roi,
            "exposure_us": md.get("ExposureTime"), "gain": md.get("AnalogueGain"),
            "saturated_columns": n_sat}

    pixels, wavelengths = wavelength_axis(roi, len(mean), coeffs)
    head = [
        f"# MonoSpectro {kind}",
        f"# date: {info['at']}",
        f"# frames_averaged: {n}",
        f"# pixel_format: {pixel_format}",
        f"# saturation_level: {saturation()}",
        f"# exposure_us: {info['exposure_us']}",
        f"# analogue_gain: {info['gain']}",
        f"# roi: {roi['x1']},{roi['y1']},{roi['x2']},{roi['y2']}",
        f"# wavelength_coeffs: {coeffs if coeffs else 'none (placeholder axis)'}",
    ]

    if kind in ("dark", "blank"):
        with _state_lock:
            refs[kind] = dict(info, values=mean)
        head += [f"# saturated_columns: {n_sat}", f"Pixel,Wavelength_nm,I_{kind}"]
        rows = [f"{pixels[k]:.2f},{wavelengths[k]:.2f},{mean[k]:.3f}" for k in range(len(mean))]
        return csv_response(kind, info["at"], head + rows, n_sat, mean.max())

    with _state_lock:
        blank, dark = refs.get("blank"), refs.get("dark")
    if blank is None:
        return jsonify({"status": "error", "message": "Take a blank first"}), 409
    for name, ref in (("blank", blank), ("dark", dark)):
        if ref is not None and not same_settings(ref, roi, md):
            return jsonify({"status": "error", "message":
                            f"The {name} was taken with another ROI, exposure or gain. Take it again."}), 409

    absorb = sm.absorbance(mean, blank["values"], dark["values"] if dark else None)
    corrected = sm.apply_response(wavelengths, absorb, model) if model else None
    zeros = np.zeros_like(mean)

    head[0] = "# MonoSpectro absorbance"
    head += [
        f"# blank: {blank['at']}, {blank['frames']} frames",
        f"# dark: {dark['at'] + ', ' + str(dark['frames']) + ' frames' if dark else 'none (not subtracted)'}",
        f"# response_model: {json.dumps(model) if model else 'none'}",
        f"# saturated_columns: sample {n_sat}, blank {blank['saturated_columns']}",
        "Pixel,Wavelength_nm,I_sample,I_blank,I_dark,abs,T_percent" + (",abs_corrected" if model else ""),
    ]
    dvals = dark["values"] if dark else zeros
    rows = []
    for k in range(len(mean)):
        row = (f"{pixels[k]:.2f},{wavelengths[k]:.2f},{mean[k]:.3f},{blank['values'][k]:.3f},"
               f"{dvals[k]:.3f},{absorb[k]:.4f},{100 * 10 ** -absorb[k]:.3f}")
        if model:
            row += "," + ("" if np.isnan(corrected[k]) else f"{corrected[k]:.4f}")
        rows.append(row)
    return csv_response("abs", info["at"], head + rows, n_sat, mean.max())


def csv_response(prefix, at, lines, n_sat, peak):
    stamp = at.replace(":", "").replace("-", "").replace("T", "_")
    return Response("\n".join(lines) + "\n", mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{prefix}_{stamp}.csv"',
                             "X-Saturated-Columns": str(n_sat), "X-Max": f"{peak:.0f}"})


def store_fit(coeffs):
    """Reject a fit that puts the middle of the sensor somewhere impossible."""
    global calibration_coeffs
    probe = float(np.polyval(coeffs, frame_w / 2))
    if not np.isfinite(probe) or not (SANITY_MIN_NM <= probe <= SANITY_MAX_NM):
        return False, f"unstable fit — pixel {frame_w // 2} maps to {probe:.0f} nm"
    with _state_lock:
        calibration_coeffs = list(coeffs)
    save_json(CAL_FILE, {"coeffs": list(coeffs)})
    return True, None


@app.route("/load_response", methods=["POST"])
def load_response():
    """Upload the response.json made by tools/fit_response.py; it is checked, saved
    on the Pi and used from the next Save Abs on."""
    global response_model
    f = request.files.get("file")
    try:
        model = json.load(f) if f else request.get_json(silent=True)
    except (ValueError, UnicodeDecodeError):
        model = None
    model = valid_model(model)
    if model is None:
        return jsonify({"status": "error", "message":
                        "not a response model: needs numeric g0, g1, h, lambda_min, lambda_max"}), 400
    save_json(RESPONSE_FILE, model)
    with _state_lock:
        response_model = model
    return jsonify({"status": "success", "model": model})


@app.route("/clear_response", methods=["POST"])
def clear_response():
    global response_model
    with _state_lock:
        response_model = None
    if os.path.exists(RESPONSE_FILE):
        os.remove(RESPONSE_FILE)
    return jsonify({"status": "success"})


@app.route("/delete_calibration", methods=["POST"])
def delete_calibration():
    global calibration_coeffs
    if os.path.exists(CAL_FILE):
        os.remove(CAL_FILE)
    with _state_lock:
        calibration_coeffs = None
    return jsonify({"status": "success"})


@app.route("/calibrate_manual", methods=["POST"])
def calibrate_manual():
    data = request.get_json(silent=True) or {}
    points = data.get("points") or []
    try:
        px = [float(p["pixel"]) for p in points]
        wl = [float(p["wavelength"]) for p in points]
    except (KeyError, TypeError, ValueError):
        return jsonify({"status": "error", "message": "Malformed calibration points"}), 400

    if len(px) < 2:
        return jsonify({"status": "error", "message": "At least two points are needed"}), 400
    if len(set(px)) < 2:
        return jsonify({"status": "error",
                        "message": "All the points sit on the same pixel"}), 400

    degree = 2 if len(px) >= 4 else 1
    coeffs = np.polyfit(px, wl, degree).tolist()
    ok, err = store_fit(coeffs)
    if not ok:
        return jsonify({"status": "error", "message": err}), 400
    return jsonify({"status": "success", "coeffs": coeffs, "degree": degree})


@app.route("/calibrate_samples", methods=["POST"])
def calibrate_samples():
    """Pair each of our spectra with the same sample measured on a reference
    instrument, and fit pixel -> nm from where the two peaks land."""
    files = request.files
    raw_points, skipped = {}, []

    for key in [k for k in files if k.startswith("diy_")]:
        idx = key.split("_", 1)[1]
        try:
            df_diy = pd.read_csv(files[key], comment="#")
            smoothed = df_diy["abs"].rolling(window=31, center=True).mean()
            pixel = float(df_diy.loc[smoothed.idxmax(), "Pixel"])

            com = files.get(f"com_{idx}")
            if com is None:
                skipped.append(f"{idx}: no reference file")
                continue
            name = (com.filename or "").lower()
            df_com = (pd.read_excel(com, skiprows=7) if name.endswith((".xls", ".xlsx"))
                      else pd.read_csv(com, skiprows=7))
            com_smoothed = df_com.iloc[:, 2].rolling(window=31, center=True).mean()
            wl = round(float(df_com.iloc[com_smoothed.idxmax(), 0]), 1)
        except Exception as exc:                      # noqa: BLE001
            skipped.append(f"{idx}: {type(exc).__name__}")
            continue
        raw_points.setdefault(wl, []).append(pixel)

    # Two samples peaking at the same wavelength would otherwise pull the fit in
    # two directions at once; average their pixel positions instead.
    pairs = sorted((float(np.mean(v)), wl) for wl, v in raw_points.items())
    if len(pairs) < 2:
        return jsonify({"status": "error",
                        "message": "Fewer than two usable pairs",
                        "skipped": skipped}), 400

    px, wl = zip(*pairs)
    degree = 2 if len(pairs) >= 6 else 1
    coeffs = np.polyfit(px, wl, degree).tolist()
    ok, err = store_fit(coeffs)
    if not ok:
        return jsonify({"status": "error", "message": err, "skipped": skipped}), 400
    return jsonify({"status": "success", "count": len(pairs),
                    "degree": degree, "coeffs": coeffs, "skipped": skipped})


# ---------------------------------------------------------------- auto adjust
AUTO_TARGET = 0.85        # brightest pixel at 85 % of the range above black
AUTO_MAX_EXP_US = 190_000  # just under the 200 ms frame-duration limit
AUTO_MARGIN_ROWS = 60      # how far above/below the ROI to look for the streak


def grab(exp_us, gain, timeout_s=4.0):
    """Apply exposure/gain and return a frame exposed entirely with the settings the
    camera reports. The camera may round or clip what we ask for, so accept either the
    requested values or values that have stopped changing for a few frames."""
    picam2.set_controls({**manual(picam2), "ExposureTime": int(exp_us), "AnalogueGain": float(gain)})
    with _state_lock:
        last = frame_seq
    good = stable = 0
    prev, img, md = None, None, {}
    deadline = time.time() + timeout_s + 15 * exp_us / 1e6
    while time.time() < deadline:
        with _state_lock:
            img, seq, md = frame, frame_seq, frame_meta
        if seq == last:
            time.sleep(0.005)
            continue
        last = seq
        e, g = md.get("ExposureTime"), md.get("AnalogueGain")
        if e and g and abs(e - exp_us) <= 0.03 * exp_us + 50 and abs(g - gain) <= 0.04 * gain:
            good += 1
        stable = stable + 1 if (e, g) == prev else 0
        prev = (e, g)
        if good >= 2 or stable >= 4:
            return img, md
    print(f"auto_adjust: asked {exp_us:.0f} us x{gain:.2f}, camera reports "
          f"{md.get('ExposureTime')} us x{md.get('AnalogueGain')}")
    return img, md


def fit_rows(profile, y0):
    """Rows of the streak: the contiguous block around the brightest row that stays
    above half its height (FWHM)."""
    k = int(np.argmax(profile))
    half = profile[k] / 2
    lo, hi = k, k
    while lo > 0 and profile[lo - 1] >= half:
        lo -= 1
    while hi < len(profile) - 1 and profile[hi + 1] >= half:
        hi += 1
    return y0 + lo, y0 + hi + 1


@app.route("/auto_adjust", methods=["POST"])
def auto_adjust():
    """With the blank in the beam: lowest gain that works, exposure that puts the
    brightest pixel at AUTO_TARGET of full scale, ROI rows fitted to the streak.
    Discards dark and blank, which belong to the old settings."""
    global selection
    if picam2 is None:
        return jsonify({"status": "error", "message": camera_error or "No camera"}), 503
    with _state_lock:
        roi, md = dict(selection), frame_meta
    sat = saturation()
    max_gain = float((picam2.camera_controls.get("AnalogueGain") or (1, 16, 1))[1] or 16)
    exp, gain = float(md.get("ExposureTime") or DEFAULT_EXPOSURE_MS * 1000), 1.0
    y0, y1 = max(0, roi["y1"] - AUTO_MARGIN_ROWS), min(frame_h, roi["y2"] + AUTO_MARGIN_ROWS)

    img, black, peak, converged = None, 0.0, 0.0, False
    for _ in range(12):
        img, md = grab(exp, gain)
        if img is None:
            return jsonify({"status": "error", "message": "the camera produced no frames"}), 503
        exp = float(md.get("ExposureTime") or exp)        # work from what was really applied
        gain = float(md.get("AnalogueGain") or gain)
        black = float(np.percentile(img, 5))          # most of the frame is dark
        win = img[y0:y1, roi["x1"]:roi["x2"]]
        peak = float(np.percentile(win, 99.9))        # ignores a stray hot pixel
        target = black + AUTO_TARGET * (sat - black)
        if peak >= sat - 1:                           # clipped: true level unknown, cut hard
            factor = 0.4
        else:
            if abs(peak - target) <= 0.04 * (sat - black):
                converged = True
                break
            factor = min(4.0, max(0.25, (target - black) / max(peak - black, 1.0)))
        want = exp * gain * factor                    # signal is linear in exposure x gain
        gain = 1.0
        exp = want
        if exp > AUTO_MAX_EXP_US:                     # out of exposure: only then use gain
            gain, exp = min(max_gain, exp / AUTO_MAX_EXP_US), AUTO_MAX_EXP_US
        exp = max(100.0, exp)
        if gain >= max_gain and exp >= AUTO_MAX_EXP_US and factor > 1:
            break                                     # not enough light even at the limit

    if peak - black < 0.1 * (sat - black):            # no streak to fit: keep the ROI as it is
        return jsonify({"status": "error", "message":
                        f"not enough light (peak {peak:.0f} at {exp / 1000:.0f} ms, {gain:.1f}×). "
                        "Is the lamp on and the ROI on the streak?"}), 422
    profile = img[y0:y1, roi["x1"]:roi["x2"]].astype(float).mean(axis=1) - black
    r1, r2 = fit_rows(profile, y0)
    new_roi = sanitise_roi({"x1": roi["x1"], "y1": r1, "x2": roi["x2"], "y2": max(r2, r1 + 2)})
    with _state_lock:
        selection = new_roi
        refs.clear()
    save_json(ROI_FILE, new_roi)
    msg = ("" if converged else "did not fully converge — " ) + (
        f"{md.get('ExposureTime', 0) / 1000:.1f} ms · {md.get('AnalogueGain', 0):.2f}× · "
        f"peak {peak:.0f}/{sat} · rows {r1}-{r2}")
    return jsonify({"status": "success", "converged": converged, "message": msg,
                    "exposure_us": md.get("ExposureTime"), "gain": md.get("AnalogueGain"),
                    "peak": peak, "black": black, "roi": new_roi})


@app.route("/set_control", methods=["POST"])
def set_control():
    if picam2 is None:
        return jsonify({"status": "error", "message": "No camera"}), 503
    d = request.get_json(silent=True) or {}
    control, value = d.get("control"), d.get("value")
    try:
        if control == "exposure":
            picam2.set_controls({**manual(picam2), "ExposureTime": int(float(value) * 1000)})
        elif control == "gain":
            picam2.set_controls({**manual(picam2), "AnalogueGain": float(value)})
        else:
            return jsonify({"status": "error", "message": f"Unknown control {control}"}), 400
    except Exception as exc:                          # noqa: BLE001
        return jsonify({"status": "error", "message": str(exc)}), 400
    with _state_lock:
        refs.clear()                                  # dark and blank belong to the old settings
    return jsonify({"status": "success"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, threaded=True)
