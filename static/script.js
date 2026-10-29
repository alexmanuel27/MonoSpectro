'use strict';

/* MonoSpectro — interface logic.
   The dark, the blank and every measurement live on the Pi (see /measure), so
   they survive a page reload. Only half-marked calibration points live here. */

const POLL_MS = 200;

let frameW = 1280, frameH = 800;   // replaced by the real frame size from /spectrum
let currentW = [], currentI = [], currentP = [];
let haveRefs = false;              // a dark or a blank is stored on the Pi
let camInit = false;               // exposure/gain boxes filled from the camera once
let roi = null;
let pendingRoi = null;             // sent once, not on every poll
let chart = null;
let isCalMode = false;
let manualPoints = [];
let sampleRows = 0;
let lastAxisKey = '';
let smoothWindow = 1;              // odd window size for the display-only moving average

const $ = (id) => document.getElementById(id);
const roiKey = (r) => r ? `${r.x1},${r.y1},${r.x2},${r.y2}` : '';

/* -------------------------------------------------------------- smoothing */
/* Centered moving average, display only. currentI (raw) is left untouched so
   the readout and the Save Abs export always reflect the real measurement. */
function smooth(values, window) {
  if (window <= 1 || values.length < 3) return values;
  const half = Math.floor(window / 2);
  const out = new Array(values.length);
  for (let i = 0; i < values.length; i++) {
    let sum = 0, n = 0;
    for (let k = -half; k <= half; k++) {
      const j = i + k;
      if (j >= 0 && j < values.length) { sum += values[j]; n++; }
    }
    out[i] = sum / n;
  }
  return out;
}

/* ------------------------------------------------------------------ chart */
function initChart() {
  chart = new Chart($('mainChart').getContext('2d'), {
    type: 'line',
    data: {
      labels: [],
      datasets: [
        { label: 'Spectrum', data: [], borderColor: '#1baf7a', borderWidth: 2,
          pointRadius: 0, fill: false, order: 2 },
        { label: 'Marks', data: [], type: 'scatter', backgroundColor: '#e34948',
          pointRadius: 5, order: 1 }
      ]
    },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      interaction: { mode: 'index', intersect: false },
      plugins: { legend: { labels: { color: '#a1a1a8', boxWidth: 12 } } },
      scales: {
        x: { ticks: { color: '#6b6b73', maxTicksLimit: 14, autoSkip: true },
             grid: { color: '#2c2c31' } },
        y: { ticks: { color: '#6b6b73' }, grid: { color: '#2c2c31' },
             title: { display: true, text: 'Intensity', color: '#6b6b73' } }
      },
      onHover: (e, els) => {
        if (!els.length) return;
        const i = els[0].index;
        if (currentW[i] === undefined) return;
        $('readout').textContent =
          `${currentW[i].toFixed(1)} nm   ·   ${currentI[i].toFixed(1)}   ·   px ${currentP[i].toFixed(0)}`;
      },
      onClick: (e) => {
        if (!isCalMode) return;
        const els = chart.getElementsAtEventForMode(e, 'index', { intersect: false }, true);
        if (!els.length) return;
        const i = els[0].index;
        const answer = prompt(`Pixel ${currentP[i].toFixed(1)}\nWhat wavelength is this, in nm?`);
        if (answer === null) return;
        const nm = parseFloat(answer);
        if (!isFinite(nm) || nm <= 0) { alert('Enter a number in nanometers.'); return; }
        manualPoints.push({ pixel: currentP[i], wavelength: nm,
                            chartX: currentW[i].toFixed(1), chartY: currentI[i] });
        updateManualUI();
      }
    }
  });
}

/* -------------------------------------------------------------------- loop */
async function loop() {
  try {
    const body = pendingRoi ? { selection: pendingRoi } : {};
    const res = await fetch('/spectrum', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    });

    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      if (pendingRoi) { alert('ROI rejected: ' + (err.message || res.status)); pendingRoi = null; }
    } else {
      const data = await res.json();
      pendingRoi = null;
      applyData(data);
    }
  } catch (e) { /* the Pi can be slow to respond; retried next cycle */ }
  setTimeout(loop, POLL_MS);
}

