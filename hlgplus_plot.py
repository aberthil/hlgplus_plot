#!/usr/bin/env python3
"""HLG+ brightness plotter — quietvoid hdr10plus_tool / dovi_tool look & feel.

Reads HLG+ JSON produced by hlgplus_tool extract (or hlgplus_json) and writes a PNG.
Does not modify Hugoved hlgplus_tool; Plotter / apps should call this for overlays.

  python hlgplus_plot.py -i metadata.json -o plot.png
  python hlgplus_plot.py -i metadata.json -o plot.png -t "HLG+ plot"
"""
from __future__ import annotations

TOOL_VERSION = "0.1.1"

import argparse
import json
import sys
from pathlib import Path
from typing import Any, List, Sequence, Tuple

DEFAULT_TITLE = "HLG+ plot"
DEFAULT_PROFILE = "A"

# Match quietvoid hdr10plus_tool / dovi_tool plot palette and canvas (3000×1200).
_PLOT_MAX_COLOR = (65 / 255.0, 105 / 255.0, 225 / 255.0)  # royal blue
_PLOT_AVG_COLOR = (75 / 255.0, 0 / 255.0, 130 / 255.0)  # indigo
_PLOT_NITS_TICKS = (
    0.01,
    0.1,
    0.5,
    1.0,
    2.5,
    5.0,
    10.0,
    25.0,
    50.0,
    100.0,
    200.0,
    400.0,
    600.0,
    1000.0,
    2000.0,
    4000.0,
    10000.0,
)


def nits_to_pq(nits: float) -> float:
    """ST.2084 absolute luminance (cd/m²) → PQ code value in [0, 1]."""
    y = max(float(nits), 0.0) / 10000.0
    if y <= 0.0:
        return 0.0
    m1 = 2610.0 / 16384.0
    m2 = 2523.0 / 32.0
    c1 = 3424.0 / 4096.0
    c2 = 2413.0 / 128.0
    c3 = 2392.0 / 128.0
    return ((c1 + c2 * (y**m1)) / (1.0 + c3 * (y**m1))) ** m2


def pq_to_nits(pq: float) -> float:
    """ST.2084 PQ code value → absolute luminance (cd/m²)."""
    p = max(min(float(pq), 1.0), 0.0)
    if p <= 0.0:
        return 0.0
    m1 = 2610.0 / 16384.0
    m2 = 2523.0 / 32.0
    c1 = 3424.0 / 4096.0
    c2 = 2413.0 / 128.0
    c3 = 2392.0 / 128.0
    inv = 1.0 / m2
    num = max(p**inv - c1, 0.0)
    den = c2 - c3 * (p**inv)
    if den <= 0.0:
        return 0.0
    return 10000.0 * (num / den) ** (1.0 / m1)


def series_from_scene_info(scenes: Sequence[dict]) -> Tuple[List[float], List[float], List[int]]:
    """Same units as Hugoved hlgplus_tool plot: MaxScl/10 and AverageRGB/10 → nits."""
    max_nits: List[float] = []
    avg_nits: List[float] = []
    scene_ids: List[int] = []
    for scene in scenes:
        lp = scene.get("LuminanceParameters") or {}
        ms = list(lp.get("MaxScl") or [0, 0, 0])
        max_nits.append(max(float(x) for x in ms) / 10.0 if ms else 0.0)
        avg_nits.append(float(lp.get("AverageRGB", 0)) / 10.0)
        scene_ids.append(int(scene.get("SceneId", 0)))
    return max_nits, avg_nits, scene_ids


