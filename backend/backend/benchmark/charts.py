"""Charts and CSV for the authoritative 100-OD benchmark (backend/benchmark/od_benchmark.py).

Reuses the plotting theme from the intelligence workstream. Every figure is stamped with the
data provenance (fixture vs live), so a fixture run can never be mistaken for a Mumbai result.
"""
from __future__ import annotations

import csv
from pathlib import Path


def write_pairs_csv(res: dict, path: Path) -> Path:
    cols = ["pair", "origin_node", "destination_node", "straight_line_m", "latency_ms", "same_route",
            "fastest_duration_s", "fastest_distance_m", "fastest_exposure_td", "fastest_coverage", "fastest_explored",
            "cleanest_duration_s", "cleanest_distance_m", "cleanest_exposure_td", "cleanest_coverage", "cleanest_explored",
            "exposure_change_percent_td", "time_penalty_min", "astar_equals_dijkstra_fastest", "astar_equals_dijkstra_cleanest"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for r in res.get("pairs", []):
            f, c = r["fastest"], r["cleanest"]
            ef, ec = f["exposure_time_dependent"], c["exposure_time_dependent"]
            ch = (ef - ec) / ef * 100.0 if (ef and ec is not None and ef > 0) else None
            d = r.get("dijkstra") or {}
            w.writerow([r["pair"], r["origin_node"], r["destination_node"], round(r["straight_line_m"], 1),
                        round(r["latency_ms"], 3), r["same_route"],
                        round(f["duration_s"], 2), round(f["distance_m"], 1), ef, f["coverage_time_fraction"], f["explored_nodes"],
                        round(c["duration_s"], 2), round(c["distance_m"], 1), ec, c["coverage_time_fraction"], c["explored_nodes"],
                        None if ch is None else round(ch, 4), round((c["duration_s"] - f["duration_s"]) / 60.0, 4),
                        d.get("fastest_optimal"), d.get("cleanest_optimal")])
    return path


def write_charts(res: dict, out_dir: Path) -> dict[str, str]:
    """Returns {chart_name: path}. Needs matplotlib; returns {} if it is not installed."""
    try:
        import matplotlib.pyplot as plt

        from ..intelligence.plotting import AMBER, CYAN, EMERALD, MUTED, ROSE, apply_theme
    except ImportError:
        return {}
    pairs = res.get("pairs") or []
    if not pairs:
        return {}
    apply_theme()
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = res.get("warning") or f"{res.get('data_mode', 'live')} mode · seed {res['config']['seed']} · graph {res['config']['graph_version']}"
    mode = res.get("data_mode", "live")
    out: dict[str, str] = {}

    def watermark(fig, text):  # provenance stamp below the axes, clear of the x-label
        fig.subplots_adjust(bottom=0.24)
        fig.text(0.99, 0.015, text, ha="right", va="bottom", fontsize=7.5, color=AMBER)

    changes, penalties = [], []
    for r in pairs:
        ef, ec = r["fastest"]["exposure_time_dependent"], r["cleanest"]["exposure_time_dependent"]
        if ef and ec is not None and ef > 0:
            changes.append((ef - ec) / ef * 100.0)
            penalties.append((r["cleanest"]["duration_s"] - r["fastest"]["duration_s"]) / 60.0)

    if changes:
        fig, ax = plt.subplots(figsize=(7, 4))
        ax.hist(changes, bins=20, color=EMERALD, alpha=0.85)
        tol = res["config"]["tolerance_relative"] * 100
        ax.axvspan(-tol, tol, color=MUTED, alpha=0.18, label=f"±{tol:.0f}% no meaningful difference")
        ax.set(title="Estimated exposure change: Green vs Fastest (time-dependent)", xlabel="% lower than fastest", ylabel="OD pairs")
        ax.legend()
        watermark(fig, stamp)
        p = out_dir / f"benchmark_exposure_change_{mode}.png"
        fig.savefig(p, dpi=130, bbox_inches="tight")
        plt.close(fig)
        out["exposure_change"] = str(p)

        fig, ax = plt.subplots(figsize=(7, 4))
        ax.scatter(penalties, changes, s=16, color=CYAN, alpha=0.8)
        ax.axhline(0, color=ROSE, lw=0.8)
        ax.set(title="Trade-off: extra travel time vs exposure change", xlabel="Green extra time (min)", ylabel="% lower exposure")
        watermark(fig, stamp)
        p = out_dir / f"benchmark_tradeoff_{mode}.png"
        fig.savefig(p, dpi=130, bbox_inches="tight")
        plt.close(fig)
        out["tradeoff"] = str(p)

    fig, ax = plt.subplots(figsize=(7, 4))
    ax.hist([r["latency_ms"] for r in pairs], bins=20, color=AMBER, alpha=0.85)
    lat = res["summary"]["latency_ms"]
    for q, c in (("p50", CYAN), ("p95", ROSE)):
        if lat.get(q) is not None:
            ax.axvline(lat[q], color=c, lw=1.2, label=f"{q} {lat[q]:.1f} ms")
    ax.set(title="Route engine latency per OD pair", xlabel="ms (both A* searches + evaluation)", ylabel="OD pairs")
    ax.legend()
    watermark(fig, stamp)
    p = out_dir / f"benchmark_latency_{mode}.png"
    fig.savefig(p, dpi=130, bbox_inches="tight")
    plt.close(fig)
    out["latency"] = str(p)

    if all("dijkstra" in r for r in pairs):
        fig, ax = plt.subplots(figsize=(7, 4))
        labels = ["A* fastest", "Dijkstra fastest", "A* cleanest", "Dijkstra cleanest"]
        data = [[r["fastest"]["explored_nodes"] for r in pairs], [r["dijkstra"]["fastest_explored_nodes"] for r in pairs],
                [r["cleanest"]["explored_nodes"] for r in pairs], [r["dijkstra"]["cleanest_explored_nodes"] for r in pairs]]
        ax.boxplot(data, tick_labels=labels, showfliers=False)
        ax.set(title="Explored nodes: A* vs Dijkstra (same optimal cost)", ylabel="nodes explored")
        watermark(fig, stamp)
        p = out_dir / f"benchmark_explored_nodes_{mode}.png"
        fig.savefig(p, dpi=130, bbox_inches="tight")
        plt.close(fig)
        out["explored_nodes"] = str(p)
    return out
