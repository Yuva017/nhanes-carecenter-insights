import { ageGroups } from "./age_groups.js";

const ageBands = ageGroups.filter(({ key }) => key !== "unknown");

const count = new Intl.NumberFormat();
const bmi = new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 });
const share = new Intl.NumberFormat(undefined, {
  style: "percent",
  maximumFractionDigits: 1,
});
const bmiAxis = { display: true, text: "BMI (kg/m²)" };
const legend = { labels: { usePointStyle: true, boxWidth: 9 } };
const baseOptions = {
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
};

function measurementCoverage(observations, participants) {
  return participants ? share.format(observations / participants) : "—";
}

function middleHalf(row) {
  return row.observations
    ? `${bmi.format(row.q1_bmi)}–${bmi.format(row.q3_bmi)}`
    : "—";
}

function tooltipLabels(row) {
  return [
    `Median BMI: ${bmi.format(row.median_bmi)} kg/m²`,
    `Mean BMI: ${bmi.format(row.avg_bmi)} kg/m²`,
    `Middle 50%: ${middleHalf(row)} kg/m²`,
    `With BMI: ${count.format(row.observations)} of ${count.format(row.participants)} (${measurementCoverage(row.observations, row.participants)})`,
  ];
}

function trendChart(periods, bands, findRow) {
  const datasets = bands.map((band) => {
    const points = periods.map((period) => findRow(period, band.key));
    return {
      label: band.label,
      ageLabel: band.label,
      rows: points,
      data: points.map((row) => row?.median_bmi ?? null),
      borderColor: band.color,
      backgroundColor: band.color,
      pointStyle: band.marker,
      pointRadius: 3,
      borderWidth: 2,
      spanGaps: false,
    };
  });

  if (datasets.length === 1) {
    const median = datasets[0];
    median.label = "Median BMI";
    datasets.push({
      ...median,
      label: "Mean BMI",
      data: median.rows.map((row) => row?.avg_bmi ?? null),
      borderDash: [6, 4],
      pointStyle: "rectRot",
    });
  }

  return {
    type: "line",
    data: { labels: periods, datasets },
    options: {
      ...baseOptions,
      interaction: { mode: "nearest", intersect: false },
      scales: {
        x: {
          title: { display: true, text: "Survey period" },
          ticks: { maxRotation: 45 },
        },
        y: { grace: "8%", title: bmiAxis },
      },
      plugins: {
        legend,
        tooltip: {
          displayColors: false,
          filter: (_item, index) => index === 0,
          callbacks: {
            title: ([item]) => `${item.label} · ${item.dataset.ageLabel}`,
            label: ({ dataset, dataIndex }) =>
              tooltipLabels(dataset.rows[dataIndex]),
          },
        },
      },
    },
  };
}

function distributionChart(period, bands, findRow) {
  const rows = bands.map(({ key }) => findRow(period, key));
  return {
    type: "bar",
    data: {
      labels: bands.map(({ label }) => label),
      datasets: [
        {
          type: "line",
          label: "Median BMI",
          data: rows.map((row) => row?.median_bmi ?? null),
          showLine: false,
          pointRadius: 4,
          backgroundColor: "#183750",
          borderColor: "#183750",
        },
        {
          type: "line",
          label: "Mean BMI",
          data: rows.map((row) => row?.avg_bmi ?? null),
          showLine: false,
          pointRadius: 7,
          pointStyle: "rectRot",
          pointBorderWidth: 2,
          pointBackgroundColor: "transparent",
          backgroundColor: "#935020",
          borderColor: "#935020",
        },
        {
          label: "Middle 50%",
          data: rows.map((row) =>
            row?.observations ? [row.q1_bmi, row.q3_bmi] : null,
          ),
          backgroundColor: "#9fcfc8",
          borderColor: "#3e8277",
          borderWidth: 1,
          barThickness: 19,
          pointStyle: "rect",
        },
      ],
    },
    options: {
      ...baseOptions,
      indexAxis: "y",
      interaction: { mode: "index", axis: "y", intersect: false },
      scales: {
        x: { type: "linear", beginAtZero: false, grace: "8%", title: bmiAxis },
        y: { type: "category", offset: true, grid: { display: false } },
      },
      plugins: {
        legend: { ...legend, onClick: () => {} },
        tooltip: {
          displayColors: false,
          filter: (_item, index) => index === 0,
          callbacks: {
            label: ({ dataIndex }) => tooltipLabels(rows[dataIndex]),
          },
        },
      },
    },
  };
}