function applyData(data) {
  if (!roi || roiKey(data.roi) !== roiKey(roi)) {
    roi = data.roi;
    $('roi1').value = `${roi.x1};${roi.y1}`;
    $('roi2').value = `${roi.x2};${roi.y2}`;
  }

  currentW = data.wavelengths;
  currentI = data.intensities;
  currentP = data.pixels;
  if (data.frame) [frameW, frameH] = data.frame;
  chart.options.scales.y.title.text = `Intensity (0–${data.saturation}, saturates at the top)`;

  // Show what the camera is really using, and start the boxes from it once.
  if (data.exposure_us) {
    const ms = data.exposure_us / 1000, gain = data.gain;
    $('camApplied').textContent = `Camera: ${ms.toFixed(1)} ms · ${gain.toFixed(2)}× · ${data.pixel_format}`;
    if (!camInit) {
      $('expNum').value = $('expRange').value = Math.round(ms);
      $('gainNum').value = $('gainRange').value = (Math.round(gain * 2) / 2).toFixed(1);
      camInit = true;
    }
  }
  const t = (iso) => iso ? iso.slice(11, 19) : '—';
  $('refStatus').textContent = `Dark ${t(data.dark_at)} · Blank ${t(data.blank_at)}`
    + (data.response_model ? ' · corrected abs on' : '');
  haveRefs = Boolean(data.dark_at || data.blank_at);
  $('btnAbs').disabled = !data.blank_at;

  // Rebuilding the labels is expensive with ~1000 points. Only redo it when
  // the axis actually changes, not five times a second.
  const axisKey = `${currentW.length}|${data.is_calibrated}|${(data.coeffs || []).join(',')}|${roiKey(roi)}`;
  if (axisKey !== lastAxisKey) {
    chart.data.labels = currentW.map((w) => w.toFixed(1));
    lastAxisKey = axisKey;
  }
  chart.data.datasets[0].data = smooth(currentI, smoothWindow);
  chart.data.datasets[1].data = manualPoints.map((p) => ({ x: p.chartX, y: p.chartY }));
  chart.update('none');

  const m = data.response_model;
  $('respStatus').textContent = m ? 'ON' : 'OFF';
  $('respStatus').className = 'badge ' + (m ? 'badge-ok' : 'badge-none');
  $('respInfo').textContent = m
    ? `Fitted ${m.fitted || '?'} on ${(m.pairs || []).join(', ') || '?'} · ${m.lambda_min}–${m.lambda_max} nm`
      + (m.rmse_loo != null ? ` · error ${m.rmse_loo} (raw ${m.rmse_uncorrected})` : '')
      + '. Save Abs adds abs_corrected.'
    : 'No correction loaded. Save Abs writes only the raw absorbance.';

  const badge = $('calStatus');
  badge.textContent = data.is_calibrated ? 'CALIBRATED' : 'GENERIC';
  badge.className = 'badge ' + (data.is_calibrated ? 'badge-ok' : 'badge-none');
  $('calEquation').textContent = formatEquation(data.coeffs);

  const banner = $('cameraError');
  banner.hidden = !data.camera_error;
  if (data.camera_error) banner.textContent = 'Camera unavailable — ' + data.camera_error;

  drawROI();
}

function formatEquation(coeffs) {
  if (!coeffs || !coeffs.length) return 'not calibrated · assuming 350–750 nm axis';
  const deg = coeffs.length - 1;
  let out = '';
  coeffs.forEach((c, i) => {
    const power = deg - i;
    const mag = Math.abs(c);
    const num = mag < 1e-4 ? mag.toExponential(2) : mag.toFixed(power === 2 ? 6 : 4);
    const term = num + (power === 2 ? '·x²' : power === 1 ? '·x' : '');
    if (i === 0) out = (c < 0 ? '-' : '') + term;
    else out += (c < 0 ? ' - ' : ' + ') + term;
  });
  return 'λ = ' + out + ' nm';
}

/* ---------------------------------------------------------------------- ROI */
/* The image is drawn with object-fit: contain, so it only fills part of the
   element and is centered. Scaling by clientWidth/1280 alone — like the
   previous version did — puts the rectangle somewhere else: in the lab it
   looked like the measurement was reading the bottom of the frame when it
   was really reading the center. */
function videoGeometry(img) {
  const nw = img.naturalWidth || frameW;
  const nh = img.naturalHeight || frameH;
  const cw = img.clientWidth, ch = img.clientHeight;
  if (!cw || !ch) return null;
  const scale = Math.min(cw / nw, ch / nh);
  return { scale, offX: (cw - nw * scale) / 2, offY: (ch - nh * scale) / 2 };
}

