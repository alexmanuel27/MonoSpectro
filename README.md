<h1 align="center">MonoSpectro</h1>

<p align="center">
  <b>An open-source visible-light spectrophotometer built around a monochrome Raspberry Pi camera,<br>
  with a calibration validated against a commercial lab instrument on samples it had never seen.</b>
</p>

<p align="center">
  <img alt="license" src="https://img.shields.io/badge/license-MIT-blue.svg">
  <img alt="python" src="https://img.shields.io/badge/python-3.13-3776AB.svg?logo=python&logoColor=white">
  <img alt="platform" src="https://img.shields.io/badge/platform-Raspberry%20Pi%204-C51A4A.svg?logo=raspberrypi&logoColor=white">
  <img alt="status" src="https://img.shields.io/badge/status-working%20prototype-success.svg">
</p>

<!-- TODO: hero photo of the finished instrument -> docs/images/hero.png
<p align="center"><img src="docs/images/hero.png" width="720" alt="MonoSpectro"></p>
-->

---

## What this is

MonoSpectro turns a monochrome Raspberry Pi camera and a 1000 lines/mm transmission
grating into a working **absorbance spectrophotometer** for the visible range. Light
passes through the sample, is dispersed across the camera sensor, and a browser
interface reads out the spectrum live, lets you take a blank reference, and exports
absorbance as CSV.

It exists for a specific job: **measuring chlorophyll in water from a buoy**. That
constraint drives every design decision here — it has to be cheap enough to leave
outdoors, run unattended off a Raspberry Pi, and be serviced by whoever is on the boat
that day. A lab spectrophotometer is none of those things.

The interesting part is therefore not the optics — plenty of DIY spectrometers exist.
It is the **calibration pipeline**: MonoSpectro maps its own pixel/intensity space onto
the wavelength and absorbance scale of a reference instrument, so the numbers it
produces are comparable to a real lab spectrophotometer instead of being arbitrary
units.

### Where this is going

The end goal is a **spectrofluorometer** in a cross-shaped geometry: a cuvette with four
optical faces, the horizontal axis carrying a white LED and this monochrome camera for
absorbance, and the vertical axis carrying excitation LEDs — a 430 nm blue for
chlorophyll — with an 18-channel AS7265x sensor reading the fluorescent emission at
right angles to the excitation beam.

That split is deliberate. Earlier work compared three low-cost platforms (an 18-channel
AS7265x sensor, a Paton Hawksley pocket spectroscope, and a Little Garden
spectrometer) and found the discrete sensor reproducible and robust but coarse, while
imaging systems gave far better spectral fidelity. It also found a strong dependence on
the light source: **imaging systems want a halogen lamp** (continuous spectrum), while
**the AS7265x is more stable under white LEDs**. Each half of the instrument therefore
plays to its own strength — camera for spectral shape, discrete sensor for sensitive
fluorescence quantification.

The camera side is what this repository covers. It is the part that is built.

| | |
| --- | --- |
| **Validated range** | 420–780 nm, held-out validation against a K LAB Optizen Alpha |
| **Sensor** | 1280×720 monochrome, global shutter, 8-bit |
| **Grating** | 1000 lines/mm transmission film, first order |
| **Detector** | Camera-based — no moving parts, whole spectrum captured at once |
| **Readout** | Live web interface on the local network |
| **Calibration** | Three-coefficient response model; pooled R² 0.17 → 0.96 on dyes it never saw |

## Does it actually work?

Yes, on samples it has never seen.

The correction was fitted on **nine food colourings** and then tested once on **three
laboratory dyes** — methylene blue, Congo red and rhodamine B — measured in a later
session. Training and test sets share no chemistry, and nothing from the test set
touched the fit. The reference instrument is a **K LAB Optizen Alpha** (double-beam
UV-Vis); solutions follow the standardised protocol developed by Dr. Dayaris Hernández
and Dr. Aramis Rivera.

<p align="center">
  <img src="docs/images/fig4_test_validation.png" width="760"
       alt="Validation: uncorrected and corrected MonoSpectro spectra against the reference instrument">
</p>