def plot_hlgplus_json(
    data: dict[str, Any],
    path_png: str | Path,
    title: str = DEFAULT_TITLE,
) -> Tuple[int, int]:
    """Write a PNG matching hdr10plus_tool plot chrome. Returns (frames, scenes)."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.lines import Line2D
        from matplotlib.ticker import FixedLocator, FuncFormatter
    except Exception as exc:
        raise RuntimeError(
            f"matplotlib is required for hlgplus_plot: {type(exc).__name__}: {exc}"
        ) from exc

    scenes = data.get("SceneInfo") or []
    if not scenes:
        raise ValueError("Metadata has no SceneInfo entries")

    max_nits, avg_nits, scene_ids = series_from_scene_info(scenes)
    max_pq = [nits_to_pq(v) for v in max_nits]
    avg_pq = [nits_to_pq(v) for v in avg_nits]
    x = list(range(len(scenes)))

    maxcll = max(max_nits) if max_nits else 0.0
    maxcll_avg = sum(max_nits) / len(max_nits) if max_nits else 0.0
    maxfall = max(avg_nits) if avg_nits else 0.0
    maxfall_avg = sum(avg_nits) / len(avg_nits) if avg_nits else 0.0

    info = data.get("JSONInfo") or {}
    profile = str(info.get("HDR10plusProfile") or info.get("Profile") or DEFAULT_PROFILE)
    summary = data.get("SceneInfoSummary") or {}
    scene_frames = summary.get("SceneFrameNumbers")
    if isinstance(scene_frames, list) and scene_frames:
        scene_count = len(scene_frames)
    else:
        scene_count = len(set(scene_ids))

    fig = plt.figure(figsize=(25.0, 10.0), dpi=120, facecolor="white")
    ax = fig.add_subplot(111)
    ax.set_facecolor("white")

    ax.fill_between(x, max_pq, 0.0, color=_PLOT_MAX_COLOR, alpha=0.25, linewidth=0, zorder=1)
    ax.plot(x, max_pq, color=_PLOT_MAX_COLOR, linewidth=2.0, zorder=2)
    ax.fill_between(x, avg_pq, 0.0, color=_PLOT_AVG_COLOR, alpha=0.50, linewidth=0, zorder=3)
    ax.plot(x, avg_pq, color=_PLOT_AVG_COLOR, linewidth=2.0, zorder=4)

    ax.set_xlim(0, max(len(scenes) - 1, 1))
    ax.set_ylim(0.0, 1.0)
    tick_pq = [nits_to_pq(n) for n in _PLOT_NITS_TICKS]
    ax.yaxis.set_major_locator(FixedLocator(tick_pq))
    ax.yaxis.set_major_formatter(
        FuncFormatter(lambda v, _pos: f"{(pq_to_nits(v) * 1000.0) / 1000.0:g}")
    )
    ax.set_xlabel("frames", fontsize=14)
    ax.set_ylabel("nits (cd/m²)", fontsize=14)
    ax.tick_params(labelsize=12)
    ax.grid(True, which="major", color=(0, 0, 0), alpha=0.10, linewidth=0.8)
    ax.set_axisbelow(True)

    max_label = f"Maximum (MaxCLL: {maxcll:.2f} nits, avg: {maxcll_avg:.2f} nits)"
    avg_label = f"Average (MaxFALL: {maxfall:.2f} nits, avg: {maxfall_avg:.2f} nits)"
    legend_handles = [
        Line2D([0], [0], color=_PLOT_MAX_COLOR, linewidth=2.0, label=max_label),
        Line2D([0], [0], color=_PLOT_AVG_COLOR, linewidth=2.0, label=avg_label),
    ]
    ax.legend(
        handles=legend_handles,
        loc="lower left",
        frameon=True,
        fancybox=False,
        edgecolor="black",
        fontsize=12,
        framealpha=1.0,
        facecolor="white",
    )

    fig.suptitle(title, fontsize=22, fontweight="regular", y=0.98)
    fig.text(
        0.06,
        0.935,
        f"Frames: {len(scenes)}. Profile {profile}. Scenes: {scene_count}.",
        fontsize=13,
        ha="left",
        va="top",
    )
    fig.text(
        0.06,
        0.905,
        "Peak brightness source: MaxSCL",
        fontsize=13,
        ha="left",
        va="top",
    )

    fig.subplots_adjust(left=0.06, right=0.98, top=0.86, bottom=0.08)
    path_png = Path(path_png)
    path_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path_png, facecolor="white")
    plt.close(fig)
    return len(scenes), scene_count


def plot_file(path_json: str | Path, path_png: str | Path, title: str = DEFAULT_TITLE) -> Tuple[int, int]:
    path_json = Path(path_json)
    if not path_json.is_file():
        raise FileNotFoundError(f"Input JSON not found: {path_json}")
    with path_json.open("r", encoding="utf-8") as fp:
        data = json.load(fp)
    return plot_hlgplus_json(data, path_png, title=title)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="hlgplus_plot",
        description="Plot HLG+ / ST 2094 App 4 JSON to a PNG (hdr10plus_tool look & feel).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"hlgplus_plot {TOOL_VERSION}",
    )
    parser.add_argument("-i", "--input", required=True, help="HLG+ metadata JSON (from hlgplus_tool extract)")
    parser.add_argument("-o", "--output", required=True, help="Output PNG path")
    parser.add_argument(
        "-t",
        "--title",
        default=DEFAULT_TITLE,
        help=f"Title at the top of the plot (default: {DEFAULT_TITLE})",
    )
    args = parser.parse_args(argv)

    try:
        frames, scenes = plot_file(args.input, args.output, title=args.title)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"Frames: {frames}")
    print(f"Scenes: {scenes}")
    print(f"Output: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
