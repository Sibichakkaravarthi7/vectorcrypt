/**
 * app.js — CryptoPredictor frontend
 * Handles: ticker loading, form interaction, API calls, chart rendering, CSV export
 */

"use strict";

// ── Element refs ─────────────────────────────────────────
const sel         = document.getElementById("crypto-select");
const epochSlider = document.getElementById("epoch-slider");
const daysSlider  = document.getElementById("days-slider");
const epochVal    = document.getElementById("epoch-val");
const daysVal     = document.getElementById("days-val");
const runBtn      = document.getElementById("run-btn");
const liveClock   = document.getElementById("live-clock");

const welcomeState  = document.getElementById("welcome-state");
const loadingState  = document.getElementById("loading-state");
const loadingStep   = document.getElementById("loading-step");
const errorState    = document.getElementById("error-state");
const errorMsg      = document.getElementById("error-msg");
const resultsState  = document.getElementById("results-state");

const topTicker    = document.getElementById("top-ticker");
const topName      = document.getElementById("top-name");
const kpiLast      = document.getElementById("kpi-last");
const kpiHigh      = document.getElementById("kpi-high");
const kpiLow       = document.getElementById("kpi-low");

const ctxHist      = document.getElementById("chart-hist").getContext("2d");
const ctxForecast  = document.getElementById("chart-forecast").getContext("2d");
const forecastBody = document.getElementById("forecast-tbody");
const downloadBtn  = document.getElementById("download-btn");

// ── State ─────────────────────────────────────────────────
let histChart     = null;
let forecastChart = null;
let lastForecast  = null;   // cached for CSV export

// ── Clock ─────────────────────────────────────────────────
function updateClock() {
  const now = new Date();
  liveClock.textContent = now.toISOString().replace("T", " ").slice(0, 19) + " UTC";
}
updateClock();
setInterval(updateClock, 1000);

// ── Slider track fill ─────────────────────────────────────
function updateSliderFill(input) {
  const min = +input.min, max = +input.max, val = +input.value;
  const pct = ((val - min) / (max - min)) * 100;
  input.style.setProperty("--pct", pct + "%");
}

epochSlider.addEventListener("input", () => {
  epochVal.textContent = epochSlider.value;
  updateSliderFill(epochSlider);
});
daysSlider.addEventListener("input", () => {
  daysVal.textContent = daysSlider.value;
  updateSliderFill(daysSlider);
});
updateSliderFill(epochSlider);
updateSliderFill(daysSlider);

// ── Load tickers ──────────────────────────────────────────
async function loadTickers() {
  try {
    const res  = await fetch("/api/tickers");
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "Failed to load tickers");

    sel.innerHTML = "";
    data.forEach(({ ticker, name }) => {
      const opt  = document.createElement("option");
      opt.value  = ticker;
      opt.text   = `${ticker}  (${name})`;
      opt.dataset.name = name;
      sel.appendChild(opt);
    });
  } catch (e) {
    sel.innerHTML = `<option disabled>⚠ ${e.message}</option>`;
    console.error("Ticker load error:", e);
  }
}
loadTickers();

// ── State switching ───────────────────────────────────────
function showState(id) {
  [welcomeState, loadingState, errorState, resultsState].forEach(el => {
    if (el) el.style.display = "none";
  });
  const target = document.getElementById(id);
  if (target) target.style.display = "flex";
}

// ── Number formatter ──────────────────────────────────────
function fmt(val) {
  if (val === null || val === undefined) return "—";
  const n = +val;
  if (n >= 1000)   return "$" + n.toLocaleString("en-US", { maximumFractionDigits: 2 });
  if (n >= 1)      return "$" + n.toFixed(4);
  if (n >= 0.01)   return "$" + n.toFixed(6);
  return "$" + n.toExponential(4);
}

// ── Chart.js shared config ────────────────────────────────
const CYAN  = "#00e5ff";
const GOLD  = "#ffc107";
const GREEN = "#00e676";
const RED   = "#ff1744";

function baseChartOptions(yLabel = "Price (USD)") {
  return {
    responsive: true,
    maintainAspectRatio: false,
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: {
        labels: { color: "#6a7fa8", font: { family: "IBM Plex Mono", size: 11 } }
      },
      tooltip: {
        backgroundColor: "#0d1226",
        borderColor: "#1a2545",
        borderWidth: 1,
        titleColor: "#e8edf8",
        bodyColor: "#6a7fa8",
        padding: 10,
        callbacks: {
          label: ctx => ` ${ctx.dataset.label}: ${fmt(ctx.parsed.y)}`
        }
      }
    },
    scales: {
      x: {
        ticks: {
          color: "#3a4d6a",
          font: { family: "IBM Plex Mono", size: 10 },
          maxTicksLimit: 10,
          maxRotation: 0,
        },
        grid: { color: "#1a254522" }
      },
      y: {
        ticks: {
          color: "#3a4d6a",
          font: { family: "IBM Plex Mono", size: 10 },
          callback: v => fmt(v)
        },
        grid: { color: "#1a2545" },
        title: { display: true, text: yLabel, color: "#3a4d6a", font: { size: 10 } }
      }
    }
  };
}

function destroyChart(chart) { if (chart) chart.destroy(); }

// Downsample arrays to at most `n` points for performance
function thin(arr, n = 400) {
  if (arr.length <= n) return arr;
  const step = Math.ceil(arr.length / n);
  return arr.filter((_, i) => i % step === 0);
}

