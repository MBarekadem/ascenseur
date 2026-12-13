"""Graphiques Matplotlib (thème sombre) pour l'espace administrateur."""
import numpy as np
from matplotlib.figure import Figure

import config
from statistics.calculator import StatsBundle

BG, PANEL, TEXT, MUTED = "#0f1320", "#171c2b", "#e6ebf5", "#8b94a8"
CYAN, PURPLE, GREEN, AMBER, RED = "#2dd4ff", "#8b5cf6", "#34d399", "#fbbf24", "#ef4444"


def _style(ax, title: str) -> None:
    ax.set_facecolor(PANEL)
    ax.set_title(title, color=TEXT, fontsize=10, fontweight="bold", loc="left")
    ax.tick_params(colors=MUTED, labelsize=8)
    for sp in ax.spines.values():
        sp.set_color("#2a3147")
    ax.grid(axis="y", color="#232a3d", linewidth=0.6)
    ax.set_axisbelow(True)


def _empty(ax, text="Aucune donnée") -> None:
    ax.text(0.5, 0.5, text, ha="center", va="center", color=MUTED, transform=ax.transAxes, fontsize=9)


def draw_statistics(fig: Figure, s: StatsBundle) -> None:
    fig.clear()
    fig.patch.set_facecolor(BG)
    axes = fig.subplots(2, 3)
    fig.subplots_adjust(left=0.05, right=0.99, top=0.93, bottom=0.1, wspace=0.28, hspace=0.45)

    # 1) appels par statut
    ax = axes[0][0]; _style(ax, "Appels par statut")
    if s.by_status and s.total_calls:
        names, vals = list(s.by_status), list(s.by_status.values())
        bars = ax.bar(names, vals, color=[GREEN, RED, AMBER, PURPLE])
        ax.bar_label(bars, color=TEXT, fontsize=8)
    else:
        _empty(ax)

    # 2) étages les plus fréquentés
    ax = axes[0][1]; _style(ax, "Étages les plus sollicités")
    if s.floor_counts.sum() > 0:
        top = s.floor_counts.max()
        colors = [CYAN if v == top else "#3b4a6b" for v in s.floor_counts.values]
        ax.bar([config.FLOOR_LABELS[i] for i in s.floor_counts.index], s.floor_counts.values, color=colors)
    else:
        _empty(ax)

    # 3) fréquentation par heure
    ax = axes[0][2]; _style(ax, "Fréquentation par heure")
    if s.by_hour.sum() > 0:
        ax.bar(s.by_hour.index, s.by_hour.values, color=PURPLE)
        ax.set_xticks(range(0, 24, 3))
    else:
        _empty(ax)

    # 4) fréquentation par jour
    ax = axes[1][0]; _style(ax, "Fréquentation par jour")
    if s.by_weekday.sum() > 0:
        ax.bar([d[:3] for d in config.WEEKDAYS_FR], s.by_weekday.values, color=CYAN)
    else:
        _empty(ax)

    # 5) temps moyen d'attente par jour
    ax = axes[1][1]; _style(ax, "Temps moyen d'attente (s)")
    d = s.daily
    if d is not None and not d.empty and d["avg_wait"].notna().any():
        x = np.arange(len(d))
        ax.plot(x, d["avg_wait"].astype(float).values, color=AMBER, marker="o", markersize=3)
        step = max(1, len(d) // 5)
        ax.set_xticks(x[::step])
        ax.set_xticklabels([str(v)[5:] for v in d["day"].values[::step]])
    else:
        _empty(ax)

    # 6) déplacements par jour
    ax = axes[1][2]; _style(ax, "Déplacements par jour")
    if d is not None and not d.empty and d["movements"].sum() > 0:
        x = np.arange(len(d))
        ax.bar(x, d["movements"].values, color=GREEN)
        step = max(1, len(d) // 5)
        ax.set_xticks(x[::step])
        ax.set_xticklabels([str(v)[5:] for v in d["day"].values[::step]])
    else:
        _empty(ax)


def draw_probabilities(fig: Figure, prediction, floors_count=None) -> None:
    """Probabilité prédite par étage."""
    fig.clear()
    fig.patch.set_facecolor(BG)
    ax = fig.add_subplot(111)
    fig.subplots_adjust(left=0.1, right=0.98, top=0.85, bottom=0.2)
    _style(ax, "Probabilité par étage")
    if prediction is None:
        _empty(ax, "Aucune prédiction (données insuffisantes)")
        return
    vals = [prediction.probabilities.get(i, 0.0) for i in range(config.NUM_FLOORS)]
    colors = [CYAN if i == prediction.floor else "#3b4a6b" for i in range(config.NUM_FLOORS)]
    ax.bar(config.FLOOR_LABELS, vals, color=colors)
    ax.set_ylim(0, max(0.1, max(vals) * 1.2))
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
