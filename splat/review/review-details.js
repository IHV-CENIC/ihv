import { splatSources } from "./review-catalog.js?v=7";

export function splatDetailRows(trial) {
  const details = [
    ["Block", trial.block],
    ["Capture date", trial.captureDate],
    [
      "Source",
      splatSources(trial)
        .map((source) => (source === "drone" ? "Drone" : "i360"))
        .join(" + "),
    ],
    ["Export time", trial.splatCreatedAt],
    ["Training steps", trial.steps],
    ["Parameters", trial.parameters],
    ...Object.entries(trial.generation || {}),
  ];
  return details.filter(([, value]) => value !== "" && value != null);
}

// The download keeps the extension of the served file, because experiments can be SPZ.
export function splatDownload(trial, key) {
  const format = trial.file.split(".").pop();
  const name = [trial.block, trial.captureDate, key].filter(Boolean).join("-");
  return { name: `${name}.${format}`, label: `Download ${format.toUpperCase()}` };
}

export function attachSplatDetails(section, trial) {
  const rows = splatDetailRows(trial).flatMap(([label, value]) => {
    const term = document.createElement("dt");
    term.textContent = label;
    const description = document.createElement("dd");
    description.textContent = String(value);
    return [term, description];
  });
  section.querySelector("dl").replaceChildren(...rows);
}

export function attachSplatComments(section, key) {
  const list = section.querySelector("ol");
  const form = section.querySelector("form");
  const submit = form.querySelector("button");
  const status = section.querySelector("[role=status]");
  const url = new URL("./api/comments", location.href);
  url.searchParams.set("model", key);

  function append(comment) {
    const row = document.createElement("li");
    const heading = document.createElement("strong");
    const timestamp = document.createElement("time");
    const body = document.createElement("p");
    heading.textContent = comment.author || "Anonymous";
    timestamp.dateTime = comment.createdAt;
    timestamp.textContent = new Date(comment.createdAt).toLocaleString();
    body.textContent = comment.text;
    row.append(heading, " · ", timestamp, body);
    list.append(row);
  }

  let loading = false;
  let posting = false;
  section.addEventListener("toggle", async () => {
    if (!section.open || loading || posting) return;
    loading = true;
    submit.disabled = true;
    status.textContent = "Loading comments…";
    try {
      const response = await fetch(url);
      if (!response.ok) throw new Error("Could not load comments.");
      const comments = await response.json();
      list.replaceChildren();
      comments.forEach(append);
      status.textContent = comments.length ? "" : "No comments yet.";
    } catch {
      status.textContent = "Comments could not be loaded.";
    } finally {
      loading = false;
      submit.disabled = false;
    }
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (loading || posting) return;
    const fields = new FormData(form);
    const text = fields.get("text").trim();
    if (!text) {
      status.textContent = "Enter a comment.";
      return;
    }
    posting = true;
    submit.disabled = true;
    status.textContent = "Posting…";
    try {
      const response = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ author: fields.get("author"), text }),
      });
      if (!response.ok) {
        const error = await response.json().catch(() => null);
        throw new Error(error?.error || "Comment could not be posted.");
      }
      append(await response.json());
      form.reset();
      status.textContent = "Comment posted.";
    } catch (error) {
      status.textContent = error.message || "Comment could not be posted.";
    } finally {
      posting = false;
      submit.disabled = false;
    }
  });
}
