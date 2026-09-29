#!/usr/bin/env python3
"""Log raw intensity spectra from a running MonoSpectro (app.py) to CSV.

The web interface only exports absorbance; the lamp-drift test and the
emission-line (Hg / Na) check need raw intensities per pixel. This polls the
same /spectrum endpoint the interface uses, without touching the ROI.

  # emission lines or a dark frame: 20 frames averaged, one row
  python3 tools/log_spectrum.py --out hg.csv --frames 20
  # lamp drift: one averaged row every 10 s for 30 min
  python3 tools/log_spectrum.py --out drift.csv --frames 10 --every 10 --minutes 30

Row 1: pixel index; row 2: wavelength (current calibration); then one row per
sample: elapsed seconds, then the mean intensity (0-255) of each pixel column.
Standard library only.
"""
import argparse, json, time, urllib.request

def grab(url):
    req = urllib.request.Request(url, data=b"{}", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://localhost:5000/spectrum")
    p.add_argument("--out", required=True)
    p.add_argument("--frames", type=int, default=10, help="frames averaged per row")
    p.add_argument("--every", type=float, default=0, help="seconds between rows (0 = one row)")
    p.add_argument("--minutes", type=float, default=0)
    a = p.parse_args()

    first = grab(a.url)
    if first.get("camera_error"):
        raise SystemExit(f"camera error: {first['camera_error']}")
    with open(a.out, "w") as f:
        f.write("t_s," + ",".join(f"{x:.0f}" for x in first["pixels"]) + "\n")
        f.write("nm," + ",".join(f"{x:.2f}" for x in first["wavelengths"]) + "\n")
        t0, n = time.time(), 0
        while True:
            rows = []
            for _ in range(a.frames):
                rows.append(grab(a.url)["intensities"])
                time.sleep(0.1)                     # the camera loop refreshes every ~40 ms
            m = min(map(len, rows))
            mean = [sum(r[i] for r in rows) / len(rows) for i in range(m)]
            f.write(f"{time.time()-t0:.1f}," + ",".join(f"{v:.2f}" for v in mean) + "\n"); f.flush()
            n += 1
            print(f"row {n}: t={time.time()-t0:.0f} s  max={max(mean):.0f}")
            if not a.every or time.time() - t0 > a.minutes * 60:
                break
            time.sleep(max(0, a.every - a.frames * 0.1))

if __name__ == "__main__":
    main()