function showStatistics(periods, bands, findRow) {
  const table = document.getElementById("bmiStatistics");
  const tableRows = [];
  const totals = { observations: 0, participants: 0 };
  for (const period of periods) {
    for (const band of bands) {
      const row = findRow(period, band.key);
      if (!row) continue;

      const tableRow = document.createElement("tr");
      for (const value of [
        period,
        band.label,
        `${count.format(row.observations)} of ${count.format(row.participants)}`,
        measurementCoverage(row.observations, row.participants),
        row.observations ? bmi.format(row.avg_bmi) : "—",
        row.observations ? bmi.format(row.median_bmi) : "—",
        middleHalf(row),
      ]) {
        tableRow.insertCell().textContent = value;
      }
      tableRows.push(tableRow);
      totals.observations += row.observations;
      totals.participants += row.participants;
    }
  }
  table.replaceChildren(...tableRows);
  return totals;
}

export function createBmiChart(rows) {
  if (!Number.isInteger(rows[0]?.observations)) {
    throw new TypeError("The BMI statistics query is unavailable");
  }
  const byPeriod = new Map();
  for (const row of rows) {
    if (!byPeriod.has(row.period_label))
      byPeriod.set(row.period_label, new Map());
    byPeriod.get(row.period_label).set(row.age_group, row);
  }
  const findRow = (period, age) => byPeriod.get(period)?.get(age);
  const periods = [...byPeriod.keys()];
  const bands = ageBands.filter(({ key }) =>
    rows.some((row) => row.age_group === key),
  );
  const periodFilter = document.getElementById("bmiPeriodFilter");
  const ageFilter = document.getElementById("bmiAgeFilter");
  const frame = document.getElementById("bmiFrame");
  const canvas = document.getElementById("bmiChart");
  const description = document.getElementById("bmiViewDescription");
  let chart;

  for (const period of periods) periodFilter.add(new Option(period, period));
  for (const { label, key } of bands) ageFilter.add(new Option(label, key));

  function update() {
    const period = periodFilter.value;
    const selectedPeriods = period ? [period] : periods;
    const selectedBands = ageFilter.value
      ? bands.filter(({ key }) => key === ageFilter.value)
      : bands;
    const { observations, participants } = showStatistics(
      selectedPeriods,
      selectedBands,
      findRow,
    );
    document.getElementById("bmiMeasured").textContent =
      count.format(observations);
    document.getElementById("bmiCoverage").textContent = measurementCoverage(
      observations,
      participants,
    );
    document.getElementById("bmiDetails").hidden = participants === 0;
    chart?.destroy();
    chart = undefined;

    frame.hidden = observations === 0;
    frame.classList.toggle("bmi-distribution", Boolean(period));
    if (!observations) {
      description.textContent = participants
        ? "No BMI measurements were recorded for this selection"
        : "No participants match this selection";
      return;
    }
    let chartDescription = "Median BMI by age group across survey periods";
    if (period) {
      chartDescription = `${period} · The bars span the middle 50% of recorded BMI values`;
    } else if (selectedBands.length === 1) {
      chartDescription = `${selectedBands[0].label} · Mean and median BMI across survey periods`;
    }
    description.textContent = chartDescription;
    canvas.setAttribute("aria-label", description.textContent);
    const config = period
      ? distributionChart(period, selectedBands, findRow)
      : trendChart(periods, selectedBands, findRow);
    chart = new Chart(canvas, config);
  }

  update();
  document.getElementById("bmiSummary").hidden = false;
  for (const filter of [periodFilter, ageFilter]) {
    filter.disabled = false;
    filter.addEventListener("change", update);
  }
}
