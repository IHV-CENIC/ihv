"""Render an offline, per-capture GPS gallery from the saved report snapshot."""

import re
import textwrap
from ingestion.media.capture_gallery_map import draw_capture_map

import matplotlib.pyplot as plt


def slug(s):
    """Return a short filename label."""
    return re.sub(r"[^A-Za-z0-9_-]+", "-", s).strip("-")[:95] or "set"


def render(row, bounds, out):
    """Render one physical capture and return its relative PNG path."""
    fig, ax = plt.subplots(figsize=(10, 8), dpi=140)
    try:
        fig.patch.set_facecolor("#fcfcfa")
        status = draw_capture_map(ax, row, bounds)
        title = (
            f"{row['source'].upper()} · {row['date']} · {row['state']}\n"
            + "\n".join(textwrap.wrap(row["name"], 85))
            + f"\n{status}"
        )
        fig.suptitle(title, fontsize=12, weight="bold", y=0.976)
        assignment = row.get("current_block") or row.get("current_route")
        for boundary in bounds["blocks"] + bounds["routes"]:
            if boundary["id"] == assignment:
                assignment = boundary["label"]
                break
        note = (
            (
                "Current folder: "
                + assignment
                + ". This is a stored label, not a verified assignment.\n"
            )
            if assignment
            else ""
        )
        note += (
            "Saved GPS samples. File tracks stay separate.\n"
            "Green/orange marks identify each track, not the whole mission.\n"
            if any(track["points"] for track in row["tracks"])
            else ""
        )
        note += "\n".join(textwrap.wrap(row["path"], 125))
        fig.text(0.5, 0.025, note, ha="center", va="bottom", fontsize=7, color="#555")
        fig.subplots_adjust(top=0.84, bottom=0.16, left=0.09, right=0.96)
        dest = (
            out / row["source"] / row["state"] / (slug(row["name"]) + "-" + row["id"] + ".png")
        )
        dest.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(dest)
    finally:
        plt.close(fig)
    return dest.relative_to(out).as_posix()