function drawROI() {
  const img = $('videoFeed'), box = $('roiBox');
  if (!img || !roi) return;
  const g = videoGeometry(img);
  if (!g) return;
  box.style.left   = (g.offX + roi.x1 * g.scale) + 'px';
  box.style.top    = (g.offY + roi.y1 * g.scale) + 'px';
  box.style.width  = ((roi.x2 - roi.x1) * g.scale) + 'px';
  box.style.height = ((roi.y2 - roi.y1) * g.scale) + 'px';
}

function parseCorner(el) {
  const parts = el.value.split(';');
  if (parts.length !== 2) return null;
  const x = parseInt(parts[0], 10), y = parseInt(parts[1], 10);
  if (!isFinite(x) || !isFinite(y)) return null;
  return { x, y };
}

function updateROI() {
  const a = $('roi1'), b = $('roi2');
  const p1 = parseCorner(a), p2 = parseCorner(b);
  a.classList.toggle('invalid', !p1);
  b.classList.toggle('invalid', !p2);
  if (!p1 || !p2) { alert('Write each corner as  x;y  — for example 100;300'); return; }

  const next = {
    x1: Math.max(0, Math.min(p1.x, p2.x)), y1: Math.max(0, Math.min(p1.y, p2.y)),
    x2: Math.min(frameW, Math.max(p1.x, p2.x)), y2: Math.min(frameH, Math.max(p1.y, p2.y))
  };
  if (next.x2 - next.x1 < 2 || next.y2 - next.y1 < 2) {
    alert('The rectangle is too small.'); return;
  }

  // The Pi drops the dark and the blank when the ROI changes: they no longer
  // cover the same pixels.
  if (haveRefs && roiKey(next) !== roiKey(roi) &&
      !confirm('Changing the ROI discards the dark and the blank. Continue?')) return;
  pendingRoi = next;
}

/* -------------------------------------------------------------- blank & data */
/* Dark, blank and sample are all averaged over N frames on the Pi. The sample
   comes back as a CSV whose header records every setting it was taken with. */
