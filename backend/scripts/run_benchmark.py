"""Run the 100-OD-pair benchmark on the loaded graph + latest snapshot and save JSON + Markdown.

    python scripts/run_benchmark.py [--pairs 100] [--seed 42] [--departure 2026-12-20T09:00:00+05:30]
Output: reports/benchmark/benchmark_latest_<mode>.json and .md
"""
import argparse
import json

import _bootstrap  # noqa: F401
from _bootstrap import ROOT


def fmt(v, nd=2):
    return "n/a" if v is None else (f"{v:.{nd}f}" if isinstance(v, float) else str(v))


def to_markdown(res: dict) -> str:
    s, c = res["summary"], res["config"]
    fz, td = s["frozen_snapshot_objective"], s["time_dependent_evaluation"]
    lines = [f"# Hawa Mode benchmark ({res['data_mode']} mode)", ""]
    if res.get("warning"):
        lines += [f"> **{res['warning']}**", ""]
    lines += ["## Configuration", "", "| Key | Value |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in c.items()]
    lines += ["", "## Results", "", "| Metric | Value |", "|---|---|",
              f"| Pairs sampled / succeeded | {s['pairs_sampled']} / {s['pairs_succeeded']} |",
              f"| Failure rate | {fmt(s['failure_rate'], 3)} |",
              f"| Same-route share | {fmt(s['same_route_share'], 3)} |",
              f"| Exposure change % (frozen objective) mean / median | {fmt(fz['exposure_change_percent']['mean'])} / {fmt(fz['exposure_change_percent']['median'])} |",
              f"| Exposure change % (time-dependent) mean / median | {fmt(td['exposure_change_percent']['mean'])} / {fmt(td['exposure_change_percent']['median'])} |",
              f"| Negative cases (time-dependent) | {td['negative_cases']} |",
              f"| Lower-exposure share (frozen / time-dep.) | {fmt(fz['lower_exposure_share'], 3)} / {fmt(td['lower_exposure_share'], 3)} |",
              f"| No-meaningful-difference share (frozen / time-dep.) | {fmt(fz['no_meaningful_difference_share'], 3)} / {fmt(td['no_meaningful_difference_share'], 3)} |",
              f"| Time penalty min mean / median | {fmt(s['time_penalty_min']['mean'])} / {fmt(s['time_penalty_min']['median'])} |",
              f"| Time penalty % mean / median | {fmt(s['time_penalty_percent']['mean'])} / {fmt(s['time_penalty_percent']['median'])} |",
              f"| Latency ms p50 / p95 | {fmt(s['latency_ms']['p50'])} / {fmt(s['latency_ms']['p95'])} |",
              f"| A* explored nodes fastest mean / median / p95 | {fmt(s['astar_explored_nodes']['fastest']['mean'],1)} / {fmt(s['astar_explored_nodes']['fastest']['median'],1)} / {fmt(s['astar_explored_nodes']['fastest']['p95'],1)} |",
              f"| A* explored nodes cleanest mean / median / p95 | {fmt(s['astar_explored_nodes']['cleanest']['mean'],1)} / {fmt(s['astar_explored_nodes']['cleanest']['median'],1)} / {fmt(s['astar_explored_nodes']['cleanest']['p95'],1)} |",
              f"| Coverage (time) fastest / cleanest mean | {fmt(s['coverage_time_fraction']['fastest']['mean'],3)} / {fmt(s['coverage_time_fraction']['cleanest']['mean'],3)} |"]
    dv = s.get("dijkstra_verification")
    if dv:
        lines += [f"| A* = Dijkstra (fastest) | {dv['fastest_optimal_pairs']} / {dv['pairs_checked']} |",
                  f"| A* = Dijkstra (cleanest) | {dv['cleanest_optimal_pairs']} / {dv['pairs_checked']} |",
                  f"| Dijkstra explored nodes fastest / cleanest mean | {fmt(dv['dijkstra_explored_nodes']['fastest']['mean'],1)} / {fmt(dv['dijkstra_explored_nodes']['cleanest']['mean'],1)} |"]
    lines += ["", f"Latency boundary: {s['latency_ms']['boundary']}.", ""]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", type=int, default=100)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--departure", default=None)
    a = ap.parse_args()
    from backend.api.service import HawaService, ServiceError
    svc = HawaService()
    try:
        res = svc.run_benchmark(n_pairs=a.pairs, seed=a.seed, departure_time=a.departure)
    except ServiceError as exc:
        print(f"BENCHMARK NOT RUN: {exc.error}\n{exc.how_to_fix or ''}")
        return 2
    md = svc.benchmark_path().with_suffix(".md")
    md.write_text(to_markdown(res), encoding="utf-8")
    print(to_markdown(res))
    print(f"saved {svc.benchmark_path()} and {md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
