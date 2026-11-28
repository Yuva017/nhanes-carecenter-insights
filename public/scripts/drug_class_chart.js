import { ageGroups } from "./age_groups.js";

const metrics = {
  entry_count: "Medication entries",
  participant_count: "Unique participants",
};
const count = new Intl.NumberFormat();
const percent = new Intl.NumberFormat(undefined, {
  style: "percent",
  maximumFractionDigits: 1,
});

function wrapLabel(label, width) {
  const lines = [];
  let line = "";
  for (const part of label.split(/\s+/)) {
    if (line && line.length + part.length + 1 > width) {
      lines.push(line);
      line = "";
    }
    line = line ? `${line} ${part}` : part;
  }
  return [...lines, line];
}

function summarize(rows, selectedPeriod, selectedAge) {
  const countedCohorts = new Set();
  const cohortSizes = new Map();
  const classes = new Map();
  for (const row of rows) {
    if (selectedPeriod && row.period_label !== selectedPeriod) continue;
    if (selectedAge && row.age_group !== selectedAge) continue;

    const cohort = `${row.cycle_id}/${row.age_group}`;
    if (!countedCohorts.has(cohort)) {
      countedCohorts.add(cohort);
      cohortSizes.set(
        row.age_group,
        (cohortSizes.get(row.age_group) ?? 0) + row.cohort_size,
      );
    }

    if (row.drug_class === null) continue;
    if (!classes.has(row.drug_class)) {
      classes.set(row.drug_class, {
        name: row.drug_class,
        entry_count: 0,
        participant_count: 0,
        ages: new Map(),
      });
    }
    const totals = classes.get(row.drug_class);
    const previous = totals.ages.get(row.age_group);
    totals.ages.set(row.age_group, {
      entry_count: (previous?.entry_count ?? 0) + row.entry_count,
      participant_count:
        (previous?.participant_count ?? 0) + row.participant_count,
    });
    totals.entry_count += row.entry_count;
    totals.participant_count += row.participant_count;
  }
  return { cohortSizes, classes };
}

export function createDrugChart(rows) {
  const period = document.getElementById("drugPeriod");
  const age = document.getElementById("drugAge");
  const metric = document.getElementById("drugMetric");
  const search = document.getElementById("drugSearch");
  const limit = document.getElementById("drugLimit");
  const plot = document.getElementById("drugPlot");
  const frame = document.getElementById("drugFrame");
  const canvas = document.getElementById("drugChart");
  const status = document.getElementById("drugChartStatus");
  const breakdown = document.getElementById("drugBreakdown");
  const classDetails = document.getElementById("drugClassDetails");
  const table = document.getElementById("drugAgeRows");
  let visible = [];
  let cohortSizes;
  let bands = [];

  for (const label of new Set(rows.map((row) => row.period_label))) {
    period.add(new Option(label, label));
  }
  for (const group of ageGroups.filter(({ key }) =>
    rows.some((row) => row.age_group === key),
  )) {
    age.add(new Option(group.label, group.key));
  }

  const chart = new Chart(canvas, {
    type: "bar",
    data: { labels: [], datasets: [] },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: { mode: "index", axis: "y", intersect: false },
      onClick(_event, elements) {
        if (!elements.length) return;
        classDetails.value = visible[elements[0].index].name;
        showBreakdown();
      },
      scales: {
        x: {
          stacked: true,
          beginAtZero: true,
          ticks: { precision: 0 },
          title: { display: true, text: metrics[metric.value] },
        },
        y: {
          stacked: true,
          grid: { display: false },
          ticks: {
            autoSkip: false,
            callback(value) {
              return wrapLabel(
                this.getLabelForValue(value),
                this.chart.width < 535 ? 19 : 36,
              );
            },
          },
        },
      },
      plugins: {
        legend: { onClick: () => {} },
        tooltip: {
          filter: (item) => item.raw > 0,
          callbacks: {
            title: ([item]) => (item ? wrapLabel(item.label, 38) : []),
            label: ({ dataset, dataIndex }) => {
              const values = visible[dataIndex].ages.get(dataset.ageKey);
              return `${dataset.label}: ${count.format(values.participant_count)} participants · ${count.format(values.entry_count)} entries`;
            },
          },
        },
      },
    },
  });

  function showBreakdown() {
    const drug = visible.find(({ name }) => name === classDetails.value);
    if (!drug) return;
    table.replaceChildren(
      ...bands.map(({ key, label }) => {
        const row = document.createElement("tr");
        const heading = document.createElement("th");
        heading.scope = "row";
        heading.textContent = label;
        row.append(heading);

        const { entry_count = 0, participant_count = 0 } =
          drug.ages.get(key) ?? {};
        const cohortSize = cohortSizes.get(key);
        for (const value of [
          count.format(entry_count),
          `${count.format(participant_count)} of ${count.format(cohortSize)}`,
          percent.format(participant_count / cohortSize),
        ]) {
          row.insertCell().textContent = value;
        }
        return row;
      }),
    );
  }

  function update() {
    const term = search.value.trim().toLocaleLowerCase();
    const scope = summarize(rows, period.value, age.value);
    cohortSizes = scope.cohortSizes;
    bands = ageGroups.filter(({ key }) => cohortSizes.has(key));
    const matchingClasses = [...scope.classes.values()]
      .filter(({ name }) => name.toLocaleLowerCase().includes(term))
      .sort(
        (a, b) =>
          b[metric.value] - a[metric.value] || a.name.localeCompare(b.name),
      );

    visible =
      limit.value === "all"
        ? matchingClasses
        : matchingClasses.slice(0, Number(limit.value));
    plot.hidden = visible.length === 0;
    breakdown.hidden = plot.hidden;
    status.hidden = !plot.hidden;
    status.textContent = plot.hidden
      ? "No medication records match these filters."
      : "";
    chart.setActiveElements([]);
    chart.tooltip.setActiveElements([], { x: 0, y: 0 });
    if (plot.hidden) return;

    frame.style.setProperty(
      "--drug-plot-height",
      `${Math.max(285, 75 + 40 * visible.length)}px`,
    );
    chart.data.labels = visible.map(({ name }) => name);
    chart.data.datasets = bands.map(({ key, label, color }) => ({
      label,
      ageKey: key,
      backgroundColor: color,
      data: visible.map(({ ages }) => ages.get(key)?.[metric.value] ?? 0),
      maxBarThickness: 25,
    }));
    chart.options.scales.x.title.text = metrics[metric.value];
    canvas.setAttribute(
      "aria-label",
      `${metrics[metric.value]} by drug class and age group. Use the age breakdown table for exact counts.`,
    );
    chart.update();

    const selectedClass = classDetails.value;
    classDetails.replaceChildren(
      ...visible.map(({ name }) => new Option(name, name)),
    );
    if (visible.some(({ name }) => name === selectedClass))
      classDetails.value = selectedClass;
    showBreakdown();
  }

  for (const control of [period, age, metric, limit])
    control.addEventListener("change", update);
  search.addEventListener("input", update);
  classDetails.addEventListener("change", showBreakdown);
  update();
  document.getElementById("drugFilters").disabled = false;
}