async function measure(kind) {
  const frames = Math.max(1, Math.min(200, parseInt($('framesNum').value, 10) || 20));
  $('framesNum').value = frames;
  let fileName = '';
  if (kind === 'sample') {
    const answer = prompt('File name for this sample (without .csv):', '');
    if (answer === null) return;                              // cancelled: nothing measured
    fileName = answer.trim().replace(/\.csv$/i, '').replace(/[\\/:*?"<>|]+/g, '_');
  }
  const buttons = document.querySelectorAll('.measure-btn');
  buttons.forEach((b) => (b.disabled = true));
  $('readout').textContent = `Measuring ${kind} · ${frames} frames…`;
  try {
    const res = await fetch('/measure', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind, frames })
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      alert(`Could not take the ${kind}: ` + (err.message || res.status));
      return;
    }
    const name = (res.headers.get('Content-Disposition') || '').match(/filename="(.+)"/);
    const text = await res.text();
    const url = URL.createObjectURL(new Blob([text], { type: 'text/csv' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = fileName ? `${fileName}.csv` : (name ? name[1] : `${kind}.csv`);
    a.click();
    URL.revokeObjectURL(url);
    const sat = Number(res.headers.get('X-Saturated-Columns') || 0);
    $('readout').textContent = `${kind} saved · max ${res.headers.get('X-Max')}`
      + (sat ? ` · ${sat} saturated columns!` : '');
    if (kind === 'sample') showResult(text, a.download);
  } catch (e) {
    alert(`Could not take the ${kind}: the Pi did not answer.`);
  } finally {
    buttons.forEach((b) => (b.disabled = false));   // Save Abs is re-checked on the next poll
  }
}

async function autoAdjust() {
  if (!confirm('Put the blank in the beam, lamp on.\nAuto sets exposure, gain and the ROI rows, '
    + 'and discards the current dark and blank.')) return;
  const buttons = document.querySelectorAll('.measure-btn');
  buttons.forEach((b) => (b.disabled = true));
  $('readout').textContent = 'Auto adjusting…';
  try {
    const res = await fetch('/auto_adjust', { method: 'POST' });
    const d = await res.json();
    if (!res.ok) { alert('Auto adjust failed: ' + (d.message || res.status)); return; }
    camInit = false;                                  // let the boxes pick up the new values
    $('readout').textContent = 'Auto: ' + d.message;
  } catch (e) {
    alert('Auto adjust failed: the Pi did not answer.');
  } finally {
    buttons.forEach((b) => (b.disabled = false));
  }
}

/* ------------------------------------------------- floating result window */
let resultCharts = [];

function showResult(csv, title) {
  const lines = csv.split('\n').filter((l) => l && !l.startsWith('#'));
  const cols = lines[0].split(',');
  const col = (n) => cols.indexOf(n);
  const rows = lines.slice(1).map((l) => l.split(','));
  const pts = (c) => rows.map((r) => ({ x: Number(r[col('Wavelength_nm')]),
                                        y: r[c] === '' ? null : Number(r[c]) }));
  const line = (label, c, color) => ({ label, data: pts(c), borderColor: color,
                                       borderWidth: 1.5, pointRadius: 0, fill: false });
  const absSets = [line('Absorbance', col('abs'), '#1baf7a')];
  if (col('abs_corrected') >= 0) absSets.push(line('Abs corrected', col('abs_corrected'), '#db2777'));
  const xs = rows.map((r) => Number(r[col('Wavelength_nm')]));
  $('resultTitle').textContent = title || 'Result';
  $('resultWin').hidden = false;
  resultCharts.forEach((c) => c.destroy());
  const make = (canvas, sets, ytitle, xtitle) => new Chart($(canvas).getContext('2d'), {
    type: 'line', data: { datasets: sets },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false, parsing: false,
      interaction: { mode: 'index', intersect: false },
      plugins: { legend: { display: sets.length > 1, labels: { color: '#a1a1a8', boxWidth: 12 } } },
      scales: {
        x: { type: 'linear', min: Math.min(...xs), max: Math.max(...xs),
             ticks: { color: '#6b6b73' }, grid: { color: '#2c2c31' },
             title: { display: !!xtitle, text: xtitle, color: '#6b6b73' } },
        y: { ticks: { color: '#6b6b73' }, grid: { color: '#2c2c31' },
             title: { display: true, text: ytitle, color: sets[0].borderColor } }
      }
    }
  });
  resultCharts = [
    make('resultAbs', absSets, 'Absorbance', ''),
    make('resultT', [line('Transmittance', col('T_percent'), '#2a78d6')], 'T (%)', 'Wavelength (nm)')
  ];
}

(function dragResult() {
  const win = $('resultWin'), bar = $('resultBar');
  let dx = 0, dy = 0, drag = false;
  bar.addEventListener('pointerdown', (e) => {
    if (e.target.tagName === 'BUTTON') return;
    drag = true; dx = e.clientX - win.offsetLeft; dy = e.clientY - win.offsetTop;
    bar.setPointerCapture(e.pointerId);
  });
  bar.addEventListener('pointermove', (e) => {
    if (!drag) return;
    win.style.left = Math.max(0, Math.min(innerWidth - 80, e.clientX - dx)) + 'px';
    win.style.top = Math.max(0, Math.min(innerHeight - 40, e.clientY - dy)) + 'px';
  });
  bar.addEventListener('pointerup', () => (drag = false));
})();

/* --------------------------------------------------------------- calibration */
function toggleCalMode() {
  isCalMode = !isCalMode;
  $('chartContainer').classList.toggle('cal-active', isCalMode);
  $('calBtn').textContent = isCalMode ? 'Click on the peaks' : 'Calibrate on chart';
}

function updateManualUI() {
  const list = $('puntosLista');
  list.innerHTML = '';
  manualPoints.forEach((p, i) => {
    const li = document.createElement('li');
    const span = document.createElement('span');
    span.textContent = `px ${p.pixel.toFixed(1)} → ${p.wavelength} nm`;
    const del = document.createElement('button');
    del.textContent = '×';
    del.title = 'Remove this point';
    del.onclick = () => { manualPoints.splice(i, 1); updateManualUI(); };
    li.append(span, del);
    list.appendChild(li);
  });
  $('pointCount').textContent = manualPoints.length;
  $('pointsEmpty').hidden = manualPoints.length > 0;
  $('btnSubmitCal').disabled = manualPoints.length < 2;
}

function clearPoints() { manualPoints = []; updateManualUI(); }

async function submitManualCal() {
  const res = await fetch('/calibrate_manual', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ points: manualPoints })
  });
  const data = await res.json().catch(() => ({}));
  if (data.status === 'success') location.reload();
  else alert('Could not calibrate: ' + (data.message || res.status));
}

