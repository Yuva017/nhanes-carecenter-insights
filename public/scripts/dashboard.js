import { requestAPI } from "./api.js";
import { createBmiChart } from "./bmi_explorer.js";
import { createDrugChart } from "./drug_class_chart.js";
import {
  createCoverageChart,
  createDiabetesChart,
  createDietaryChart,
  createMedicationCoverageChart,
  createSystolicChart,
} from "./survey_stories.js";

const status = document.getElementById("dashboardStatus");

async function loadChartData(name, label) {
  const payload = await requestAPI(`charts/${name}`, label);
  const rows = Array.isArray(payload) ? payload : payload?.rows;
  if (!Array.isArray(rows)) {
    throw new TypeError(`${name} must contain an array`);
  }
  return rows;
}

function requireRows(rows, name) {
  if (rows.length === 0) {
    throw new Error(`${name} contains no chart data`);
  }
  return rows;
}

const charts = [
  ["bmi_by_age_cycle", "bmiChart", createBmiChart],
  ["meds_by_age_cycle", "drugChart", createDrugChart],
  ["energy_by_cycle", "dietaryChart", createDietaryChart],
  ["diabetes_by_age_cycle", "diabetesChart", createDiabetesChart],
  ["coverage_by_cycle", "coverageChart", createCoverageChart],
  ["systolic_percentiles_by_age", "systolicChart", createSystolicChart],
  [
    "medication_entry_distribution",
    "medicationCoverageChart",
    createMedicationCoverageChart,
  ],
];
const outcomes = await Promise.allSettled(
  charts.map(async ([dataset, canvas, draw]) => {
    try {
      const title = document
        .getElementById(canvas)
        .closest("article")
        .querySelector("h2").textContent;
      draw(requireRows(await loadChartData(dataset, title), dataset));
    } catch (error) {
      const message = document.createElement("p");
      message.className = "chart-unavailable";
      message.textContent = "Chart data is currently unavailable";
      document.getElementById(canvas).replaceWith(message);
      throw error;
    }
  }),
);
const ready = outcomes.filter(({ status }) => status === "fulfilled").length;
status.textContent =
  ready === charts.length
    ? "Charts loaded from PostgreSQL"
    : `${ready} of ${charts.length} charts loaded. Some datasets are unavailable`;
status.classList.toggle("status-error", ready === 0);
