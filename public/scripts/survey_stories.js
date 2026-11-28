import { ageGroups } from "./age_groups.js";

const count = new Intl.NumberFormat();
const decimal = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 });
const change = new Intl.NumberFormat(undefined, {
  maximumFractionDigits: 1,
  signDisplay: "exceptZero",
});
const percent = new Intl.NumberFormat(undefined, {
  style: "percent",
  maximumFractionDigits: 1,
});
const participantCount = (value) =>
  `${count.format(value)} ${value === 1 ? "participant" : "participants"}`;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function tableRow(label, values) {
  const row = element("tr");
  const heading = element("th", label);
  heading.scope = "row";
  row.append(heading);
  for (const value of values) row.insertCell().textContent = value;
  return row;
}

export function createDietaryChart(rows) {
  const baseline = document.getElementById("energyBaseline");
  const plot = document.getElementById("dietaryChart");
  const summary = document.getElementById("energySummary");
  const table = document.getElementById("energyTable");

  for (const row of rows)
    baseline.add(new Option(row.period_label, row.period_label));
  table.replaceChildren(
    ...rows.map((row) =>
      tableRow(row.period_label, [
        decimal.format(row.median_energy),
        count.format(row.observations),
      ]),
    ),
  );

  function update() {
    const reference = rows[baseline.selectedIndex];
    const differences = rows.map(
      ({ median_energy }) =>
        Math.round((median_energy - reference.median_energy) * 10) / 10,
    );
    const maxGap = Math.max(1, ...differences.map(Math.abs));
    summary.textContent = `${decimal.format(reference.median_energy)} kcal · ${participantCount(reference.observations)} at baseline`;
    plot.replaceChildren(
      ...rows.map(({ period_label }, index) => {
        const difference = differences[index];
        const isBaseline = index === baseline.selectedIndex;
        const row = element(
          "li",
          undefined,
          isBaseline ? "energy-row energy-baseline" : "energy-row",
        );
        const track = element("span", undefined, "energy-track");
        const bar = element("span", undefined, "energy-bar");
        track.setAttribute("aria-hidden", "true");
        bar.dataset.direction =
          difference === 0 ? "same" : difference < 0 ? "lower" : "higher";
        bar.style.setProperty(
          "--energy-width",
          `${(Math.abs(difference) / maxGap) * 50}%`,
        );
        track.append(bar);
        row.append(
          element("span", period_label),
          track,
          element(
            "span",
            isBaseline ? "Baseline" : `${change.format(difference)} kcal`,
            "energy-change",
          ),
        );
        return row;
      }),
    );
  }

  update();
  baseline.disabled = false;
  baseline.addEventListener("change", update);
}

export function createCoverageChart(rows) {
  if (!Number.isInteger(rows[0].with_both))
    throw new Error("Coverage overlap data is unavailable");
  const display = document.getElementById("coverageDisplay");
  const table = document.getElementById("coverageTable");
  const tints = ["#26766e", "#316b9e", "#80559e", "#bc7130"];

  function update() {
    table.replaceChildren(
      ...rows.map(
        ({
          period_label,
          participants,
          with_bmi,
          with_systolic,
          with_both,
        }) => {
          const groups = [
            with_both,
            with_bmi - with_both,
            with_systolic - with_both,
            participants - with_bmi - with_systolic + with_both,
          ];
          const row = tableRow(
            period_label,
            groups.map((value) =>
              display.value === "count"
                ? count.format(value)
                : percent.format(value / participants),
            ),
          );
          row.cells[0].append(
            element(
              "small",
              `n = ${count.format(participants)}`,
              "coverage-sample",
            ),
          );
          groups.forEach((value, index) => {
            const cell = row.cells[index + 1];
            const share = value / participants;
            cell.style.setProperty("--coverage-tint", tints[index]);
            cell.style.setProperty("--coverage-strength", `${share * 52}%`);
            cell.title = `${count.format(value)} of ${count.format(participants)} participants · ${percent.format(share)}`;
          });
          return row;
        },
      ),
    );
  }

  update();
  display.disabled = false;
  display.addEventListener("change", update);
}

const adultDecades = [2, 3, 4, 5, 6, 7, 8];
const decadeLabel = (decade) =>
  decade === 8 ? "80+" : `${decade * 10}–${decade * 10 + 9}`;
const pressureRange = ({ q1_systolic, q3_systolic }) =>
  `${decimal.format(q1_systolic)}–${decimal.format(q3_systolic)}`;

