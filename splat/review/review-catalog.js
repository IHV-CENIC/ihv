const columns = [
  ["block", "Block"],
  ["captureDate", "Set capture date"],
  ["splatDate", "Splat date"],
  ["bytes", "PLY size"],
  ["parameters", "Splat parameters"],
];
const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });
const bytesPerMiB = 1024 ** 2;
const sizeFormat = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 });

export function attachReviewCatalog(region, trials, activeKey) {
  const storageKey = "splat-review-sort:" + location.pathname;
  let sort = { field: "splatDate", direction: "descending" };
  try {
    const saved = JSON.parse(sessionStorage.getItem(storageKey));
    if (
      columns.some(([field]) => field === saved?.field) &&
      ["ascending", "descending"].includes(saved.direction)
    ) {
      sort = saved;
    }
  } catch {
    // Sorting still works without session storage.
  }

  const filter = document.querySelector("#review-publication-filter");
  const table = document.createElement("table");
  table.append(document.createElement("colgroup"));
  const header = table.createTHead().insertRow();
  const body = table.createTBody();
  const rows = Object.entries(trials).map(([key, trial]) => {
    const bytes = trial.bytes ?? Number(trial.size) * bytesPerMiB;
    const values = {
      ...trial,
      bytes: Number.isSafeInteger(bytes) && bytes > 0 ? bytes : null,
      parameters: trial.parameters || trial.navLabel || trial.label,
    };
    const row = document.createElement("tr");
    for (const [field] of columns.slice(0, -1)) {
      const cell = row.insertCell();
      if (field === "bytes" && values.bytes) {
        cell.textContent = `${sizeFormat.format(values.bytes / bytesPerMiB)} MiB`;
        if (values.bytes === trial.bytes) cell.title = `${sizeFormat.format(bytes)} bytes`;
      } else {
        cell.textContent = values[field] || "—";
      }
    }
    const link = document.createElement("a");
    link.href = "?model=" + encodeURIComponent(key);
    link.textContent = values.parameters;
    if (key === activeKey) link.setAttribute("aria-current", "page");
    row.insertCell().append(link);
    return { row, values };
  });

  const headings = columns.map(([field, label]) => {
    table.querySelector("colgroup").append(document.createElement("col"));
    const cell = document.createElement("th");
    cell.scope = "col";
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    const arrow = document.createElement("span");
    arrow.setAttribute("aria-hidden", "true");
    button.append(arrow);
    button.addEventListener("click", () => {
      const descending = sort.field === field && sort.direction === "ascending";
      sort = { field, direction: descending ? "descending" : "ascending" };
      try {
        sessionStorage.setItem(storageKey, JSON.stringify(sort));
      } catch {
        // A storage failure does not prevent sorting in this view.
      }
      render();
      region.scrollTop = 0;
    });
    cell.append(button);
    header.append(cell);
    return { field, cell, arrow };
  });

  function render() {
    for (const { field, cell, arrow } of headings) {
      const current = sort.field === field;
      if (current) cell.setAttribute("aria-sort", sort.direction);
      else cell.removeAttribute("aria-sort");
      arrow.textContent = current ? (sort.direction === "ascending" ? " ▲" : " ▼") : "";
    }
    const ordered = sort.direction === "descending" ? [...rows].reverse() : [...rows];
    const sign = sort.direction === "descending" ? -1 : 1;
    ordered.sort(({ values: a }, { values: b }) => {
      const left = a[sort.field];
      const right = b[sort.field];
      if (Boolean(left) !== Boolean(right)) return left ? -1 : 1;
      if (sort.field === "bytes") return sign * ((left ?? 0) - (right ?? 0));
      return sign * collator.compare(left || "", right || "");
    });
    const visible = ordered.filter(
      ({ values }) => !filter?.value || (values.publication || "experiment") === filter.value,
    );
    body.replaceChildren(...visible.map(({ row }) => row));
  }

  region.replaceChildren(table);
  render();
  filter?.addEventListener("change", () => {
    render();
    region.scrollTop = 0;
  });
  const active = body.querySelector('[aria-current="page"]')?.closest("tr");
  if (active) {
    const bottom = active.getBoundingClientRect().bottom;
    region.scrollTop = Math.max(0, bottom - region.getBoundingClientRect().bottom);
  }
}
