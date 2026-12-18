const columns = [
  ["block", "Block"],
  ["captureDate", "Set capture date"],
  ["splatDate", "Splat date"],
  ["source", "Source"],
  ["bytes", "File size"],
  ["name", "Splat parameters"],
];
const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });
const bytesPerMiB = 1024 ** 2;
const sizeFormat = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 });
const splatTimeFormat = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/Los_Angeles",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

export const formatNames = { spz: "SPZ", ply: "PLY" };

// A row serves its `file`. The same model in the other format sits in `spz` on a PLY row and
// in `ply` on an SPZ row, each as `{ file, bytes }`.
export function splatFormats(trial) {
  const own = trial.file.split(".").pop();
  const bytes = trial.bytes ?? Number(trial.size) * bytesPerMiB;
  const formats = {
    [own]: {
      file: trial.file,
      bytes: Number.isSafeInteger(bytes) && bytes > 0 ? bytes : null,
    },
  };
  for (const format of Object.keys(formatNames)) {
    const other = trial[format];
    if (format !== own && other?.file)
      formats[format] = { file: other.file, bytes: other.bytes };
  }
  return formats;
}

// Return the format to load: the `format` URL parameter when the row has it, else the SPZ.
// Every SPZ comes from a PLY, so each row links to both as `?model=KEY&format=spz` and
// `?model=KEY&format=ply`. The PLY fallback serves only a row that lacks its SPZ.
export function chooseFormat(formats, requested) {
  if (Object.hasOwn(formatNames, requested ?? "") && formats[requested]) return requested;
  return formats.spz ? "spz" : "ply";
}

export function catalogName(trial) {
  return trial.name || trial.parameters || trial.navLabel || trial.label;
}

export function splatSources(trial) {
  const explicit = Array.isArray(trial.source) ? trial.source : [trial.source];
  const catalogSource = explicit.filter((source) => source === "drone" || source === "i360");
  if (catalogSource.length) return [...new Set(catalogSource)];
  const description = [trial.label, trial.navLabel, trial.parameters]
    .filter(Boolean)
    .join(" ");
  return [
    /\bdrone\b/i.test(description) ? "drone" : "",
    /\bi360\b/i.test(description) ? "i360" : "",
  ].filter(Boolean);
}

// A row with `duplicateOf` serves the same files as the row it names, so the table hides it
// for every reader. "Show hidden" shows it, and its `?model=` link keeps working.
export function matchesCatalogFilters(trial, filters, isHidden) {
  return (
    ((!isHidden && !trial.duplicateOf) || filters.showHidden === true) &&
    (!filters.block || trial.block === filters.block) &&
    (!filters.source || splatSources(trial).includes(filters.source)) &&
    (!filters.publication || (trial.publication || "experiment") === filters.publication)
  );
}