| Validation dye | RMSE uncorrected | RMSE corrected | R² uncorrected | R² corrected |
| --- | --- | --- | --- | --- |
| Methylene blue | 0.116 | 0.046 | 0.39 | 0.90 |
| Congo red | 0.440 | 0.108 | −0.16 | 0.93 |
| Rhodamine B | 0.389 | 0.061 | 0.28 | 0.98 |
| **All three, pooled** (n = 1083) | **0.315** | **0.072** | **0.17** | **0.96** |

RMSE in absorbance units, over 420–780 nm. The pooled row gives the mean RMSE of the
three dyes and the R² of all their points together.

### What the correction is

```
A_ref = (g0 + g1·t)·A_dev + h·A_dev²
```

`A_dev` is MonoSpectro's absorbance, `A_ref` the reference instrument's, and `t` the
wavelength scaled to [−1, 1] over 420–780 nm. Three numbers, fitted by least squares on
the nine calibration pairs: **g0 = 2.320, g1 = −1.364, h = 1.943**. Before the fit,
MonoSpectro's spectrum (never the reference) is smoothed with a 25 nm Savitzky-Golay
window, and the output is clipped at zero, because a real absorbance cannot be negative.

<p align="center">
  <img src="docs/images/fig2_response_function.png" width="520"
       alt="(a) gain against wavelength; (b) reference against device absorbance at four wavelengths">
</p>

The two terms do different jobs:

- **The linear gain `g0 + g1·t`** captures how MonoSpectro's sensitivity falls from blue
  to red. It is a straight line in wavelength (panel a) rather than a free curve fitted
  wavelength by wavelength (the dashed line), which with only nine samples mostly fits
  noise.
- **The quadratic term `h·A_dev²`** is there because the instrument compresses high
  absorbances (panel b). In the calibration set the ratio `A_ref / A_dev` grows from a
  median of 2.1 for `A_ref` between 0.1 and 0.5 to 4.9 for `A_ref` between 2 and 4. A
  constant gain cannot follow that curve.

### Simpler and more flexible models, for comparison

Same smoothing, clipping and validation dyes:

| Model | Coefficients | RMSE | R² |
| --- | --- | --- | --- |
| No correction | 0 | 0.315 | 0.17 |
| Scalar gain | 1 | 0.100 | 0.92 |
| Gain + offset | 2 | 0.100 | 0.93 |
| Linear gain in wavelength | 2 | 0.081 | 0.95 |
| **Linear gain + quadratic term (above)** | **3** | **0.072** | **0.96** |
| Independent fit at every wavelength | 722 | 0.182 | 0.76 |

With nine calibration samples, constraining the model is what makes it generalise:
three shared coefficients beat 722 independent ones.

### Repeatability

Measured with three food colourings (lime, red and grape). The figure is the RSD of the
mean absorbance within ±5 nm of the band maximum:

| | Lime | Red | Grape |
| --- | --- | --- | --- |
| Same solution, cuvette removed and replaced 5 times | 0.57 % | 0.72 % | 0.44 % |
| Three independent preparations | 1.34 % | 2.65 % | 6.59 % |

The instrument repeats itself well; most of the spread comes from preparing the solution.

### Reproducing the numbers

```bash
pip install -r tools/requirements.txt
python3 tools/table_v4.py              # every number above
python3 tools/figs_v4.py docs/images   # both figures
python3 tools/repeatability.py         # repeatability table
```

The scripts read the raw measurements from `DATOS DE ARAMIS 19-5/` and `DATOS_V3/`.
Those files are **not in this repository**, because they include the reference
instrument's exports. They are available from the authors on request.

## How it works

```mermaid
flowchart LR
    A["Halogen lamp<br/>10 W"] --> B[Sample cuvette]
    B --> C["Entrance slit<br/>0.5 mm"]
    C --> D["12 mm lens with<br/>grating bonded to it"]
    D --> E["Mono sensor<br/>OV9281"]
    E --> F["ROI row-average<br/>(intensity vs pixel)"]
    F --> G["Wavelength axis<br/>polynomial px -> nm"]
    G --> H["Absorbance<br/>A = log10((I0-D) / (I-D))"]
    H --> I[Live chart + CSV export]
```

1. **Capture** — `picamera2` reads the sensor's **RAW 10-bit** stream in a background
   thread. No Bayer interpolation and no ISP tone curve stand between the light and the
   numbers: counts are linear in light, 0–1023. (If the RAW stream is unavailable the app
   falls back to the processed 8-bit image and says so in the interface.)