export function createSystolicChart(rows) {
  const select = document.getElementById("pressurePeriod");
  const summary = document.getElementById("pressureSummary");
  const table = document.getElementById("pressureTable");
  const periods = new Map(
    rows
      .filter((row) => row.cycle_id !== null)
      .map((row) => [row.cycle_id, row.period_label]),
  );
  for (const [id, label] of periods) select.add(new Option(label, id));

  let selected = [];
  const chart = new Chart(document.getElementById("systolicChart"), {
    type: "line",
    data: { labels: adultDecades.map(decadeLabel), datasets: [] },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: { mode: "index", intersect: false },
      scales: {
        x: {
          title: { display: true, text: "Age (years)" },
          ticks: { maxRotation: 0 },
        },
        y: { grace: "8%", title: { display: true, text: "mmHg" } },
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          displayColors: false,
          filter: ({ datasetIndex }) => datasetIndex === 2,
          callbacks: {
            label: ({ dataIndex }) => {
              const stats = selected[dataIndex];
              return [
                `Median: ${decimal.format(stats.median_systolic)} mmHg`,
                `Middle 50%: ${pressureRange(stats)} mmHg`,
                `Participants: ${count.format(stats.observations)}`,
              ];
            },
          },
        },
      },
    },
  });

  function update() {
    chart.setActiveElements([]);
    chart.tooltip.setActiveElements([], { x: 0, y: 0 });
    const cycle = select.value ? Number(select.value) : null;
    const byAge = new Map(
      rows
        .filter((row) => row.cycle_id === cycle)
        .map((row) => [row.age_decade, row]),
    );
    selected = adultDecades.map((age) => byAge.get(age));
    const values = (metric) => selected.map((row) => row?.[metric] ?? null);
    const boundary = {
      borderColor: "#a282ba",
      borderWidth: 1,
      pointRadius: 0,
      order: 2,
    };

    chart.data.datasets = [
      { ...boundary, label: "25th percentile", data: values("q1_systolic") },
      {
        ...boundary,
        label: "75th percentile",
        data: values("q3_systolic"),
        fill: { target: 0, above: "rgba(162, 130, 186, 0.24)" },
      },
      {
        label: "Median",
        data: values("median_systolic"),
        order: 1,
        borderColor: "#694586",
        backgroundColor: "#694586",
        pointRadius: 3,
        borderWidth: 2,
      },
    ];
    chart.update();

    const measured = [...byAge.values()];
    summary.textContent = `${participantCount(measured.reduce((sum, row) => sum + row.observations, 0))} aged 20+ with readings`;
    table.replaceChildren(
      ...measured.map((row) =>
        tableRow(decadeLabel(row.age_decade), [
          decimal.format(row.median_systolic),
          pressureRange(row),
          count.format(row.observations),
        ]),
      ),
    );
  }

  update();
  select.disabled = false;
  select.addEventListener("change", update);
}

const entryBands = [
  { label: "0 linked entries", color: "#aebcc4" },
  { label: "1 entry", color: "#3d8299" },
  { label: "2 entries", color: "#26766e" },
  { label: "3–4 entries", color: "#79539a" },
  { label: "5+ entries", color: "#b76529" },
];

function waffleTiles(totals, enrollment) {
  const allocated = totals.map((value) =>
    Math.floor((100 * value) / enrollment),
  );
  const remainders = totals.map((value, index) => ({
    index,
    remainder: (100 * value) % enrollment,
  }));
  const remaining = 100 - allocated.reduce((sum, value) => sum + value, 0);
  remainders.sort((a, b) => b.remainder - a.remainder);
  for (const { index } of remainders.slice(0, remaining)) allocated[index] += 1;
  return allocated.flatMap((tiles, index) =>
    Array.from({ length: tiles }, () => {
      const tile = element("span", undefined, "entry-tile");
      tile.style.setProperty("--entry-color", entryBands[index].color);
      return tile;
    }),
  );
}

export function createMedicationCoverageChart(rows) {
  const period = document.getElementById("entryPeriod");
  const age = document.getElementById("entryAge");
  const scope = document.getElementById("entryScope");
  const plot = document.getElementById("medicationCoverageChart");
  const summary = document.getElementById("entrySummary");
  const legend = document.getElementById("entryLegend");

  for (const label of new Set(rows.map((row) => row.period_label)))
    period.add(new Option(label, label));
  for (const { key, label } of ageGroups) {
    if (rows.some((row) => row.age_group === key))
      age.add(new Option(label, key));
  }

  function update() {
    const linkedOnly = scope.value === "linked";
    const totals = entryBands.map(() => 0);
    for (const row of rows) {
      if (period.value && row.period_label !== period.value) continue;
      if (age.value && row.age_group !== age.value) continue;
      if (linkedOnly && row.band === 0) continue;
      totals[row.band] += row.participants;
    }

    const enrollment = totals.reduce((sum, value) => sum + value, 0);
    plot.parentElement.hidden = enrollment === 0;
    const cohortDescription = linkedOnly
      ? "with linked entries"
      : "in the selected cohort";
    summary.textContent = enrollment
      ? `${participantCount(enrollment)} ${cohortDescription}`
      : "No participants match this selection.";
    if (!enrollment) return;

    plot.replaceChildren(...waffleTiles(totals, enrollment));
    legend.replaceChildren(
      ...entryBands.flatMap(({ label, color }, index) => {
        if (linkedOnly && index === 0) return [];
        const row = element("li");
        const chip = element("span", undefined, "entry-chip");
        chip.setAttribute("aria-hidden", "true");
        chip.style.setProperty("--entry-color", color);
        row.append(
          chip,
          element("span", label),
          element("strong", percent.format(totals[index] / enrollment)),
          element("span", participantCount(totals[index]), "entry-count"),
        );
        return [row];
      }),
    );
  }

  update();
  for (const control of [period, age, scope]) {
    control.disabled = false;
    control.addEventListener("change", update);
  }
}
