/** Refresh published capture records without resetting the reader's filters. */
const filters = ["source", "state", "gps"];
let cards = [];
let revision = "";
function filter() {
  let count = 0;
  const query = document.getElementById("search").value.toLowerCase();
  for (const card of cards) {
    card.hidden =
      !card.dataset.search.includes(query) ||
      filters.some(
        (key) =>
          document.getElementById(key).value &&
          card.dataset[key] !== document.getElementById(key).value,
      );
    if (!card.hidden) count++;
  }
  document.getElementById("count").textContent = `${count} / ${cards.length} sets`;
}
function cardFor(record) {
  const card = document.createElement("article");
  card.dataset.source = record.source;
  card.dataset.state = record.state;
  card.dataset.gps = record.gps_status;
  card.dataset.search = [
    record.source,
    record.state,
    record.name,
    record.date,
    record.path,
    record.gps_status,
  ]
    .join(" ")
    .toLowerCase();
  const link = document.createElement("a");
  // Only renderer-owned PNG paths can become image links.
  if (!/^images\/[a-f0-9]{16}-[a-f0-9]{64}\.png$/.test(record.image))
    throw new Error("Invalid capture image path");
  link.href = `data/${record.image}`;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  const image = document.createElement("img");
  image.src = link.href;
  image.loading = "lazy";
  image.alt = `GPS map for ${record.name}`;
  link.append(image);
  const heading = document.createElement("h2");
  heading.textContent = record.name;
  const detail = document.createElement("p");
  detail.textContent = `${record.source.toUpperCase()} · ${record.date} · ${record.state} · ${record.plotted_points.toLocaleString()} GPS samples`;
  const path = document.createElement("code");
  path.textContent = record.path;
  card.append(link, heading, detail, path);
  return card;
}
async function refresh() {
  const status = document.getElementById("updated");
  try {
    const response = await fetch("data/manifest.json", { cache: "no-store" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const manifest = await response.json();
    if (manifest.generated_at !== revision) {
      const next = manifest.sets.map(cardFor);
      document.querySelector("main").replaceChildren(...next);
      cards = next;
      revision = manifest.generated_at;
      filter();
    }
    status.textContent = `Updated ${new Date(revision).toLocaleString()} · refreshes every minute`;
  } catch (error) {
    status.textContent = `Could not refresh captures (${error.message}). Retrying in one minute.`;
  }
}
for (const key of [...filters, "search"])
  document.getElementById(key).addEventListener("input", filter);
void refresh();
setInterval(refresh, 60000);
