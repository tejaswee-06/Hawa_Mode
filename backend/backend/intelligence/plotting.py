"""Shared matplotlib theme (dark navy + emerald/cyan) used by every exported chart."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

NAVY = "#0b1320"
PANEL = "#111c2e"
GRID = "#24324a"
TEXT = "#d7e2f0"
MUTED = "#8aa0bb"
EMERALD = "#2ee6a6"
CYAN = "#37c8f0"
AMBER = "#f0b441"
ROSE = "#f0647a"
VIOLET = "#9b8cf5"
MODEL_COLORS = {
    "persistence": MUTED,
    "ridge": CYAN,
    "random_forest": EMERALD,
    "gradient_boosting": AMBER,
    "seasonal_persistence": VIOLET,
    "hist_gradient_boosting": AMBER,
    "hist_gradient_boosting_pooled": ROSE,
}


def apply_theme() -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": NAVY,
            "axes.facecolor": PANEL,
            "axes.edgecolor": GRID,
            "axes.labelcolor": TEXT,
            "axes.titlecolor": TEXT,
            "axes.grid": True,
            "grid.color": GRID,
            "grid.linewidth": 0.6,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "text.color": TEXT,
            "legend.facecolor": PANEL,
            "legend.edgecolor": GRID,
            "font.size": 10,
            "axes.titlesize": 11,
            "axes.titleweight": "bold",
            "savefig.facecolor": NAVY,
        }
    )


def watermark(fig, text: str) -> None:
    """Provenance stamp on every figure (e.g. 'SYNTHETIC DATA - NOT A REAL-WORLD RESULT')."""
    fig.text(0.995, 0.005, text, ha="right", va="bottom", fontsize=7.5, color=AMBER, alpha=0.9)
