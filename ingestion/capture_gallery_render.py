"""Render an offline, per-capture GPS gallery from the saved report snapshot."""

import math
import re
import textwrap
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Polygon
from matplotlib.ticker import ScalarFormatter, MaxNLocator


def slug(s):
    """Return a short filename label."""
    return re.sub(r"[^A-Za-z0-9_-]+", "-", s).strip("-")[:95] or "set"


def ring_bounds(r):
    """Return the extent of one polygon ring."""
    xs, ys = zip(*r)
    return min(xs), min(ys), max(xs), max(ys)


def intersects(a, b):
    """Check whether two extents overlap."""
    return a[0] <= b[2] and a[2] >= b[0] and a[1] <= b[3] and a[3] >= b[1]


def center(r):
    """Find a polygon label position."""
    # Polygon area centroid; use a vertex mean for degenerate rings.
    area = x = y = 0
    for a, b in zip(r, r[1:] + r[:1]):
        cross = a[0] * b[1] - b[0] * a[1]
        area += cross
        x += (a[0] + b[0]) * cross
        y += (a[1] + b[1]) * cross
    return (
        (x / (3 * area), y / (3 * area))
        if abs(area) > 1e-12
        else (sum(p[0] for p in r) / len(r), sum(p[1] for p in r) / len(r))
    )


def render(row, bounds, out):
    """Render one physical capture and return its relative PNG path."""
    fig, ax = plt.subplots(figsize=(10, 8), dpi=140)
    try:
        fig.patch.set_facecolor("#fcfcfa")
        ax.set_facecolor("#fcfcfa")
        tracks = row["tracks"]
        pts = [p for t in tracks for p in t["points"]]
        n = len(pts)
        single = bool(pts) and len({tuple(p) for p in pts}) == 1
        if not pts:
            ax.axis("off")
            message = (
                "NO GPS: deferred for manual sorting"
                if row["state"] == "NO_GPS"
                else "GPS not available in the saved reports"
            )
            ax.text(
                0.5,
                0.57,
                message,
                transform=ax.transAxes,
                ha="center",
                va="center",
                fontsize=18,
                weight="bold",
                wrap=True,
            )
            ax.text(
                0.5,
                0.45,
                "No track or location is inferred.\nThis image records the metadata gap.",
                transform=ax.transAxes,
                ha="center",
                fontsize=13,
                color="#555",
            )
        else:
            xs, ys = zip(*pts)
            lon0, lat0, lon1, lat1 = min(xs), min(ys), max(xs), max(ys)
            padx = max(0.0006, (lon1 - lon0) * 0.15)
            pady = max(0.00045, (lat1 - lat0) * 0.15)
            view = (lon0 - padx, lat0 - pady, lon1 + padx, lat1 + pady)
            cx = (view[0] + view[2]) / 2
            cy = (view[1] + view[3]) / 2
            dx = view[2] - view[0]
            dy = view[3] - view[1]
            ratio = (0.87 * 10) / (0.68 * 8) / max(0.05, math.cos(math.radians(cy)))
            if dx / dy < ratio:
                dx = dy * ratio
            else:
                dy = dx / ratio
            view = (cx - dx / 2, cy - dy / 2, cx + dx / 2, cy + dy / 2)
            # Use a projected local aspect while retaining longitude/latitude axes.
            ax.set_xlim(view[0], view[2])
            ax.set_ylim(view[1], view[3])
            ax.set_aspect(1 / max(0.05, math.cos(math.radians((lat0 + lat1) / 2))))
            for i, block in enumerate(bounds["blocks"]):
                for ring in block["rings"]:
                    if not intersects(ring_bounds(ring), view):
                        continue
                    color = (
                        "#ffe1b5"
                        if block["id"] == row.get("current_block")
                        else plt.cm.Pastel2(i % 8)
                    )
                    ax.add_patch(
                        Polygon(
                            ring,
                            closed=True,
                            facecolor=color,
                            edgecolor="#777",
                            alpha=0.48,
                            linewidth=0.75,
                            zorder=1,
                        )
                    )
                    cx, cy = center(ring)
                    if view[0] < cx < view[2] and view[1] < cy < view[3]:
                        ax.text(
                            cx,
                            cy,
                            block["label"],
                            ha="center",
                            va="center",
                            fontsize=9,
                            color="#343a40",
                            clip_on=True,
                            zorder=2,
                            bbox=dict(facecolor="white", alpha=0.55, edgecolor="none", pad=1),
                        )
            visible_routes = []
            for route in bounds["routes"]:
                drawn = False
                for ring in route["rings"]:
                    if not intersects(ring_bounds(ring), view):
                        continue
                    ax.add_patch(
                        Polygon(
                            ring,
                            closed=True,
                            fill=False,
                            edgecolor="#638b31",
                            linestyle="--",
                            linewidth=1.0,
                            alpha=0.7,
                            zorder=2,
                        )
                    )
                    drawn = True
                if drawn:
                    visible_routes.append(route["label"])
            for t in tracks:
                pp = t["points"]
                color = "#be3d4a" if t["kind"] == "embedded" else "#173b7a"
                if len(pp) > 1:
                    ax.plot(*zip(*pp), color=color, linewidth=0.75, alpha=0.75, zorder=3)
                    ax.scatter(
                        *pp[0],
                        s=29,
                        c="#51bd71",
                        edgecolors="#164d28",
                        linewidths=0.5,
                        zorder=5,
                    )
                    ax.scatter(*pp[-1], s=28, c="#ee922c", marker="x", linewidths=1, zorder=5)
                else:
                    ax.scatter(
                        *pp[0],
                        color=color,
                        s=15 if n > 20 else 60,
                        marker="^" if t["kind"] == "embedded" else "o",
                        zorder=4,
                        alpha=0.8,
                    )
            handles = []
            kinds = {t["kind"] for t in tracks}
            if "sidecar" in kinds:
                handles.append(Line2D([0], [0], color="#173b7a", lw=1.5, label="Sidecar GPS"))
            if "summary" in kinds:
                handles.append(
                    Line2D([0], [0], color="#173b7a", lw=1.5, label="Set-level GPS summary")
                )
            if "embedded" in kinds:
                handles.append(
                    Line2D([0], [0], color="#be3d4a", marker="^", lw=1, label="Embedded GPS")
                )
            if any(len(t["points"]) > 1 for t in tracks):
                handles.extend(
                    [
                        Line2D(
                            [0], [0], marker="o", color="#51bd71", lw=0, label="Track start"
                        ),
                        Line2D([0], [0], marker="x", color="#ee922c", lw=0, label="Track end"),
                    ]
                )
            if visible_routes:
                handles.append(
                    Line2D(
                        [0],
                        [0],
                        color="#638b31",
                        linestyle="--",
                        lw=1,
                        label="UgCS: " + ", ".join(visible_routes),
                    )
                )
            ax.legend(handles=handles, loc="best", fontsize=8, framealpha=0.9)
            ax.set_xlabel("Longitude", fontsize=9)
            ax.set_ylabel("Latitude", fontsize=9)
            ax.tick_params(labelsize=8)
            for axis in [ax.xaxis, ax.yaxis]:
                axis.set_major_locator(MaxNLocator(5))
                formatter = ScalarFormatter(useOffset=False)
                formatter.set_scientific(False)
                axis.set_major_formatter(formatter)
            ax.grid(alpha=0.12, zorder=0)
        status = (
            "Single GPS position; no route can be inferred"
            if single
            else f"{n:,} plotted GPS samples · GPS records: {len(tracks):,}"
            if pts
            else "No GPS track"
        )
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
            if pts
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