function resetCalibration() {
  if (!confirm('Delete the saved calibration?')) return;
  fetch('/delete_calibration', { method: 'POST' }).then(() => location.reload());
}

async function loadResponse(input) {
  const file = input.files[0];
  input.value = '';                                   // the same file can be chosen again
  if (!file) return;
  const form = new FormData();
  form.append('file', file);
  try {
    const res = await fetch('/load_response', { method: 'POST', body: form });
    const d = await res.json();
    if (!res.ok) { alert('Could not load the correction: ' + d.message); return; }
    $('readout').textContent = `Correction loaded: ${file.name}`;
  } catch (e) {
    alert('Could not load the correction: the Pi did not answer.');
  }
}

function clearResponse() {
  if (!confirm('Remove the absorbance correction?')) return;
  fetch('/clear_response', { method: 'POST' });
}

/* ------------------------------------------------------------------- sync */
function openSampleModal() {
  $('sampleModal').style.display = 'flex';
  if (!sampleRows) addSampleRow();
}
function closeModals() {
  document.querySelectorAll('.modal-overlay').forEach((m) => (m.style.display = 'none'));
}
function addSampleRow() {
  const tr = document.createElement('tr');
  tr.innerHTML = `<td>${sampleRows + 1}</td>
    <td><input type="file" accept=".csv" id="sDiy_${sampleRows}"></td>
    <td><input type="file" accept=".csv,.xls,.xlsx" id="sCom_${sampleRows}"></td>`;
  document.querySelector('#sampleTable tbody').appendChild(tr);
  sampleRows++;
}
async function submitSamples() {
  const fd = new FormData();
  let n = 0;
  for (let i = 0; i < sampleRows; i++) {
    const d = $(`sDiy_${i}`).files[0], c = $(`sCom_${i}`).files[0];
    if (d && c) { fd.append(`diy_${n}`, d); fd.append(`com_${n}`, c); n++; }
  }
  if (n < 2) { alert('At least two complete pairs are needed.'); return; }

  const res = await fetch('/calibrate_samples', { method: 'POST', body: fd });
  const data = await res.json().catch(() => ({}));
  if (data.status === 'success') {
    let msg = `Calibrated with ${data.count} points (degree ${data.degree}).`;
    if (data.skipped && data.skipped.length) msg += `\nSkipped: ${data.skipped.join(', ')}`;
    alert(msg);
    location.reload();
  } else {
    let msg = 'Could not sync: ' + (data.message || res.status);
    if (data.skipped && data.skipped.length) msg += `\nSkipped: ${data.skipped.join(', ')}`;
    alert(msg);
  }
}

/* ----------------------------------------------------------------- camera */
function bindControl(rangeId, numId, control) {
  const range = $(rangeId), num = $(numId);
  let timer = null;
  const send = (v) => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      fetch('/set_control', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ control, value: v })
      }).catch(() => {});
    }, 120);
  };
  range.addEventListener('input', () => { num.value = range.value; send(range.value); });
  num.addEventListener('change', () => {
    const v = Math.min(Number(range.max), Math.max(Number(range.min), Number(num.value)));
    num.value = v; range.value = v; send(v);
  });
}

/* Smoothing is purely client-side display state, so it needs no server round
   trip — just keep the slider and number input in sync and force the next
   redraw to use the new window. */
function bindSmoothing(rangeId, numId) {
  const range = $(rangeId), num = $(numId);
  const apply = (v) => {
    let n = Math.round(Number(v));
    if (n % 2 === 0) n += 1; // keep the window odd so it stays centered
    n = Math.min(Number(range.max), Math.max(Number(range.min), n));
    smoothWindow = n;
    range.value = n; num.value = n;
  };
  range.addEventListener('input', () => apply(range.value));
  num.addEventListener('change', () => apply(num.value));
}

/* -------------------------------------------------------------------- init */
window.addEventListener('resize', drawROI);
$('videoFeed').addEventListener('load', drawROI);
$('mainChart').addEventListener('mouseleave', () => { $('readout').textContent = '—'; });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeModals(); });
$('sampleModal').addEventListener('click', (e) => {
  if (e.target.id === 'sampleModal') closeModals();
});

bindControl('expRange', 'expNum', 'exposure');
bindControl('gainRange', 'gainNum', 'gain');
bindSmoothing('smoothRange', 'smoothNum');
initChart();
updateManualUI();
loop();