const sourceNames = { drone: "Drone", i360: "i360" };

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

  const publication = document.querySelector("#review-publication-filter");
  const block = document.querySelector("#review-block-filter");
  const source = document.querySelector("#review-source-filter");
  const showHidden = document.querySelector("#review-show-hidden");
  const hiddenKey = "splat-review-hidden:" + location.pathname;
  const filtersKey = "splat-review-filters:" + location.pathname;
  const blocks = [
    ...new Set(
      Object.values(trials)
        .map((trial) => trial.block)
        .filter(Boolean),
    ),
  ];
  block.append(...blocks.sort(collator.compare).map((name) => new Option(name, name)));
  const hidden = new Set();
  try {
    const savedHidden = JSON.parse(localStorage.getItem(hiddenKey));
    if (Array.isArray(savedHidden)) {
      for (const key of savedHidden) if (Object.hasOwn(trials, key)) hidden.add(key);
    }
    const saved = JSON.parse(sessionStorage.getItem(filtersKey));
    for (const [filter, value] of [
      [publication, saved?.publication],
      [block, saved?.block],
      [source, saved?.source],
    ]) {
      if ([...filter.options].some((option) => option.value === value)) filter.value = value;
    }
    showHidden.checked = saved?.showHidden === true;
  } catch {
    // The catalog remains usable when browser storage is unavailable.
  }
  let revealActive = true;
  const table = document.createElement("table");
  table.append(document.createElement("colgroup"));
  const header = table.createTHead().insertRow();
  const body = table.createTBody();
  const rows = Object.entries(trials).map(([key, trial]) => {
    const formats = splatFormats(trial);
    const values = {
      ...trial,
      bytes: formats[chooseFormat(formats, null)].bytes,
      splatTime: Date.parse(trial.splatCreatedAt),
      source: splatSources(trial)
        .map((name) => sourceNames[name])
        .join(" + "),
      name: catalogName(trial),
    };
    const row = document.createElement("tr");
    for (const [field] of columns.slice(0, -1)) {
      const cell = row.insertCell();
      if (field === "bytes" && values.bytes) {
        cell.textContent = `${sizeFormat.format(values.bytes / bytesPerMiB)} MiB`;
        cell.title = Object.entries(formats)
          .filter(([, entry]) => entry.bytes)
          .map(
            ([format, entry]) =>
              `${formatNames[format]} ${sizeFormat.format(entry.bytes)} bytes`,
          )
          .join(" · ");
      } else if (
        field === "splatDate" &&
        values.splatDate &&
        Number.isFinite(values.splatTime)
      ) {
        const time = document.createElement("time");
        time.dateTime = trial.splatCreatedAt;
        time.textContent = `${values.splatDate} ${splatTimeFormat.format(values.splatTime)}`;
        cell.append(time);
      } else {
        cell.textContent = values[field] || "—";
      }
    }
    const link = document.createElement("a");
    link.href = "?model=" + encodeURIComponent(key);
    link.textContent = values.name;
    if (trial.parameters && trial.parameters !== values.name) link.title = trial.parameters;
    if (key === activeKey) link.setAttribute("aria-current", "page");
    row.insertCell().append(link);
    const visibility = document.createElement("button");
    visibility.type = "button";
    visibility.className = "catalog-visibility";
    row.insertCell().append(visibility);
    visibility.addEventListener("click", () => {
      if (key === activeKey) revealActive = false;
      if (hidden.has(key)) hidden.delete(key);
      else hidden.add(key);
      try {
        localStorage.setItem(hiddenKey, JSON.stringify([...hidden]));
      } catch {
        // Keep the change for this page when persistent storage is unavailable.
      }
      render();
      if (row.isConnected) visibility.focus();
      else showHidden.focus();
    });
    return { key, row, values, visibility };
  });

  const headings = columns.map(([field, label]) => {
    table.querySelector("colgroup").append(document.createElement("col"));
    const cell = document.createElement("th");
    cell.scope = "col";
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    if (field === "splatDate") button.title = "Export date and time in Pacific Time";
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

  table.querySelector("colgroup").append(document.createElement("col"));
  const visibilityHeading = document.createElement("th");
  visibilityHeading.scope = "col";
  visibilityHeading.textContent = "Visibility";
  header.append(visibilityHeading);

  function getFilters() {
    return {
      publication: publication.value,
      block: block.value,
      source: source.value,
      showHidden: showHidden.checked,
    };
  }

  function render() {
    for (const { field, cell, arrow } of headings) {
      const current = sort.field === field;
      if (current) cell.setAttribute("aria-sort", sort.direction);
      else cell.removeAttribute("aria-sort");
      arrow.textContent = current ? (sort.direction === "ascending" ? " ▲" : " ▼") : "";
    }
    const dateColumn = sort.field === "splatDate" || sort.field === "captureDate";
    const ordered = [...rows];
    if (!dateColumn && sort.direction === "descending") ordered.reverse();
    const sign = sort.direction === "descending" ? -1 : 1;
    ordered.sort(({ values: a }, { values: b }) => {
      const left = a[sort.field];
      const right = b[sort.field];
      if (Boolean(left) !== Boolean(right)) return left ? -1 : 1;
      if (sort.field === "bytes") return sign * ((left ?? 0) - (right ?? 0));
      const primary = collator.compare(left || "", right || "");
      if (primary || !dateColumn) return sign * primary;
      if (sort.field === "captureDate") {
        if (Boolean(a.splatDate) !== Boolean(b.splatDate)) return a.splatDate ? -1 : 1;
        const day = collator.compare(a.splatDate || "", b.splatDate || "");
        if (day) return sign * day;
      }
      const aHasTime = Number.isFinite(a.splatTime);
      const bHasTime = Number.isFinite(b.splatTime);
      if (aHasTime !== bHasTime) return aHasTime ? -1 : 1;
      return aHasTime ? sign * (a.splatTime - b.splatTime) : 0;
    });
    const filters = getFilters();
    const visible = ordered.filter(
      ({ key }) =>
        (revealActive && key === activeKey) ||
        matchesCatalogFilters(trials[key], filters, hidden.has(key)),
    );
    for (const { key, values, visibility, row } of visible) {
      const duplicateOf = trials[key].duplicateOf;
      const isHidden = Boolean(duplicateOf) || hidden.has(key);
      visibility.textContent = duplicateOf ? "Duplicate" : isHidden ? "Hidden" : "Visible";
      visibility.disabled = Boolean(duplicateOf);
      visibility.setAttribute(
        "aria-label",
        duplicateOf
          ? `Duplicate of ${catalogName(trials[duplicateOf])}. Hidden for every reader.`
          : `${visibility.textContent} in catalog. ${isHidden ? "Show" : "Hide"} ${values.label}`,
      );
      row.classList.toggle("catalog-hidden", isHidden);
    }
    body.replaceChildren(...visible.map(({ row }) => row));
    if (!visible.length) {
      const cell = body.insertRow().insertCell();
      cell.colSpan = columns.length + 1;
      cell.textContent = "No splats match these filters.";
    }
  }

  region.replaceChildren(table);
  render();
  for (const filter of [publication, block, source, showHidden]) {
    filter.addEventListener("change", () => {
      revealActive = false;
      try {
        sessionStorage.setItem(filtersKey, JSON.stringify(getFilters()));
      } catch {
        // Filters still apply in this view.
      }
      render();
      region.scrollTop = 0;
    });
  }
  const active = body.querySelector('[aria-current="page"]')?.closest("tr");
  if (active) {
    const snap = new ResizeObserver(() => {
      if (!region.clientHeight) return;
      snap.disconnect();
      if (!body.contains(active)) return;
      const headerBottom =
        region.getBoundingClientRect().top +
        region.clientTop +
        header.getBoundingClientRect().height;
      region.scrollTop += active.getBoundingClientRect().top - headerBottom;
    });
    snap.observe(region);
    // Reapply after the browser restores scroll when showing this page from history.
    addEventListener("pageshow", () => snap.observe(region));
  }
}