// ── Render charts ─────────────────────────────────────────
function renderHistorical(data) {
  const labels = thin(data.historical.map(r => r.date));
  const prices = thin(data.historical.map(r => r.price));
  const tLabels = data.test_pred.map(r => r.date);
  const tActual = data.test_actual.map(r => r.price);
  const tPred   = data.test_pred.map(r => r.price);

  destroyChart(histChart);
  histChart = new Chart(ctxHist, {
    type: "line",
    data: {
      labels: [...labels, ...tLabels],
      datasets: [
        {
          label: "Historical Close",
          data: [...prices, ...Array(tLabels.length).fill(null)],
          borderColor: CYAN,
          borderWidth: 1.5,
          pointRadius: 0,
          tension: 0.2,
        },
        {
          label: "Actual (test)",
          data: [...Array(labels.length).fill(null), ...tActual],
          borderColor: GREEN,
          borderWidth: 1.5,
          pointRadius: 0,
          tension: 0.1,
        },
        {
          label: "Model fit",
          data: [...Array(labels.length).fill(null), ...tPred],
          borderColor: GOLD,
          borderDash: [4, 3],
          borderWidth: 1.5,
          pointRadius: 0,
          tension: 0.1,
        },
      ]
    },
    options: baseChartOptions()
  });
}

function renderForecast(data) {
  const histLabels = thin(data.historical.map(r => r.date), 120);
  const histPrices = thin(data.historical.map(r => r.price), 120);
  const fLabels = data.forecast.map(r => r.date);
  const fPrices = data.forecast.map(r => r.price);
  const last = data.historical.at(-1);

  destroyChart(forecastChart);
  forecastChart = new Chart(ctxForecast, {
    type: "line",
    data: {
      labels: [...histLabels, last.date, ...fLabels],
      datasets: [
        {
          label: "Historical",
          data: [...histPrices, last.price, ...Array(fLabels.length).fill(null)],
          borderColor: CYAN,
          borderWidth: 1.5,
          pointRadius: 0,
          tension: 0.2,
        },
        {
          label: "Forecast",
          data: [...Array(histLabels.length).fill(null), last.price, ...fPrices],
          borderColor: RED,
          backgroundColor: "rgba(255,23,68,0.06)",
          borderWidth: 2,
          pointRadius: 0,
          fill: true,
          tension: 0.3,
        }
      ]
    },
    options: baseChartOptions()
  });
}

// ── Render table ──────────────────────────────────────────
function renderTable(forecast) {
  forecastBody.innerHTML = "";
  forecast.forEach((row, i) => {
    const tr = document.createElement("tr");
    const change = i === 0 ? null : row.price - forecast[i - 1].price;
    const changePct = change !== null ? (change / forecast[i - 1].price) * 100 : null;
    const arrow = change === null ? "" : change >= 0 ? "▲" : "▼";
    const clr   = change === null ? "" : change >= 0 ? "color:var(--green)" : "color:var(--red)";

    tr.innerHTML = `
      <td>${i + 1}</td>
      <td>${row.date}</td>
      <td class="price-cell">${fmt(row.price)}</td>
      <td style="${clr}">${change !== null ? arrow + " " + fmt(Math.abs(change)).replace("$","") : "—"}</td>
      <td style="${clr}">${changePct !== null ? arrow + " " + Math.abs(changePct).toFixed(2) + "%" : "—"}</td>
    `;
    forecastBody.appendChild(tr);
  });
}

// ── CSV export ────────────────────────────────────────────
downloadBtn.addEventListener("click", () => {
  if (!lastForecast) return;
  const rows = ["Day,Date,Predicted Price (USD)"];
  lastForecast.forEach((r, i) => rows.push(`${i + 1},${r.date},${r.price}`));
  const blob = new Blob([rows.join("\n")], { type: "text/csv" });
  const url  = URL.createObjectURL(blob);
  const a    = document.createElement("a");
  a.href = url;
  a.download = `crypto_forecast_${topTicker.textContent.toLowerCase()}_${new Date().toISOString().slice(0,10)}.csv`;
  a.click();
  URL.revokeObjectURL(url);
});

// ── Run prediction ────────────────────────────────────────
runBtn.addEventListener("click", async () => {
  const ticker = sel.value;
  const name   = sel.options[sel.selectedIndex]?.dataset.name || ticker;
  const epochs = +epochSlider.value;
  const days   = +daysSlider.value;

  if (!ticker) return;

  // Loading state
  runBtn.disabled = true;
  showState("loading-state");
  loadingState.style.display = "flex";

  const steps = [
    "Fetching market data from Yahoo Finance…",
    "Scaling & preparing sequences…",
    "Training LSTM model — this may take a moment…",
    "Generating future forecasts…",
    "Assembling results…",
  ];
  let stepIdx = 0;
  loadingStep.textContent = steps[0];
  const stepTimer = setInterval(() => {
    stepIdx = Math.min(stepIdx + 1, steps.length - 1);
    loadingStep.textContent = steps[stepIdx];
  }, 4000);

  try {
    const res = await fetch("/api/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ticker, name, epochs, days }),
    });

    clearInterval(stepTimer);
    const data = await res.json();

    if (!res.ok) throw new Error(data.error || `Server error ${res.status}`);

    // Update topbar
    topTicker.textContent = data.ticker;
    topName.textContent   = data.name;

    // KPIs
    const info = data.ticker_info;
    kpiLast.textContent = fmt(info.last_price);
    kpiHigh.textContent = fmt(info.max_price);
    kpiLow.textContent  = fmt(info.min_price);

    // Charts
    renderHistorical(data);
    renderForecast(data);

    // Table
    lastForecast = data.forecast;
    renderTable(data.forecast);

    showState("results-state");
  } catch (e) {
    clearInterval(stepTimer);
    errorMsg.textContent = e.message;
    showState("error-state");
    errorState.style.display = "flex";
    console.error("Prediction error:", e);
  } finally {
    runBtn.disabled = false;
  }
});