2. **ROI** — you draw a rectangle over the spectral line. Every column inside it is
   averaged vertically, giving one intensity value per pixel column.
3. **Wavelength axis** — a 1st or 2nd degree polynomial maps pixel position to
   nanometres. Coefficients live in `calibration.json`.
4. **Absorbance** — `Dark` (light blocked) and `Blank` (solvent) are each averaged over
   N fresh frames on the Pi and stored there; `Save Abs` averages N frames of the sample
   and computes `A = log10((I₀ − D) / (I − D))`.
5. **Export** — the CSV carries a `#` header with every setting needed to reproduce the
   measurement, plus the raw intensities. If `response.json` exists, a corrected
   absorbance column is added (see *Correcting absorbance live*).

## Hardware

<p align="center">
  <img src="docs/images/cad_assembly.png" width="720"
       alt="CAD render of the assembled instrument">
</p>

| Part | Spec | Notes |
| --- | --- | --- |
| Camera | [Arducam OV9281](https://eu.robotshop.com/products/arducam-ov9281-1mp-mono-global-shutter-noir-mono-mipi-camera-raspberry-pi) — 1 MP mono, global shutter, NoIR, MIPI | True monochrome sensor: every pixel is an unfiltered intensity reading |
| Lens | 12 mm M12 | Chosen over 3 / 3.6 / 6 mm — the narrow field spreads the first order across the full sensor |
| Grating | [Edmund Optics #4621](https://www.edmundoptics.eu/p/25400-linesinch-6quot-x-12quot-sheets-2pack/4621/) — 25,400 lines/inch ≈ **1000 lines/mm** | Transmission film, cut from a 6"×12" sheet and **bonded directly to the lens** |
| Camera tilt | 36° from the slit axis | Places the middle of the visible band on the optical axis |
| Entrance slit | 0.5 mm wide | Sets the spectral resolution together with the dispersion |
| Slit → lens | 60 mm | No collimating optics between them |
| Light source | 10 W halogen lamp | Continuous spectrum across the visible band |
| Cuvette | Standard 10 mm path length | Ordinary lab cuvettes — nothing custom |
| Computer | Raspberry Pi 4 | Runs the Flask app and the camera stack |
| Enclosure | 3D printed, designed in Fusion 360 | Designs in [`hardware/`](hardware/) |

> CAD sources are designed in Fusion 360. Exported STEP/STL files live in
> [`hardware/`](hardware/) so you can print them without a Fusion licence.
> <!-- TODO: export STEP + STL into hardware/ and list them here -->

### Optical layout

<p align="center">
  <img src="docs/images/cad_internal_layout.png" width="420"
       alt="Internal layout: the camera and grating tilted 36 degrees inside the light-tight body">
</p>

There is no collimator. The grating sits directly on the lens, and the 0.5 mm slit at
60 mm does the work of defining the beam — a deliberately simple geometry that trades
some throughput for a build anyone can reproduce without an optical bench.

For a 1000 lines/mm grating at normal incidence, the first order lands at:

| λ | 400 nm | 500 nm | 600 nm | 700 nm | 800 nm |
| --- | --- | --- | --- | --- | --- |
| diffraction angle | 23.6° | 30.0° | 36.9° | 44.4° | 53.1° |

which is why tilting the camera 36° puts the middle of the visible band on its axis, and a 12 mm
lens — rather than a wider one — keeps the whole first order on the sensor.

Two things matter more than optical precision here:

- **Light-tightness.** Any stray light reaching the sensor raises the floor of *I* and
  flattens your absorbance peaks. Print the body in opaque filament.
- **The sensor is 10-bit.** Read RAW, intensity saturates at 1023, so set exposure and
  gain to put the brightest part of the blank near — but not at — that ceiling.

> **Known limitation:** the NoIR camera carries no IR-cut filter and the sensor responds
> out to roughly 1000 nm, so near-infrared leaks into the measurement. A BG38 or UG11
> filter would fix it. This build does not have one.

## Known deviations, and why they happen

The wavelength axis is systematically wrong at the blue end and close to right
everywhere else. Against the reference instrument the error runs to tens of nanometres
below 500 nm and settles to roughly 5 nm across green and red. That pattern is not
random noise, and three coupled causes account for it.

**1. The grating is not linear, and the first calibration assumed it was.**
For a transmission grating the first-order maxima follow

```
m·lambda = d·(sin(theta_i) + sin(theta_m))
```

Because the diffraction angle enters through a sine, projecting the spectrum onto a
*flat* sensor makes wavelength a non-linear function of pixel position — and the higher
the line density, the worse it gets. At 1000 lines/mm the non-linearity is most severe
in the blue. The original calibration fitted a straight line, which cannot describe
that. A second-order fit from at least three known lines — the mercury peaks of a
compact fluorescent lamp — is the minimum honest model.

**2. The lens distorts the image.**
The grating is bonded to a commercial M12 lens that was never designed for
spectroscopy, so it carries barrel or pincushion distortion. Real pixel position
deviates radially from the ideal:

```
x' = x·(1 + k1·r^2 + k2·r^4)
```

The effect is worst at the sensor edges — exactly where the blue end of the spectrum
lands. Two ways out: characterise the distortion with a grid target and undo it in
OpenCV before extracting the spectrum, or drop the lens entirely and mount the bare
CMOS sensor against the body with the grating as the only optical element.

**3. The tilted sensor changes magnification across the spectrum.**
With the camera tilted 36°, different wavelengths travel slightly different optical
path lengths to reach the sensor, so the system's effective magnification is not
constant across the spectrum width. A rational function

```
lambda = (A + B·x) / (1 + C·x)
```

fitted by least squares approximates that trigonometry better than a quadratic, because
it can bend asymptotically the way the geometry actually does.

None of these is fixed yet. They are written down because anyone reproducing this build
will meet the same three problems, and knowing which one you are looking at is most of
the work.

## Install

On the Raspberry Pi (tested on Raspberry Pi OS *trixie*, Python 3.13):

```bash
# picamera2 comes from the OS, not from pip
sudo apt update && sudo apt install -y python3-picamera2

git clone <repository-url> MonoSpectro
cd MonoSpectro

python3 -m venv venv --system-site-packages   # so the venv can see picamera2
source venv/bin/activate
pip install -r requirements.txt

cp calibration.example.json calibration.json  # placeholder until you calibrate
python app.py
```

`--system-site-packages` is not optional: `picamera2` is not installable from PyPI, so
an isolated virtualenv cannot see the camera at all.

Then open `http://<your-pi-address>:5000` from any machine on the same network. The Pi
can also serve as its own access point, so the instrument needs no infrastructure in the
field — see *Running it as a field instrument* below for that and for the systemd unit
that starts it on boot. Chart.js is vendored in `static/`, so the interface works with no
route to the internet.

For the desktop-side analysis tools:

```bash
pip install -r tools/requirements.txt
```

## Using it

MonoSpectro runs as a small Flask server on the Raspberry Pi and is driven entirely from
a browser on the same network. Nothing is installed on the client — you point a laptop,
tablet or phone at the Pi and you are looking at the instrument.

<p align="center">
  <img src="docs/images/ui_main.png" width="820" alt="MonoSpectro web interface">
</p>

```mermaid
flowchart TB
    subgraph pi["Raspberry Pi — app.py"]
        CAM[picamera2] --> GRAY[grayscale frame]
        GRAY --> MJPEG["/video_feed<br/>MJPEG stream"]
        GRAY --> ROI["ROI row-average<br/>one value per pixel column"]
        ROI --> SPEC["/spectrum<br/>JSON, 5x per second"]
        CAL["calibration.json<br/>pixel to nm polynomial"] --> SPEC
    end
    subgraph browser["Browser — script.js"]
        MJPEG --> VIDEO[live image + ROI box]
        SPEC --> CHART[Chart.js line chart]
        CHART --> CSV[CSV download]
    end
```

The Pi keeps two pieces of state across restarts: `calibration.json`, the
pixel-to-nanometre polynomial, and `roi.json`, the selected region. Both are written
atomically, and `roi.json` is only rewritten when the value actually changes — the
browser posts its ROI five times a second, and writing that to an SD card every time
wears the card out for nothing.

The dark and the blank live in the app's memory on the Pi, together with the exposure,
gain and ROI they were taken at; changing any of those discards them, and so does
restarting the app. Calibration points you are part-way through marking live in the
browser tab and are gone when you reload.

The browser polls `/spectrum` every 200 ms and redraws. The camera image arrives
separately as an MJPEG stream, so the video and the chart are independent: if the chart
freezes, the stream will usually keep running, and vice versa.

### The screen, region by region

<p align="center">
  <img src="docs/images/ui_roi.png" width="620" alt="Camera view with the ROI box over the spectral line">
</p>

**The camera view.** The live grayscale image from the OV9281. The dispersed spectrum
appears as a bright horizontal streak. The green rectangle is the **ROI** — the only
part of the sensor that becomes data. Every column of pixels inside it is averaged
vertically, producing one intensity value per column; a 120-pixel-tall ROI averages 120
samples per wavelength, which is what buys the signal-to-noise.

Set it with the two text boxes, as `x;y` for the top-left corner and `x;y` for the
bottom-right, then press **Apply ROI**:

| Box | Meaning | Default |
| --- | --- | --- |
| Corner 1 | `x;y` — one corner | `100;300` |
| Corner 2 | `x;y` — the opposite corner | `1100;420` |

Corners are sorted and clamped to the sensor, so you cannot invert or overflow the
rectangle by typing it backwards. Make the box hug the streak: too tall and you average
in dark rows, which drags the whole spectrum down and flattens your peaks; too short and
you throw away signal.

> **Changing the ROI invalidates your blank.** The pixel axis is built with
> `linspace(x1, x2, n)`, so moving the rectangle changes both how many points the
> spectrum has and which wavelength each one is assigned. The interface discards the
> stored blank and disables *Save Abs* when you apply a new ROI — set the rectangle
> first, take the blank second.

**The chart.** The green trace is the live spectrum: wavelength on X, raw intensity
0–1023 on Y (RAW). Red dots are calibration points you have picked. **Y saturates at
1023** — a peak sitting flat at the top is clipped and its true height is unknown, and
any absorbance computed from it is wrong; *Save Abs* warns how many columns saturated. Use exposure and gain to put the
brightest part of your *blank* just below the ceiling.

**The sidebar.** **Exposure** and **Gain** are sent straight to the camera via
`picamera2`, each with a slider and a number box wired together — drag for a sweep, type
for a value you want to reproduce later. Writes are debounced, so dragging does not
flood the Pi.

| Control | What it does | Cost of turning it up |
| --- | --- | --- |
| Exposure | exposure time, in milliseconds | Slower refresh; motion blur is irrelevant here, so this is the one to raise first |
| Gain | analogue gain | Amplifies signal *and* noise — raise only after exposure is exhausted |

**Curve smoothing**, in the **Display** card, runs a centred moving average over the
chart trace only — a window of 1 shows the raw signal, larger odd windows (up to 25)
flatten pixel-to-pixel noise for a cleaner picture. It is purely cosmetic and entirely
client-side: the readout and the *Save Abs* CSV export always use the raw, unsmoothed
values, so smoothing the display can never quietly change your data.

**Calibration** shows whether a fit is loaded and prints the polynomial actually in
use — `λ = 1.1319·x - 40.8819 nm` — so you can see at a glance what the axis is doing.
**Clear calibration** deletes `calibration.json` and falls back to the generic axis.

**Marked points** lists the calibration points you have picked, each removable
individually, with **Calculate** to fit them and **Clear** to start over.

If the camera fails to start, a red banner appears above the video with the actual
exception instead of leaving you looking at a black rectangle.

### Taking a measurement

The order matters. Dark and blank have to be taken under exactly the conditions the
sample will be measured in — same exposure, same gain, same ROI. The app enforces it:
changing any of them discards both, and *Save Abs* refuses (409) if they no longer match.

1. **Warm up the lamp** for 10–15 minutes; a halogen drifts while it heats.
2. **Frame it.** Put the blank in the beam, set the ROI roughly over the streak and press
   **Auto**. It sets the gain as low as the light allows (1× if it can), finds the exposure
   that puts the brightest *pixel* at 85 % of full scale — the chart shows the ROI mean,
   which hides a clipped core — and fits the ROI rows to the streak (half-maximum width).
   It discards dark and blank. Or set exposure and gain by hand.
3. **Calibrate the wavelength axis**, if you have not already (both methods are below).
4. **Frames.** Choose how many frames each measurement averages (default 20). Noise
   falls roughly as 1/√N.
5. **Dark.** Block the light (lamp off or a cap over the slit) and press it.
   Optional but recommended — it removes the sensor's offset and stray light.
6. **Blank.** With the solvent-only cuvette in place, press it. *Save Abs* unlocks.
7. **Save Abs.** Swap in the sample and press it. It asks for a file name (leave it
   empty for `abs_<date>_<time>.csv`; cancel measures nothing), downloads the CSV and
   opens a floating window with absorbance and transmittance in two stacked plots
   (drag it by its title bar, resize it from the corner).

Dark and Blank also download their own CSV (`dark_<date>_<time>.csv`,
`blank_<date>_<time>.csv`) with the same `#` header, so every spectrum behind an
absorbance is on your computer.

Absorbance is computed on the Pi, per point (`spectro_math.absorbance`):

```python
A = log10( max(I0 - D, 1) / max(I - D, 1) )
```

The `max(…, 1)` guards against a division by zero. It also means a truly black column
reports a ceiling rather than infinity — not an error, but not a number to trust.

The file lands in your browser's download folder, **not on the Pi**. Give it a
meaningful name when asked; a folder of timestamps is unusable a month later.

### Correcting absorbance live

The model in *What the correction is* can run on the instrument. Load a `response.json`
from the **Abs correction** card (*Load .json*); it is checked, saved on the Pi and kept
across restarts. Every *Save Abs* then adds an `abs_corrected` column,
computed exactly as in the analysis (`spectro_math.apply_response`: 1 nm grid, 25 nm
Savitzky-Golay, the model, clip at zero; empty outside the fitted range).

```json
{"g0": 2.320, "g1": -1.364, "h": 1.943, "lambda_min": 420, "lambda_max": 780, "smooth_nm": 25}
```

**The paper's coefficients are not valid for RAW data.** They were fitted on the old
tone-curved 8-bit image, whose compression is part of what the `h·A²` term corrects.
Refit with spectra measured through the RAW stream:

```bash
python3 tools/fit_response.py my_monospectro_csvs/ my_reference_exports/ -o response.json
```

It pairs files by name (dark_/blank_ files are skipped), recomputes absorbance from the
raw intensities (subtracting the sensor black level, 64, if a file was saved without a
dark), fits only where the reference absorbance is at most 1.2 (`--max-ref`) because above
that MonoSpectro's absorbance flattens from stray light, prints leave-one-out RMSE next to
the uncorrected error, and writes `response.json`. Only use it if the leave-one-out number
is clearly better. On RAW data the quadratic term is not needed (`--quadratic` adds it).

### Calibrating the wavelength axis

Out of the box the X axis is a guess: a straight line from 350 to 750 nm across the ROI.
It is a placeholder, not a measurement. Both methods below replace it with a polynomial
fitted from real reference points, saved to `calibration.json` and reloaded on every
start.

<p align="center">
  <img src="docs/images/ui_calibration.png" width="620" alt="Calibration mode with points picked on the chart">
</p>

**Method 1 — known emission lines**

1. Shine a source with known lines through the instrument. A compact fluorescent lamp is
   ideal — its mercury lines at **436, 546 and 611 nm** are sharp and unmistakable.
2. Press **Calibrate on chart**. The chart border turns pink and the button reads
   `Click on the peaks`.
3. Click a peak. A prompt shows the pixel position and asks for the wavelength in nm.
4. Repeat for every line you can identify. They appear in the sidebar as `pixel -> nm`.
5. Press **Calculate**.

The fit degree adapts to how much you gave it:

| Points | Fit |
| --- | --- |
| 2–3 | 1st degree — a straight line |
| 4 or more | 2nd degree — a parabola |

Two points is the minimum and it is not enough: a straight line cannot describe a
grating (see *Known deviations* above). Three mercury lines and a laser pointer is a
much better afternoon's work. A fit that maps the middle of the sensor outside
200–1100 nm is rejected with a message rather than saved — that catches the degenerate
fits that would otherwise leave you with a silently nonsensical axis. The page reloads
when a fit is accepted.

**Method 2 — sync against a reference instrument**

Press **Sync** to open the pairing dialog. Each row takes two files for the same
sample: your own exported CSV, and that sample measured on a reference
spectrophotometer.

For each pair the server:

1. Smooths both curves with a 25-point centred rolling mean — raw peaks are too noisy to
   trust a single maximum.
2. Takes the position of the maximum in each: a **pixel** from yours, a **nanometre**
   from theirs.
3. Averages the pixel values of any samples that report the same reference wavelength,
   so two dyes peaking at the same place cannot pull the fit in two directions at once.
4. Fits the collected `(pixel, nm)` pairs.

| Pairs | Fit |
| --- | --- |
| fewer than 6 | 1st degree — forced, to stop the axis exploding |
| 6 or more | 2nd degree |

The same sanity check applies. Pairs that fail to parse are skipped and reported back by
name instead of vanishing silently, so you can see which file was the problem. The
commercial file is read with `skiprows=7`, wavelength from column 0 and absorbance from
column 2, and both `.csv` and `.xls`/`.xlsx` are accepted. If your instrument exports a
different shape, that is the line to change.

> **Pick samples whose peaks are spread out.** Eleven dyes that all absorb between 490
> and 500 nm give you one calibration point, not eleven. Aim to cover 420–700 nm.

### Running it as a field instrument

The Pi can be its own access point, so the instrument needs no infrastructure — power it
up on a boat or a bench and connect to it directly.

```bash
sudo nmcli con add type wifi ifname wlan0 con-name MonoSpectro autoconnect yes \
  ssid MonoSpectro
sudo nmcli con modify MonoSpectro 802-11-wireless.mode ap \
  802-11-wireless.band bg ipv4.method shared
sudo nmcli con modify MonoSpectro wifi-sec.key-mgmt wpa-psk
sudo nmcli con modify MonoSpectro wifi-sec.psk "12345678"
sudo nmcli con up MonoSpectro
```

Join the `MonoSpectro` network and the interface is at **http://10.42.0.1:5000**.
Chart.js is vendored at `static/chart.min.js` rather than pulled from a CDN, precisely so
the chart still renders when the Pi is its own access point with no route to the
internet.

To start on boot, `/etc/systemd/system/monospectro.service`:

```ini
[Unit]
Description=MonoSpectro web server
After=network.target

[Service]
User=alex
WorkingDirectory=/home/alex/spectro_web
ExecStart=/home/alex/spectro_web/venv/bin/python app.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now monospectro.service
journalctl -u monospectro.service -f     # logs
```

### HTTP endpoints

Useful if you want to script the instrument instead of clicking it.

| Method | Route | Body | Returns |
| --- | --- | --- | --- |
| GET | `/` | — | the interface |
| GET | `/video_feed` | — | MJPEG stream, grayscale, JPEG quality 70 |
| POST | `/spectrum` | `{"selection": {x1,y1,x2,y2}}`, optional | `{wavelengths, intensities, pixels, is_calibrated, coeffs, roi, camera_error, saturation, pixel_format, exposure_us, gain, dark_at, blank_at, response_model}` |
| POST | `/auto_adjust` | — | `{converged, message, exposure_us, gain, peak, black, roi}`; 422 if there is not enough light |
| POST | `/load_response` | multipart `file` (the JSON) | `{status, model}`; 400 if it is not a valid model |
| POST | `/clear_response` | — | `{status}` |
| POST | `/measure` | `{"kind": "dark"\|"blank"\|"sample", "frames": n}` | dark/blank: JSON status; sample: the CSV (409 without a blank or if settings changed) |
| POST | `/calibrate_manual` | `{"points": [{pixel, wavelength}, …]}` | `{"status", "coeffs", "degree"}` |
| POST | `/calibrate_samples` | multipart: `diy_0`, `com_0`, `diy_1`, … | `{"status", "count", "degree", "coeffs", "skipped"}` |
| POST | `/delete_calibration` | — | `{"status": "success"}` |
| POST | `/set_control` | `{"control": "exposure"\|"gain", "value": n}` | `{"status": "success"}` |

`/spectrum` doubles as the ROI setter — posting a `selection` validates it, clamps it to
the sensor and updates the video thread too; an invalid rectangle comes back as a 400
with the reason. There is no authentication of any kind; this is a local-network
instrument, not a service to put on the internet.

### When something looks wrong

| Symptom | Likely cause |
| --- | --- |
| Red banner above the video | The camera failed to start; the banner carries the exception |
| Video black, no banner | Camera streaming but nothing reaching it. Check the lamp and the light path |
| Green box not on the spectral line | Adjust the ROI. The box is drawn from the real rendered geometry, so where you see it is where it reads |
| Flat trace pinned at the top | Saturated. Drop exposure, then gain |
| Peaks in the right place, absorbance too low | ROI includes dark rows above or below the streak |
| Absorbance negative | Blank was dimmer than the sample — usually the blank was taken at a different exposure |
| *Save Abs* greyed out | No blank yet, or ROI / exposure / gain changed since you took one |
| Wavelengths wildly wrong after Sync | Too few pairs, or several samples peaking at the same wavelength |

## Data format

Exported spectra start with `#` metadata lines, then the data:

```csv
# MonoSpectro absorbance
# date: 2026-10-21T10:42:12
# frames_averaged: 20
# pixel_format: R10
# saturation_level: 1023
# exposure_us: 50000
# analogue_gain: 11.0
# roi: 0,380,1279,420
# wavelength_coeffs: [0.000559, 0.9113, -20.13]
# blank: 2026-10-21T10:41:50, 20 frames
# dark: 2026-10-21T10:41:31, 20 frames
# response_model: none
# saturated_columns: sample 0, blank 0
Pixel,Wavelength_nm,I_sample,I_blank,I_dark,abs,T_percent
100.00,401.23,812.4,845.1,31.2,0.0177,96.006
```

An `abs_corrected` column is added when `response.json` is loaded. Read it with
`pandas.read_csv(path, comment="#")`. Files exported before this format (no header,
`Pixel,Wavelength_nm,abs`) read the same way.

`calibration.json` holds the pixel→nm polynomial, highest degree first:

```json
{"coeffs": [0.000378, 1.0814, 41.377]}
```

This file is **device-specific** and gitignored — yours will differ from the example.

## Repository layout

```
├── app.py                     # Flask server: RAW capture, measurements, calibration
├── spectro_math.py            # Absorbance, smoothing and response model (Pi and desktop)
├── templates/index.html       # Web interface
├── static/
│   ├── script.js              # Front-end logic
│   ├── style.css              # Interface styling
│   └── chart.min.js           # Chart.js, vendored so it works with no internet
├── tools/                     # Desktop-side analysis (not needed on the Pi)
│   ├── table_v4.py            # Every validation number in this README
│   ├── figs_v4.py             # The response-function and validation figures
│   ├── repeatability.py       # Repeatability table
│   ├── reanalysis_clean.py    # Data loading, smoothing and model fitting used by the above
│   ├── calibration_transfer.py  # Shared helpers (file readers, Savitzky-Golay, plots)
│   ├── fit_response.py        # Fit response.json from paired measurements
│   ├── log_spectrum.py        # Log raw intensity spectra from a running instrument
│   ├── plot_training_set.py   # The nine calibration pairs
│   ├── plot_system_diagram.py # Optical path and signal-chain drawing
│   └── requirements.txt
├── hardware/                  # 3D-printable enclosure (STEP / STL)
├── docs/
│   └── images/                # Figures, renders and screenshots
├── requirements.txt           # For the Pi (web app)
└── calibration.example.json   # Starting point for your own calibration
```

Raw measurement data is deliberately **not** tracked in this repository — only the
processed figures are.

## Roadmap

- [ ] More calibration pairs — nine samples is thin for a response model
- [ ] Publish the enclosure CAD (STEP + STL) and a full bill of materials
- [ ] Fluorescence mode — 430 nm blue LED excitation for chlorophyll, emission read
      near 685 nm by the AS7265x. This is what the instrument was built for
- [ ] IR-cut filter (BG38 / UG11) to stop NIR leakage through the NoIR sensor
- [x] Dark-frame subtraction, frame averaging and RAW 10-bit capture
- [ ] Refit the response model on RAW data (re-measure the training set)
- [ ] Save/load named calibration profiles instead of a single global file
- [ ] Dark and blank that survive a restart
- [ ] Store measurement sessions server-side instead of one-shot CSV downloads
- [ ] Transmittance and concentration (Beer–Lambert) readouts

## Contributing

Issues and pull requests are welcome — especially calibration data from other builds,
alternative gratings, and enclosure remixes. If you build one, open an issue with
photos and your calibration coefficients; a comparison across builds would be far more
useful than a single unit's numbers.

## License

[MIT](LICENSE) © Alex Manuel Rivera

## Disclaimer

MonoSpectro is a hobbyist and educational instrument. It is not certified for
clinical, diagnostic, food-safety, environmental-compliance or any other regulated
analytical use.
