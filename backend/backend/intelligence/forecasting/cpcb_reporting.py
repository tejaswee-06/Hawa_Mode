"""Analysis, promotion gates, figures, tables and reports for the real-CPCB run."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

import numpy as np
import pandas as pd

from .cpcb_features import LEADS, hour_index_to_ts

NAMES = {"ridge": "ridge", "hgb": "hist_gradient_boosting", "pooled": "hist_gradient_boosting_pooled", "rf": "random_forest"}
WINDOWS = {"00-06": (0, 6), "06-12": (6, 12), "12-18": (12, 18), "18-24": (18, 24)}
BUCKETS = [("<30", 0, 30), ("30-60", 30, 60), ("60-120", 60, 120), (">=120", 120, 1e9)]


def _gain(base: float, other: float) -> float:
    return float((base - other) / base * 100.0) if base > 0 else float("nan")


def _clean(o):
    """JSON-safe: numpy -> python, NaN/inf -> None."""
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if (math.isnan(f) or math.isinf(f)) else f
    if isinstance(o, np.ndarray):
        return _clean(o.tolist())
    if isinstance(o, (np.bool_,)):
        return bool(o)
    return o


def _atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


# ============================================================================== analysis
def _metrics_full(y, p) -> dict:
    y, p = y.astype(np.float64), p.astype(np.float64)
    sse = float(np.sum((y - p) ** 2))
    sst = float(np.sum((y - y.mean()) ** 2))
    return {"mae": round(float(np.mean(np.abs(y - p))), 4), "rmse": round(float(np.sqrt(sse / len(y))), 4),
            "r2": round(1 - sse / sst, 4) if sst > 0 else None, "n": int(len(y))}


def analyse_and_write(R, cfg, tab, sp, te_i, va_i, P, val_tbl, search, fam, cand_key, folds, holdout, okc, okw, audit, fp, fstats, leak,
                      station_meta, hold_names) -> dict:
    G = cfg.gates
    cand = NAMES[cand_key]
    models = ["persistence", "seasonal_persistence"] + [NAMES[k] for k in fam]
    th_te = tab.th[te_i]
    st_te = tab.station_code[te_i]
    S_NAMES = tab.station_names

    # ---------------- test metrics on identical rows (rows where target, origin value and seasonal baseline all exist)
    test, test_wide = {}, {}
    for m in models:
        test[m], test_wide[m] = {}, {}
        for j, h in enumerate(LEADS):
            k = okc[te_i, j]
            test[m][str(h)] = _metrics_full(tab.Y[te_i[k], j], P[m][k, j])
            kw = okw[te_i, j]
            if m != "seasonal_persistence":
                pm = P[m][kw, j] if m != "persistence" else tab.X[te_i[kw], 0]
                # wide rows: model predictions exist for every test row; seasonal needs its own row subset
                test_wide[m][str(h)] = _metrics_full(tab.Y[te_i[kw], j], pm)

    def pooled(mname):
        n = sum(test[mname][str(h)]["n"] for h in LEADS)
        mae = sum(test[mname][str(h)]["mae"] * test[mname][str(h)]["n"] for h in LEADS) / n
        mse = sum(test[mname][str(h)]["rmse"] ** 2 * test[mname][str(h)]["n"] for h in LEADS) / n
        return {"mae": round(mae, 4), "rmse": round(math.sqrt(mse), 4), "n": int(n)}
    pooled_test = {m: pooled(m) for m in models}
    gain_pooled = {m: round(_gain(pooled_test["persistence"]["mae"], pooled_test[m]["mae"]), 2) for m in models}
    gain_pooled_rmse = {m: round(_gain(pooled_test["persistence"]["rmse"], pooled_test[m]["rmse"]), 2) for m in models}
    gain_h = {m: {str(h): round(_gain(test["persistence"][str(h)]["mae"], test[m][str(h)]["mae"]), 2) for h in LEADS} for m in models}
    gain_h_rmse = {m: {str(h): round(_gain(test["persistence"][str(h)]["rmse"], test[m][str(h)]["rmse"]), 2) for h in LEADS} for m in models}

    # ---------------- paired day-block bootstrap of the MAE gain vs persistence
    rng = np.random.default_rng(cfg.seed)
    day = (th_te // 24)
    boot = {}
    for m in [x for x in models if x != "persistence"]:
        boot[m] = {}
        for j, h in enumerate(LEADS):
            k = okc[te_i, j]
            y = tab.Y[te_i[k], j].astype(np.float64)
            g = np.abs(y - P["persistence"][k, j]) - np.abs(y - P[m][k, j])
            d = day[k] - day[k].min()
            sums, cnts = np.bincount(d, weights=g), np.bincount(d)
            D = len(sums)
            ix = rng.integers(0, D, size=(cfg.n_boot, D))
            est = sums[ix].sum(1) / np.maximum(cnts[ix].sum(1), 1)
            boot[m][str(h)] = {"mean_gain": round(float(g.mean()), 4), "ci95_low": round(float(np.percentile(est, 2.5)), 4),
                               "ci95_high": round(float(np.percentile(est, 97.5)), 4), "n_day_blocks": int(D)}

    # ---------------- per-station (candidate vs persistence)
    station_rows = []
    for c in range(len(S_NAMES)):
        row = {"station_id": S_NAMES[c], **{k: v for k, v in station_meta.get(S_NAMES[c], {}).items() if k != "station_name"},
               "station_name": station_meta.get(S_NAMES[c], {}).get("station_name")}
        sel = st_te == c
        for j, h in enumerate(LEADS):
            k = sel & okc[te_i, j]
            n = int(k.sum())
            row[f"n_h{h}"] = n
            if n:
                y = tab.Y[te_i[k], j].astype(np.float64)
                mc = float(np.mean(np.abs(y - P[cand][k, j])))
                mp = float(np.mean(np.abs(y - P["persistence"][k, j])))
                row[f"mae_model_h{h}"], row[f"mae_persistence_h{h}"], row[f"gain_pct_h{h}"] = round(mc, 3), round(mp, 3), round(_gain(mp, mc), 2)
            else:
                row[f"mae_model_h{h}"] = row[f"mae_persistence_h{h}"] = row[f"gain_pct_h{h}"] = None
        station_rows.append(row)
    st_df = pd.DataFrame(station_rows)
    station_worse = {}
    for h in LEADS:
        el = st_df[st_df[f"n_h{h}"] >= G["min_station_rows_for_gate"]]
        worse = el[el[f"gain_pct_h{h}"] < 0]
        station_worse[str(h)] = {"eligible_stations": int(len(el)), "worse_than_persistence": int(len(worse)),
                                 "worse_fraction": round(len(worse) / max(len(el), 1), 4), "worse_station_ids": worse["station_id"].tolist()}

    # ---------------- time-of-day windows and PM2.5 level buckets (candidate vs persistence)
    hour_ist = (th_te % 24)
    windows = {}
    for w, (a, b) in WINDOWS.items():
        windows[w] = {}
        for j, h in enumerate(LEADS):
            k = okc[te_i, j] & (hour_ist >= a) & (hour_ist < b)
            y = tab.Y[te_i[k], j].astype(np.float64)
            mc, mp = float(np.mean(np.abs(y - P[cand][k, j]))), float(np.mean(np.abs(y - P["persistence"][k, j])))
            windows[w][str(h)] = {"mae_model": round(mc, 3), "mae_persistence": round(mp, 3), "gain_pct": round(_gain(mp, mc), 2), "n": int(k.sum())}
    buckets = {}
    x0 = tab.X[te_i, 0]
    for nme, lo, hi in BUCKETS:
        buckets[nme] = {}
        for j, h in enumerate(LEADS):
            k = okc[te_i, j] & (x0 >= lo) & (x0 < hi)  # bucket by CURRENT PM2.5 (known at origin)
            if k.sum() == 0:
                continue
            y = tab.Y[te_i[k], j].astype(np.float64)
            mc, mp = float(np.mean(np.abs(y - P[cand][k, j]))), float(np.mean(np.abs(y - P["persistence"][k, j])))
            buckets[nme][str(h)] = {"mae_model": round(mc, 3), "mae_persistence": round(mp, 3), "gain_pct": round(_gain(mp, mc), 2), "n": int(k.sum())}

    # ---------------- rolling-origin summary for candidate
    wins = {}
    for h in LEADS:
        w = [f["metrics_by_horizon"][cand][str(h)]["mae"] < f["metrics_by_horizon"]["persistence"][str(h)]["mae"] for f in folds]
        wins[str(h)] = {"wins": int(sum(w)), "folds": len(w), "fraction": round(sum(w) / len(w), 3)}
    roll_gain = {str(h): [round(_gain(f["metrics_by_horizon"]["persistence"][str(h)]["mae"], f["metrics_by_horizon"][cand][str(h)]["mae"]), 2) for f in folds] for h in LEADS}

    # ---------------- gates (pre-registered; only the validation-selected candidate is eligible)
    cv = fam[cand_key]["per_h"]
    vp = val_tbl["persistence"]["per_h"]
    vs = val_tbl["seasonal_persistence"]["per_h"]
    val_gain = {str(h): round(_gain(vp[h]["mae"], cv[h]["mae"]), 2) for h in LEADS}
    val_gain_rmse = {str(h): round(_gain(vp[h]["rmse"], cv[h]["rmse"]), 2) for h in LEADS}
    crit: dict[str, dict] = {}

    def add(name, passed, detail):
        crit[name] = {"passed": bool(passed), "detail": detail}
    add("validation_mae_gain_each_horizon", all(v >= G["min_val_mae_gain_pct_each_horizon"] for v in val_gain.values()),
        f">= {G['min_val_mae_gain_pct_each_horizon']}% at every horizon; observed {val_gain}")
    add("validation_rmse_not_worse_each_horizon", all(v >= 0 for v in val_gain_rmse.values()), f"observed {val_gain_rmse}")
    add("test_mae_gain_pooled", gain_pooled[cand] >= G["min_test_mae_gain_pct_pooled"],
        f">= {G['min_test_mae_gain_pct_pooled']}% pooled over horizons; observed {gain_pooled[cand]}%")
    add("test_mae_gain_each_horizon", all(v >= G["min_test_mae_gain_pct_each_horizon"] for v in gain_h[cand].values()),
        f">= {G['min_test_mae_gain_pct_each_horizon']}% at every horizon; observed {gain_h[cand]}")
    add("test_rmse_not_worse_each_horizon", all(v >= G["min_test_rmse_gain_pct_each_horizon"] for v in gain_h_rmse[cand].values()), f"observed {gain_h_rmse[cand]}")
    add("bootstrap_ci_excludes_zero_each_horizon", all(boot[cand][str(h)]["ci95_low"] > G["bootstrap_ci95_low_must_exceed"] for h in LEADS),
        "95% day-block bootstrap CI lower bound of MAE gain > 0; observed " + str({h: boot[cand][h]["ci95_low"] for h in boot[cand]}))
    wins_txt = {h: "%d/%d" % (w["wins"], w["folds"]) for h, w in wins.items()}
    add("rolling_origin_fold_wins_each_horizon", all(wins[str(h)]["fraction"] >= G["min_rolling_fold_win_fraction_each_horizon"] for h in LEADS),
        "candidate beats persistence in >= %d%% of %d folds at every horizon; observed %s" % (int(G["min_rolling_fold_win_fraction_each_horizon"] * 100), len(folds), wins_txt))
    add("stations_not_worse_than_persistence", all(v["worse_fraction"] <= G["max_station_worse_fraction_each_horizon"] for v in station_worse.values()),
        "<= %d%% of stations worse at every horizon; observed %s" % (int(G["max_station_worse_fraction_each_horizon"] * 100), {h: v["worse_fraction"] for h, v in station_worse.items()}))
    add("time_windows_not_degraded", (not G["time_windows_must_not_degrade"]) or all(v["gain_pct"] >= 0 for w in windows.values() for v in w.values()),
        "no IST time-of-day window (00-06, 06-12, 12-18, 18-24) is worse than persistence at any horizon; worst window gain " +
        str(min(v["gain_pct"] for w in windows.values() for v in w.values())) + "%")
    add("beats_seasonal_persistence_each_horizon", (not G["must_beat_seasonal_persistence_each_horizon"]) or
        all(test[cand][str(h)]["mae"] < test["seasonal_persistence"][str(h)]["mae"] for h in LEADS), "MAE below 24h seasonal persistence at every horizon")
    failed = [k for k, v in crit.items() if not v["passed"]]
    promoted = not failed
    rationale = []
    if promoted:
        rationale.append(f"{cand} passed all {len(crit)} pre-registered gates (validation, one-shot test, bootstrap, rolling-origin, per-station, time-of-day, seasonal baseline).")
    else:
        rationale.append(f"{cand} was the best candidate on validation but failed {len(failed)} gate(s): {', '.join(failed)}. Model saved as EXPERIMENTAL; provider forecast / deterministic fallback stays in production.")
    rationale.append("Only the candidate selected on validation is eligible; test data were used once and never for selection.")
    rationale.append("Evaluation is for KNOWN stations over FUTURE time. The station-held-out diagnostic is informational.")

    hold_gain = holdout["mae_gain_vs_persistence_pct"]
    decision = {"promoted": promoted, "promoted_model": cand if promoted else None,
                "production_option": "trained_model" if promoted else "provider_forecast", "candidate": cand, "criteria_thresholds": G,
                "criteria": crit, "failed_criteria": failed, "rationale": rationale,
                "summary": {"pooled_test_mae_gain_pct": gain_pooled[cand], "test_mae_gain_pct_by_horizon": gain_h[cand],
                            "pooled_test_rmse_gain_pct": gain_pooled_rmse[cand]}}

    # ---------------- chart series: best-covered station, last 21 days of the test block
    cnt = np.bincount(st_te, minlength=len(S_NAMES))
    cs = int(np.argmax(cnt))
    sel = np.flatnonzero(st_te == cs)
    last = th_te[sel].max()
    sel = sel[th_te[sel] >= last - 21 * 24]
    chart = {"station_id": S_NAMES[cs], "station_name": station_meta.get(S_NAMES[cs], {}).get("station_name"), "series": {}}
    chart_models = ["persistence", "seasonal_persistence", "ridge"] + ([cand] if cand != "ridge" else [])
    for j in (0, 5):
        kk = sel[okc[te_i[sel], j]]
        tt = [str(hour_index_to_ts(int(t) + LEADS[j])) for t in th_te[kk]]
        chart["series"][str(LEADS[j])] = {"target_time": tt, "actual": [round(float(v), 2) for v in tab.Y[te_i[kk], j]],
                                          **{m: [round(float(v), 2) for v in P[m][kk, j]] for m in chart_models}}

    # ---------------- assemble
    val_models = {"persistence": {str(h): vp[h] for h in LEADS}, "seasonal_persistence": {str(h): vs[h] for h in LEADS}}
    search_out = [{"model": s["model"], "label": s["label"], "config": s["config"], "mean_val_mae": s["mean_val_mae"],
                   "val_mae_by_horizon": {str(h): s["per_h"][h]["mae"] for h in LEADS}, "val_rmse_by_horizon": {str(h): s["per_h"][h]["rmse"] for h in LEADS},
                   "fit_seconds": s["fit_seconds"]} for s in search]
    for k, s in fam.items():
        val_models[NAMES[k]] = {str(h): s["per_h"][h] for h in LEADS}

    result = {
        "meta": {"title": "Hawa Mode - real CPCB PM2.5 forecaster", "model_version": "cpcb-pm25-v1.0", "data_kind": "observed_cpcb",
                 "source": "XKDR India Air Quality Database / CPCB CAAQM (CC BY 4.0; attribute XKDR Forum and CPCB CAAQM)",
                 "target_definition": "pm2_5_ug_m3 observed at origin + h hours (CPCB CAAQM station observations; not roadside measurements)", "units": "ug/m3",
                 "horizons_h": list(LEADS), "features": list(tab.feature_names), "weather": "unavailable in CPCB extract; excluded, not fabricated",
                 "quick_smoke_run": cfg.quick, "dataset_fingerprint": fp, "skipped_models": ({} if cfg.include_random_forest else {"random_forest": "disabled by configuration"}),
                 "seasonal_persistence_rule": "y_hat(t+h) = pm25(t+h-24); uses only observations at or before the origin (h <= 6)",
                 "protocol": ["chronological 60/20/20 split by origin hour with a 6h purge gap", "fixed small hyper-parameter grid scored once on validation",
                              "one-shot test: refit on train+validation, single pass over the untouched test block", "5 expanding-window rolling-origin folds across the test period, retrained per fold",
                              "paired day-block bootstrap vs persistence", "station-held-out diagnostic", "pre-registered promotion gates"]},
        "data_audit": {k: v for k, v in audit.items() if k != "per_station"} | {"feature_build": fstats, "leakage_checks": leak},
        "split": sp.to_dict(),
        "validation": {"baselines_and_winners_by_horizon": val_models, "search": search_out},
        "test": test, "test_wide_rows_target_and_origin_only": test_wide, "test_pooled": pooled_test,
        "test_mae_gain_vs_persistence_pct": {"pooled": gain_pooled, "by_horizon": gain_h},
        "test_rmse_gain_vs_persistence_pct": {"pooled": gain_pooled_rmse, "by_horizon": gain_h_rmse},
        "bootstrap_mae_gain_vs_persistence": boot,
        "rolling_origin": {"protocol": "expanding window; each fold retrained on every row whose labels end before the fold starts; folds partition the test period",
                           "folds": folds, "candidate_wins_vs_persistence": wins, "candidate_mae_gain_pct_by_fold": roll_gain},
        "per_station_candidate_vs_persistence": station_rows, "station_worse_than_persistence": station_worse,
        "time_of_day_windows": windows, "by_current_pm25_level": buckets,
        "station_held_out_diagnostic": holdout, "pooled_vs_per_horizon": {
            "val_mae_pooled": {str(h): fam["pooled"]["per_h"][h]["mae"] for h in LEADS}, "val_mae_per_horizon": {str(h): fam["hgb"]["per_h"][h]["mae"] for h in LEADS},
            "test_mae_pooled": {str(h): test[NAMES["pooled"]][str(h)]["mae"] for h in LEADS}, "test_mae_per_horizon": {str(h): test[NAMES["hgb"]][str(h)]["mae"] for h in LEADS}},
        "decision": decision, "chart_series_example": chart, "models_evaluated": models,
    }
    # arrays for figures (not serialised)
    result["_ctx"] = {"chart": chart, "chart_models": chart_models, "P": P, "te_i": te_i, "tab": tab, "okc": okc, "station_df": st_df, "cand": cand,
                      "models": models, "legacy_models": ["persistence", "seasonal_persistence", "ridge"] + ([cand] if cand != "ridge" else [])}
    R.log(f"  candidate {cand}: pooled test MAE gain {gain_pooled[cand]}% | per horizon " + ", ".join(f"+{h}h {gain_h[cand][str(h)]}%" for h in LEADS))
    R.log(f"  gates: {len(crit) - len(failed)}/{len(crit)} passed" + (f"; FAILED: {failed}" if failed else ""))
    return result


# ============================================================================== figures / tables / markdown
def finalize_reports(R, cfg, result: dict) -> dict:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from backend.intelligence.plotting import AMBER, MUTED, MODEL_COLORS, apply_theme, watermark
    apply_theme()

    ctx = result.pop("_ctx")
    tab, P, te_i, cand, models = ctx["tab"], ctx["P"], ctx["te_i"], ctx["cand"], ctx["models"]
    rd = cfg.reports_dir
    ev, fg = rd / "model_evaluation", rd / "figures"
    ev.mkdir(parents=True, exist_ok=True)
    fg.mkdir(parents=True, exist_ok=True)
    WM = "CPCB CAAQM observations (XKDR, CC BY 4.0) - station readings, not roadside measurements" + (" - QUICK SMOKE RUN" if cfg.quick else "")
    col = lambda m: MODEL_COLORS.get(m, MUTED)  # noqa: E731
    out: dict[str, str] = {}
    T = result["test"]

    # ----- tables (CSV)
    rows = []
    for m in models:
        for h in LEADS:
            r = T[m][str(h)]
            rows.append({"model": m, "horizon_h": h, "test_mae": r["mae"], "test_rmse": r["rmse"], "test_r2": r["r2"], "n": r["n"],
                         "mae_gain_vs_persistence_pct": result["test_mae_gain_vs_persistence_pct"]["by_horizon"][m][str(h)],
                         "rmse_gain_vs_persistence_pct": result["test_rmse_gain_vs_persistence_pct"]["by_horizon"][m][str(h)]})
    p1 = ev / "real_cpcb_mae_rmse_by_horizon.csv"
    pd.DataFrame(rows).to_csv(p1, index=False)
    out["table_mae_rmse_by_horizon"] = str(p1)
    p2 = ev / "real_cpcb_validation_search.csv"
    pd.DataFrame([{"model": s["model"], "label": s["label"], "mean_val_mae": s["mean_val_mae"], "fit_seconds": s["fit_seconds"],
                   **{f"val_mae_h{h}": s["val_mae_by_horizon"][str(h)] for h in LEADS}} for s in result["validation"]["search"]]).to_csv(p2, index=False)
    out["table_validation_search"] = str(p2)
    p3 = ev / "real_cpcb_rolling_origin.csv"
    rr = []
    for f in result["rolling_origin"]["folds"]:
        for m, mh in f["metrics_by_horizon"].items():
            for h in LEADS:
                rr.append({"fold": f["fold"], "eval_start": f["eval_start"], "eval_end": f["eval_end"], "model": m, "horizon_h": h, "mae": mh[str(h)]["mae"],
                           "rmse": mh[str(h)]["rmse"], "n": mh[str(h)]["n"]})
    pd.DataFrame(rr).to_csv(p3, index=False)
    out["table_rolling_origin"] = str(p3)
    p4 = ev / "real_cpcb_station_metrics.csv"
    ctx["station_df"].to_csv(p4, index=False)
    out["table_station_metrics"] = str(p4)

    # ----- figures
    def save(fig, name):
        watermark(fig, WM)
        fig.tight_layout(rect=(0, 0.025, 1, 1))
        p = fg / f"{name}.png"
        fig.savefig(p, dpi=140)
        plt.close(fig)
        out[name] = str(p)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4))
    pt = result["test_pooled"]
    for ax, key, ttl in zip(axes, ("mae", "rmse"), ("Test MAE, all horizons pooled (ug/m3)", "Test RMSE, all horizons pooled (ug/m3)")):
        bars = ax.bar(range(len(models)), [pt[m][key] for m in models], color=[col(m) for m in models])
        ax.set_xticks(range(len(models)), [m.replace("_", "\n") for m in models], fontsize=7.5)
        ax.bar_label(bars, fmt="%.2f", fontsize=8, color="#d7e2f0")
        ax.set_title(ttl)
    fig.suptitle("Model comparison vs persistence on the untouched test block (lower is better)")
    save(fig, "forecast_model_comparison")

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    for m in models:
        axes[0].plot(LEADS, [T[m][str(h)]["mae"] for h in LEADS], marker="o", color=col(m), label=m, lw=2.4 if m == cand else 1.3)
        axes[1].plot(LEADS, [T[m][str(h)]["rmse"] for h in LEADS], marker="o", color=col(m), label=m, lw=2.4 if m == cand else 1.3)
    axes[0].set_title("Test MAE by forecast horizon")
    axes[1].set_title("Test RMSE by forecast horizon")
    for ax in axes:
        ax.set_xlabel("horizon (hours ahead)")
        ax.set_ylabel("ug/m3")
    axes[0].legend(fontsize=7.5)
    save(fig, "forecast_mae_by_lead")

    fig, ax = plt.subplots(figsize=(10, 4.2))
    cm = [m for m in models if m not in ("persistence",)]
    w = 0.8 / len(cm)
    for i, m in enumerate(cm):
        ax.bar(np.arange(6) + i * w, [result["test_mae_gain_vs_persistence_pct"]["by_horizon"][m][str(h)] for h in LEADS], w, color=col(m), label=m)
    ax.axhline(0, color="#d7e2f0", lw=0.8)
    ax.set_xticks(np.arange(6) + 0.4 - w / 2, [f"+{h}h" for h in LEADS])
    ax.set_ylabel("MAE improvement over persistence (%)")
    ax.set_title("Improvement over persistence by horizon (test block; above zero = better)")
    ax.legend(fontsize=7.5)
    save(fig, "forecast_improvement_by_horizon")

    ch = ctx["chart"]
    for h in ("1", "6"):
        s = ch["series"][h]
        fig, ax = plt.subplots(figsize=(11, 4.2))
        t = pd.to_datetime([x[:19] for x in s["target_time"]])
        ax.plot(t, s["actual"], color="#ffffff", lw=1.5, label="CPCB observed PM2.5")
        for m in ctx["chart_models"]:
            if m == "seasonal_persistence":
                continue
            ax.plot(t, s[m], lw=1.1, alpha=0.9, color=col(m), label=m)
        ax.set_title(f"Actual vs predicted PM2.5, +{h} h - station {ch['station_id']} ({ch['station_name']}), last 21 days of test block")
        ax.set_ylabel("PM2.5 (ug/m3)")
        ax.legend(ncol=4, fontsize=8)
        save(fig, f"forecast_actual_vs_predicted_lead{h}h")

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.8))
    for ax, j in zip(axes, (0, 5)):
        k = ctx["okc"][te_i, j]
        yv, pv = tab.Y[te_i[k], j], P[cand][k, j]
        lim = float(np.percentile(yv, 99.5))
        hb = ax.hexbin(yv, pv, gridsize=60, extent=(0, lim, 0, lim), bins="log", cmap="viridis", mincnt=1)
        ax.plot([0, lim], [0, lim], color=AMBER, lw=1)
        ax.set_xlabel("observed PM2.5 (ug/m3)")
        ax.set_ylabel(f"predicted +{LEADS[j]}h (ug/m3)")
        ax.set_title(f"{cand}: +{LEADS[j]}h, test R2 = {T[cand][str(LEADS[j])]['r2']}")
    save(fig, "forecast_scatter_actual_vs_predicted")

    folds = result["rolling_origin"]["folds"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    names_f = list(folds[0]["metrics_by_horizon"])
    for m in names_f:
        axes[0].plot(range(1, len(folds) + 1), [np.mean([f["metrics_by_horizon"][m][str(h)]["mae"] for h in LEADS]) for f in folds], marker="o", color=col(m), label=m)
    axes[0].set_xticks(range(1, len(folds) + 1), [f["eval_start"][:7] for f in folds], fontsize=8)
    axes[0].set_title("Rolling-origin MAE per fold (mean of +1..+6h)")
    axes[0].set_ylabel("ug/m3")
    axes[0].legend(fontsize=7.5)
    gm = np.array([result["rolling_origin"]["candidate_mae_gain_pct_by_fold"][str(h)] for h in LEADS])
    im = axes[1].imshow(gm, aspect="auto", cmap="RdYlGn", vmin=-10, vmax=max(10, float(np.nanmax(gm))))
    axes[1].set_xticks(range(len(folds)), [f"F{f['fold']}" for f in folds])
    axes[1].set_yticks(range(6), [f"+{h}h" for h in LEADS])
    for (a, b), v in np.ndenumerate(gm):
        axes[1].text(b, a, f"{v:.1f}", ha="center", va="center", fontsize=8, color="black")
    axes[1].set_title(f"{cand}: MAE gain vs persistence per fold (%)")
    axes[1].grid(False)
    save(fig, "forecast_rolling_origin_mae")

    sd = ctx["station_df"].dropna(subset=["gain_pct_h3"]).sort_values("gain_pct_h3")
    fig, ax = plt.subplots(figsize=(9, 7))
    ax.barh(sd["station_id"], sd["gain_pct_h3"], color=[("#f0647a" if v < 0 else "#2ee6a6") for v in sd["gain_pct_h3"]])
    ax.axvline(0, color="#d7e2f0", lw=0.8)
    ax.set_xlabel("MAE improvement over persistence at +3h (%)")
    ax.set_title(f"Per-station improvement, {cand} (test block)")
    save(fig, "forecast_station_gain_h3")

    # ----- JSON (rich + legacy-compatible)
    result["outputs_figures"] = {k: v for k, v in out.items() if not k.startswith("table_")}
    rich = _clean(result)
    p_rich = ev / "real_cpcb_evaluation.json"
    _atomic_text(p_rich, json.dumps(rich, indent=2, allow_nan=False))
    out["json_real_cpcb_evaluation"] = str(p_rich)

    legacy = _legacy_view(result, ctx)
    p_leg = ev / "model_evaluation.json"
    _atomic_text(p_leg, json.dumps(_clean(legacy), indent=2, allow_nan=False))
    out["json_model_evaluation_legacy_schema"] = str(p_leg)

    md = _markdown(result)
    p_md = ev / "real_cpcb_model_evaluation_report.md"
    _atomic_text(p_md, md)
    out["markdown_report"] = str(p_md)
    _atomic_text(ev / "model_evaluation_report.md", md)  # legacy filename consumed by docs/README
    return out


def _legacy_view(r: dict, ctx: dict) -> dict:
    """Same schema as the original model_evaluation.json so /forecast/report and the dashboard keep working."""
    cand = ctx["cand"]
    lm = ctx["legacy_models"]
    T = r["test"]
    models = {}
    for m in lm:
        pooled = r["test_pooled"][m]
        models[m] = {"config": {"name": m}, "test": {"mae_ug_m3": pooled["mae"], "rmse_ug_m3": pooled["rmse"], "n": pooled["n"]},
                     "test_per_lead": {str(h): {"mae_ug_m3": T[m][str(h)]["mae"], "rmse_ug_m3": T[m][str(h)]["rmse"], "n": T[m][str(h)]["n"]} for h in LEADS},
                     "improvement_vs_persistence_mae_pct": r["test_mae_gain_vs_persistence_pct"]["pooled"][m],
                     "improvement_vs_persistence_rmse_pct": r["test_rmse_gain_vs_persistence_pct"]["pooled"][m]}
    folds = [{"eval_start": f["eval_start"], "eval_end": f["eval_end"],
              "metrics": {m: {"mae_ug_m3": float(np.mean([f["metrics_by_horizon"][m][str(h)]["mae"] for h in LEADS]))} for m in lm}} for f in r["rolling_origin"]["folds"]]
    cands = {}
    for m in r["models_evaluated"]:
        if m in ("persistence", "seasonal_persistence"):
            continue
        if m == cand:
            cands[m] = {"passes": r["decision"]["promoted"], "failed_criteria": r["decision"]["failed_criteria"]}
        else:
            cands[m] = {"passes": False, "failed_criteria": ["not the validation-selected candidate (reported for information only)"]}
    d = r["decision"]
    return {"meta": {**{k: r["meta"][k] for k in ("title", "data_kind", "source", "target_definition", "units", "features", "skipped_models")},
                     "config": {"leads": list(LEADS), "n_folds": len(folds), "gates": d["criteria_thresholds"]}},
            "data_audit": r["data_audit"], "split": r["split"], "models": models,
            "rolling_origin": {"protocol": r["rolling_origin"]["protocol"], "folds": folds},
            "bootstrap_mae_gain_vs_persistence": {m: {"mean_mae_gain_ug_m3": float(np.mean([r["bootstrap_mae_gain_vs_persistence"][m][str(h)]["mean_gain"] for h in LEADS])),
                                                      "ci95_low": float(min(r["bootstrap_mae_gain_vs_persistence"][m][str(h)]["ci95_low"] for h in LEADS)),
                                                      "ci95_high": float(max(r["bootstrap_mae_gain_vs_persistence"][m][str(h)]["ci95_high"] for h in LEADS))} for m in lm if m in r["bootstrap_mae_gain_vs_persistence"]},
            "decision": {"promoted_model": d["promoted_model"], "production_option": d["production_option"], "criteria": d["criteria_thresholds"],
                         "candidates": cands, "rationale": d["rationale"]},
            "chart_series": {h: {"target_time": s["target_time"], "actual": s["actual"], **{m: s[m] for m in lm}} for h, s in r["chart_series_example"]["series"].items()},
            "see_also": "reports/model_evaluation/real_cpcb_evaluation.json holds the full real-CPCB evaluation"}


def _md_table(header: list[str], rows: list[list]) -> list[str]:
    return ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"] + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]


def _markdown(r: dict) -> str:
    d, T, meta = r["decision"], r["test"], r["meta"]
    cand = d["candidate"]
    L: list[str] = [f"# Hawa Mode - real CPCB PM2.5 forecaster: model evaluation report", ""]
    if meta["quick_smoke_run"]:
        L += ["> **QUICK SMOKE RUN** - strided rows, tiny models. Not a production result.", ""]
    L += [f"> **Observed CPCB data.** Values are CAAQM monitoring-station readings as published (XKDR India Air Quality Database, CC BY 4.0 - attribute XKDR Forum and CPCB CAAQM); they may be preliminary/unvalidated. "
          "This is a chronological backtest at monitoring stations, **not** validation of roadside or route-level exposure. Weather columns are empty in this extract and were not fabricated.", ""]
    L += ["## Decision", "", f"- Best model selected on validation: **`{cand}`**",
          f"- Production promotion: **{'PASSED - promoted' if d['promoted'] else 'NOT PASSED - experimental only; provider forecast / deterministic fallback remains in production'}**"]
    L += [f"- {x}" for x in d["rationale"]]
    L += ["", "### Pre-registered gates (candidate only)", ""]
    L += _md_table(["gate", "result", "detail"], [[k, "PASS" if v["passed"] else "FAIL", v["detail"]] for k, v in d["criteria"].items()])
    L += ["", "## Test block: MAE / RMSE by horizon (ug/m3)", "",
          "Identical rows for every model (origin value, target and 24h-seasonal baseline all observed). Lower is better.", ""]
    ms = r["models_evaluated"]
    L += _md_table(["horizon"] + [f"{m} MAE / RMSE" for m in ms],
                   [[f"+{h}h"] + [f"{T[m][str(h)]['mae']:.2f} / {T[m][str(h)]['rmse']:.2f}" for m in ms] for h in LEADS] +
                   [["pooled"] + [f"{r['test_pooled'][m]['mae']:.2f} / {r['test_pooled'][m]['rmse']:.2f}" for m in ms]])
    L += ["", "### MAE improvement over persistence (%, test)", ""]
    g = r["test_mae_gain_vs_persistence_pct"]
    L += _md_table(["horizon"] + ms[1:], [[f"+{h}h"] + [g["by_horizon"][m][str(h)] for m in ms[1:]] for h in LEADS] + [["pooled"] + [g["pooled"][m] for m in ms[1:]]])
    L += ["", f"### R2 (test) for `{cand}` vs persistence", ""]
    L += _md_table(["horizon", cand, "persistence"], [[f"+{h}h", T[cand][str(h)]["r2"], T["persistence"][str(h)]["r2"]] for h in LEADS])
    L += ["", "### Bootstrap (paired day-block) MAE gain vs persistence, ug/m3", ""]
    b = r["bootstrap_mae_gain_vs_persistence"][cand]
    L += _md_table(["horizon", "mean gain", "95% CI"], [[f"+{h}h", b[str(h)]["mean_gain"], f"[{b[str(h)]['ci95_low']}, {b[str(h)]['ci95_high']}]"] for h in LEADS])
    L += ["", "## Validation search (bounded grid; train -> validation)", ""]
    L += _md_table(["model", "config", "mean val MAE"] + [f"+{h}h" for h in LEADS],
                   [[s["label"], json.dumps(s["config"]), s["mean_val_mae"]] + [s["val_mae_by_horizon"][str(h)] for h in LEADS] for s in r["validation"]["search"]])
    pv = r["pooled_vs_per_horizon"]
    L += ["", "### One pooled multi-horizon model vs separate per-horizon models (HistGradientBoosting)", ""]
    L += _md_table(["horizon", "val pooled", "val per-horizon", "test pooled", "test per-horizon"],
                   [[f"+{h}h", pv["val_mae_pooled"][str(h)], pv["val_mae_per_horizon"][str(h)], pv["test_mae_pooled"][str(h)], pv["test_mae_per_horizon"][str(h)]] for h in LEADS])
    L += ["", "## Rolling-origin evaluation (retrained per fold)", "", r["rolling_origin"]["protocol"] + ".", ""]
    ro = r["rolling_origin"]
    L += _md_table(["fold", "period", "train rows"] + [f"{cand} gain +{h}h (%)" for h in LEADS],
                   [[f["fold"], f"{f['eval_start'][:10]} to {f['eval_end'][:10]}", f["n_train_rows"]] + [ro["candidate_mae_gain_pct_by_fold"][str(h)][i] for h in LEADS] for i, f in enumerate(ro["folds"])])
    L += ["", "Fold wins vs persistence: " + ", ".join(f"+{h}h {v['wins']}/{v['folds']}" for h, v in ro["candidate_wins_vs_persistence"].items()), ""]
    L += ["## Station diagnostics", ""]
    sw = r["station_worse_than_persistence"]
    L += _md_table(["horizon", "eligible stations", "worse than persistence", "stations"], [[f"+{h}h", v["eligible_stations"], v["worse_than_persistence"], ", ".join(v["worse_station_ids"]) or "-"] for h, v in sw.items()])
    L += ["", "Per-station MAE at every horizon is in `real_cpcb_station_metrics.csv`.", "", "### Time-of-day windows (IST, by forecast origin): MAE gain vs persistence (%)", ""]
    L += _md_table(["window"] + [f"+{h}h" for h in LEADS], [[w] + [v[str(h)]["gain_pct"] for h in LEADS] for w, v in r["time_of_day_windows"].items()])
    L += ["", "### By current PM2.5 level (known at origin): MAE gain vs persistence (%)", ""]
    L += _md_table(["current PM2.5 (ug/m3)"] + [f"+{h}h" for h in LEADS], [[k] + [v.get(str(h), {}).get("gain_pct", "-") for h in LEADS] for k, v in r["by_current_pm25_level"].items()])
    ho = r["station_held_out_diagnostic"]
    L += ["", "## Station-held-out diagnostic (transfer to unseen monitoring stations)", "",
          f"Held-out stations: {', '.join(ho['stations'])}. Model: {ho['model']}. Informational - production use is known stations over future time.", ""]
    L += _md_table(["horizon", "unseen-station MAE", "persistence MAE", "gain (%)", "candidate MAE (stations seen in training)"],
                   [[f"+{h}h", ho["unseen_station_model"][str(h)]["mae"], ho["persistence"][str(h)]["mae"], ho["mae_gain_vs_persistence_pct"][str(h)],
                     ho["selected_candidate_on_same_rows_stations_seen_in_training"][str(h)]["mae"]] for h in LEADS])
    a = r["data_audit"]
    L += ["", "## Data audit", "", f"- Rows: {a['rows']:,}; stations: {a['stations']}; period {a['timestamp_min_local']} to {a['timestamp_max_local']} (IST)",
          f"- Duplicate station-time rows: {a['duplicate_station_time_rows']}; missing PM2.5: {a['missing_pm25_rows']}; negative: {a['negative_pm25_rows']}; zero: {a['zero_pm25_rows']}",
          f"- PM2.5 min/max: {a['pm25_min']} / {a['pm25_max']} ug/m3; rows >= 500: {a['rows_ge_extreme_threshold']['n']}; rows at the 1000 ug/m3 value: {a['rows_equal_to_sensor_cap_1000']} (all kept)",
          f"- Missing hourly slots inside station ranges (left missing): {a['total_missing_hourly_slots_within_station_ranges']:,}",
          f"- Weather available: {a['weather_features_available']} - excluded", "- Exclusions: none of the observed rows were removed. Origin rows with no observed PM2.5 are not usable; target rows with no observed future value are dropped per horizon and counted.", ""]
    L += ["## Limitations", "",
          "- Forecasts are for **monitoring stations**, not for road segments. The routing/exposure layer must keep its own spatial estimate, coverage and uncertainty warnings.",
          "- The model never changes A* route rankings or bypasses the deterministic fallback.",
          "- CPCB values are as-published and may be preliminary; 1000 ug/m3 readings look like an instrument cap and were kept.",
          "- Station coverage is uneven (62-96% of hours); 11 stations start only in 2023.",
          "- No weather inputs: the dataset has none and none were fabricated.", "",
          "## Figures", ""] + [f"![{n}](../figures/{n}.png)" for n in ("forecast_model_comparison", "forecast_mae_by_lead", "forecast_improvement_by_horizon",
                                                                      "forecast_actual_vs_predicted_lead1h", "forecast_actual_vs_predicted_lead6h", "forecast_scatter_actual_vs_predicted",
                                                                      "forecast_rolling_origin_mae", "forecast_station_gain_h3")]
    return "\n".join(L) + "\n"
