"""Create scientific figures from reusable sensor analysis tables."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

from sensors.reporting.data import TZ, read_time
from common.io.json_helpers import load_json_object

COLORS = {
    "B North": "#197f8d",
    "Cc": "#c46820",
    "P": "#7654a5",
    "F": "#498548",
    "Ca": "#b14368",
}


def create_figures(analysis: Path, output: Path) -> None:
    """Plot the full selected period with gaps and source units preserved."""
    output.mkdir(parents=True, exist_ok=True)
    config = load_json_object(analysis / "analysis.json")["config"]
    hourly = read_time(analysis / "hourly.csv.gz")
    daily = read_time(analysis / "daily.csv")
    inventory = pd.read_csv(analysis / "inventory.csv", index_col=0)
    event_path = analysis / "rain_events.csv"
    events = (
        pd.read_csv(event_path)
        if event_path.stat().st_size > 1
        else pd.DataFrame(columns=["substantial", "start", "end"])
    )
    rain_path = analysis / "rain_daily.csv"
    rain = read_time(rain_path) if rain_path.exists() else pd.DataFrame()
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )
    start, stop = pd.Timestamp(config["start"]), pd.Timestamp(config["stop"])

    def finish(fig, axes, name, note):
        for ax in axes:
            ax.grid(axis="y", alpha=0.2)
            ax.set_xlim(start, stop)
            for _, event in events[events.substantial.astype(bool)].iterrows():
                t = pd.Timestamp(event.start).tz_convert(TZ)
                ax.axvspan(
                    t, pd.Timestamp(event.end).tz_convert(TZ), color="#9bc6dd", alpha=0.2
                )
        axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%b %d", tz=TZ))
        fig.text(0.09, 0.012, note, fontsize=9, color="#4b5660")
        fig.tight_layout(rect=[0, 0.065, 1, 1])
        fig.savefig(output / f"{name}.png", dpi=160)
        fig.savefig(output / f"{name}.svg")
        plt.close(fig)

    fig, axes = plt.subplots(
        3, 1, figsize=(11.5, 9), sharex=True, gridspec_kw={"height_ratios": [0.65, 1, 1]}
    )
    if not rain.empty:
        axes[0].bar(rain.index, rain["sum"], width=0.8, color="#467fa4")
    else:
        axes[0].text(
            0.5, 0.5, "No selected rain observations", transform=axes[0].transAxes, ha="center"
        )
    axes[0].set_title(
        "Rain and soil response across the vineyard",
        loc="left",
        fontsize=16,
        fontweight="bold",
        pad=15,
    )
    axes[0].set_ylabel("ATMOS 41 rain\n(mm/day)")
    for ax, measurement, label in [
        (axes[1], "soil_water", "SE01-LS soil water (%)"),
        (
            axes[2],
            "matric_potential_kpa",
            "TEROS-22 matric potential (kPa)\nless negative = wetter",
        ),
    ]:
        for series, m in inventory[inventory.measurement == measurement].iterrows():
            ax.plot(
                hourly.index,
                hourly[series],
                color=COLORS.get(m.block),
                lw=1.6,
                label=f"{m.block} {m.slope} / {m.device_name}",
            )
        ax.set_ylabel(label)
    if axes[1].lines:
        axes[1].legend(ncols=2, fontsize=9, loc="upper left")
    if axes[2].lines:
        axes[2].legend(ncols=2, fontsize=8, loc="upper left")
    finish(
        fig,
        axes,
        "rain-soil",
        "Pacific time. Hourly medians except daily rain sums. Gaps remain blank.\n"
        "Rain totals are incomplete. Matric calibration is unvalidated. "
        "Shading marks substantial recorded rain clusters.",
    )

    fig, axes = plt.subplots(5, 1, figsize=(12, 13), sharex=True)
    for ax, block in zip(axes, ["B North", "P", "F", "Cc", "Ca"]):
        subset = inventory[
            (inventory.block == block) & inventory.measurement.str.startswith("soil_water")
        ]
        for series, m in subset.iterrows():
            ax.plot(
                hourly.index,
                hourly[series],
                lw=1.2,
                label=f"{m.slope}, {m.device_name}, {m.measurement}",
            )
        ax.set_ylabel(f"{block}\nMoisture (%)")
        if not subset.empty:
            ax.legend(ncols=3, fontsize=8, loc="upper left")
    axes[0].set_title(
        "SE01-LS and SE0X-LS soil water content by block", loc="left", fontsize=17
    )
    finish(
        fig,
        axes,
        "all-moisture",
        "Pacific time. Separate vertical scales by block. "
        "Probe numbers do not establish depth.\n"
        "Single and quad installations are not controlled slope replicates.",
    )

    fig, axes = plt.subplots(3, 1, figsize=(12, 10), sharex=True)
    for ax, measurement, label in [
        (axes[0], "temperature", "EM500-CO2 air temperature (°C)"),
        (axes[1], "humidity", "EM500-CO2 relative humidity (%)"),
        (axes[2], "co2", "EM500-CO2 CO₂ (ppm)"),
    ]:
        for series, m in inventory[inventory.measurement == measurement].iterrows():
            ax.plot(
                daily.index,
                daily[series],
                lw=1.25,
                label=f"{m.block} {m.slope} / {m.device_name}",
            )
        ax.set_ylabel(label)
        if ax.lines:
            ax.legend(ncols=4, fontsize=7, loc="upper left")
    axes[0].set_title("Air measurements across blocks and slopes", loc="left", fontsize=17)
    finish(
        fig,
        axes,
        "air-comparison",
        "Daily medians of hourly medians. "
        "Days require the configured minimum observed hours.\n"
        "Differences can reflect exposure, installation, calibration, and location.",
    )

    extra = [
        ("atmos_gust_speed_m_s", "ATMOS 41 gust (m/s)"),
        ("atmos_solar_w_m2", "ATMOS 41 solar (W/m²)"),
        ("uv_a_irradiance_w_m2", "Apogee SU-221 UV-A (W/m²)"),
        ("purpleair_pm2_5_atm_a_ug_m3", "PurpleAir PM₂.₅ ATM (µg/m³)"),
        ("pressure", "EM500-PP pressure (kPa)"),
    ]
    fig, axes = plt.subplots(5, 1, figsize=(12, 13), sharex=True)
    for ax, (measurement, label) in zip(axes, extra):
        measurements = [measurement]
        if measurement == "purpleair_pm2_5_atm_a_ug_m3":
            measurements.append("purpleair_pm2_5_atm_b_ug_m3")
        subset = inventory[inventory.measurement.isin(measurements)]
        if measurement == "pressure":
            subset = subset[subset.device_name.str.startswith("EM500-PP")]
        for series, meta in subset.iterrows():
            label_text = "Channel B" if "_b_" in meta.measurement else "Channel A"
            ax.plot(hourly.index, hourly[series], lw=1, label=label_text)
        if len(subset) > 1:
            ax.legend(fontsize=8)
        if subset.empty:
            ax.text(0.5, 0.5, "No readings returned", transform=ax.transAxes, ha="center")
        ax.set_ylabel(label)
    axes[0].set_title("Other environmental sensors", loc="left", fontsize=17)
    finish(
        fig,
        axes,
        "other-sensors",
        "Hourly medians. PM₂.₅ values are reported estimates, "
        "without correction or health classification.\n"
        "Screening does not establish causes of excursions or calibration validity.",
    )


def main() -> None:
    """Create PNG and SVG figures for any completed analysis folder."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analysis", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    create_figures(args.analysis, args.output)


if __name__ == "__main__":
    main()
