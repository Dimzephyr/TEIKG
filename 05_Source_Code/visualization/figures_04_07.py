"""Render Figures 4–7 from archived selections, panel counts and weight draws."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List

import matplotlib as mpl
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# Global strictly uniform Times New Roman typography
mpl.rcParams.update(
    {
        "font.family": "serif",
        "font.serif": ["Times New Roman", "Liberation Serif", "DejaVu Serif"],
        "mathtext.fontset": "stix",
        "axes.edgecolor": "#1E293B",
        "axes.linewidth": 0.8,
        "xtick.color": "#111827",
        "ytick.color": "#111827",
        "text.color": "#111827",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    }
)

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "03_Indicator_Selection"
OUT_FIG = None

# Unified font sizes at exact W = 6.50 in
FS_PANEL = 11.0
FS_AXIS = 9.0
FS_TICK = 8.2
FS_VAL = 7.8
FS_LEGEND = 8.0
FS_SMALL = 7.3

ECOS = ("grassland", "cropland", "river")
ECO_NAMES = ("Grassland", "Cropland", "River")
DOMAINS = ("health", "service_physical", "service_monetary")
SELECTION = ("cross_type_core", "type_specific", "monetary_value_separate")
COLS = (
    "literature_support_score_0_2",
    "regional_transfer_score_0_2",
    "data_availability_score_0_2",
    "temporal_continuity_score_0_2",
    "spatial_scale_match_score_0_2",
    "validation_feasibility_score_0_2",
)
CRIT_LABELS = (
    "Literature\nsupport",
    "Regional\ntransfer",
    "Data\navailability",
    "Temporal\ncontinuity",
    "Spatial-scale\nmatch",
    "Validation\nfeasibility",
)

# Standardized English indicator names unified across manuscript, Supplement & Figures
LABELS = {
    "IND-H-003": "NDVI",
    "IND-H-006": "NPP",
    "IND-H-008": "Habitat quality",
    "IND-H-009": "Patch density",
    "IND-H-011": "Largest patch index",
    "IND-H-015": "Connectivity",
    "IND-H-016": "Fragmentation",
    "IND-H-017": "Land surface temperature",
    "IND-H-030": "Ecological resilience",
    "IND-H-032": "Drought index",
    "IND-H-033": "Human activity intensity",
    "IND-H-035": "Night-time light intensity",
    "IND-H-036": "Population density",
    "IND-H-037": "Ecological risk",
    "IND-H-041": "Soil and water salinity",
    "IND-H-042": "Ecological flow compliance",
    "IND-S-001": "Agricultural product supply",
    "IND-S-003": "Water resource supply",
    "IND-S-004": "Water conservation",
    "IND-S-005": "Carbon storage",
    "IND-S-006": "Carbon sequestration",
    "IND-S-009": "Biodiversity maintenance",
    "IND-S-010": "Climate regulation",
    "IND-S-011": "Water purification",
    "IND-S-013": "Recreation",
    "IND-S-015": "Total ecosystem service value",
    "IND-S-016": "Value coefficient per unit area",
}

def save_fig(fig: plt.Figure, stem: str) -> None:
    pdf_p = OUT_FIG / f"{stem}.pdf"
    png_p = OUT_FIG / f"{stem}.png"
    fig.savefig(pdf_p, dpi=300, bbox_inches="tight", pad_inches=0.04)
    fig.savefig(png_p, dpi=300, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)
    print(f"Saved {png_p} and {pdf_p}")


def draw_fig04(selected: pd.DataFrame) -> None:
    """Figure 4: Indicator matrix with (a)/(b) panel letters ONLY, uniform Times New Roman."""
    kg = selected[selected.method == "graph"].set_index(["entity_id", "ecosystem_code"])
    CORE, SPEC, MON = "#3B8ED6", "#F58B2A", "#B5B5B3"

    fig = plt.figure(figsize=(7.20, 4.35), dpi=300)
    gs = fig.add_gridspec(1, 2, wspace=0.05)

    panels = [
        (
            "(a)",
            [
                ("header", None),
                ("heading", "Shared core (n = 12)"),
                ("row", "IND-H-008"),
                ("row", "IND-H-009"),
                ("row", "IND-H-011"),
                ("row", "IND-H-015"),
                ("row", "IND-H-016"),
                ("row", "IND-H-017"),
                ("row", "IND-H-030"),
                ("row", "IND-H-032"),
                ("row", "IND-H-033"),
                ("row", "IND-H-035"),
                ("row", "IND-H-036"),
                ("row", "IND-H-037"),
                ("heading", "Ecosystem-specific (n = 4)"),
                ("row", "IND-H-003"),
                ("row", "IND-H-006"),
                ("row", "IND-H-041"),
                ("row", "IND-H-042"),
            ],
        ),
        (
            "(b)",
            [
                ("header", None),
                ("heading", "Shared core (n = 4)"),
                ("row", "IND-S-003"),
                ("row", "IND-S-005"),
                ("row", "IND-S-009"),
                ("row", "IND-S-010"),
                ("heading", "Ecosystem-specific (n = 5)"),
                ("row", "IND-S-001"),
                ("row", "IND-S-004"),
                ("row", "IND-S-006"),
                ("row", "IND-S-011"),
                ("row", "IND-S-013"),
                ("heading", "Monetary indicators (n = 2)"),
                ("row", "IND-S-015"),
                ("row", "IND-S-016"),
            ],
        ),
    ]

    max_rows = 19
    cols_x = [0.0, 0.535, 0.705, 0.875, 1.0]

    for p_idx, (pletter, items) in enumerate(panels):
        ax = fig.add_subplot(gs[0, p_idx])
        ax.set_xlim(0, 1)
        ax.set_ylim(0, max_rows + 1.2)
        ax.axis("off")

        ax.text(0.0, max_rows + 0.55, pletter, fontsize=FS_PANEL, fontweight="bold", va="bottom", ha="left")

        for r_i, (kind, code) in enumerate(items):
            y_top = max_rows - r_i
            y_bot = y_top - 1.0
            ymid = (y_top + y_bot) / 2.0
            if kind == "header":
                ax.add_patch(mpatches.Rectangle((0, y_bot), 1.0, 1.0, facecolor="#F1F5F9", edgecolor="#334155", lw=0.6))
                for ci, word in enumerate(["Indicator", "Grassland", "Cropland", "River"]):
                    cx = (cols_x[ci] + cols_x[ci + 1]) / 2.0
                    ax.text(cx, ymid, word, fontsize=7.2, fontweight="bold", ha="center", va="center")
            elif kind == "heading":
                bg = "#E5F1FB" if code.startswith("Shared") else "#FBEFDD" if code.startswith("Ecosystem") else "#F3F4F6"
                ax.add_patch(mpatches.Rectangle((0, y_bot), 1.0, 1.0, facecolor=bg, edgecolor="#334155", lw=0.5))
                ax.text(0.02, ymid, code, fontsize=7.6, fontweight="bold", ha="left", va="center")
            else:
                ax.add_patch(mpatches.Rectangle((0, y_bot), cols_x[1], 1.0, facecolor="#FFFFFF", edgecolor="#CBD5E1", lw=0.4))
                ax.text(0.02, ymid, LABELS[code], fontsize=7.3, ha="left", va="center")
                for ci, eco in enumerate(ECOS):
                    x0, w = cols_x[ci + 1], cols_x[ci + 2] - cols_x[ci + 1]
                    if (code, eco) in kg.index:
                        row = kg.loc[code, eco]
                        fc = {"cross_type_core": CORE, "type_specific": SPEC, "monetary_value_separate": MON}[row.selection_class]
                        ax.add_patch(mpatches.Rectangle((x0, y_bot), w, 1.0, facecolor=fc, edgecolor="#CBD5E1", lw=0.4))
                        if row.gate_status == "PASS_CONDITIONAL":
                            ax.text(x0 + w / 2.0, ymid - 0.08, "*", fontsize=9.8, fontweight="bold", ha="center", va="center")
                    else:
                        ax.add_patch(mpatches.Rectangle((x0, y_bot), w, 1.0, facecolor="#FFFFFF", edgecolor="#CBD5E1", lw=0.4))

        # Outer border of table
        n_rows = len(items)
        ax.add_patch(mpatches.Rectangle((0, max_rows - n_rows), 1.0, n_rows, facecolor="none", edgecolor="#1E293B", lw=0.9))

        # Legend cleanly placed below panel (b)
        if p_idx == 1:
            ly_top = max_rows - n_rows - 0.55
            ax.add_patch(mpatches.Rectangle((0.0, ly_top - 3.35), 1.0, 3.35, facecolor="#FFFFFF", edgecolor="#475569", lw=0.7))
            leg_entries = [
                (CORE, "Shared core indicator"),
                (SPEC, "Ecosystem-specific indicator"),
                (MON, "Monetary indicator"),
                (None, "Conditional passage of screening criteria"),
            ]
            for li, (col, txt) in enumerate(leg_entries):
                yy = ly_top - 0.48 - li * 0.78
                if col is not None:
                    ax.add_patch(mpatches.Rectangle((0.04, yy - 0.22), 0.09, 0.44, facecolor=col, edgecolor="none"))
                else:
                    ax.text(0.085, yy - 0.08, "*", fontsize=10.5, fontweight="bold", ha="center", va="center")
                ax.text(0.16, yy, txt, fontsize=FS_LEGEND, ha="left", va="center")

    save_fig(fig, "Figure_04")


def draw_fig05(stats: Dict[str, dict]) -> None:
    """Figure 5: Composition, overlap, Jaccard heatmap, and shared counts — panel letters ONLY."""
    fig, axes = plt.subplots(2, 2, figsize=(6.50, 5.25), dpi=300)
    plt.subplots_adjust(left=0.09, right=0.97, top=0.94, bottom=0.09, wspace=0.44, hspace=0.48)

    DOMC = ["#036ED0", "#FC7C07", "#A3A3A1"]
    INTC = ["#358943", "#FF9529", "#703BD9"]

    # (a) Selected indicator composition
    ax = axes[0, 0]
    ax.text(-0.14, 1.06, "(a)", transform=ax.transAxes, fontsize=FS_PANEL, fontweight="bold", va="bottom", ha="left")
    xs = np.array([0.0, 0.72, 1.85, 2.57, 3.70, 4.42])
    bw = 0.62
    for i, x in enumerate(xs):
        eco = ECOS[i // 2]
        m = "frequency" if i % 2 == 0 else "graph"
        counts = stats[eco][m]["counts"]
        bot = 0
        for k, (cnt, col) in enumerate(zip(counts, DOMC)):
            ax.bar(x, cnt, width=bw, bottom=bot, color=col, edgecolor="white", linewidth=0.5)
            ax.text(x, bot + cnt / 2.0, str(cnt), fontsize=FS_VAL, fontweight="bold",
                    color="white" if k == 0 else "#111827", ha="center", va="center")
            bot += cnt
        ax.text(x, bot + 0.6, str(sum(counts)), fontsize=FS_VAL, fontweight="bold", ha="center", va="bottom")
    ax.set_ylim(0, 26)
    ax.set_yticks(range(0, 26, 5))
    ax.set_ylabel("Number of selected indicators", fontsize=FS_AXIS, fontweight="bold")
    ax.set_xticks(xs)
    ax.set_xticklabels(["Freq.", "TEIKG"] * 3, fontsize=FS_SMALL)
    for cx, name in zip([0.36, 2.21, 4.06], ECO_NAMES):
        ax.text(cx, -4.6, name, fontsize=FS_TICK, fontweight="bold", ha="center", va="top")
    ax.tick_params(axis="y", labelsize=FS_TICK)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(
        [mpatches.Patch(color=c) for c in DOMC],
        ["Health", "Physical service", "Monetary"],
        loc="upper center",
        bbox_to_anchor=(0.5, -0.24),
        ncol=3,
        frameon=False,
        fontsize=FS_LEGEND,
        handlelength=1.1,
        columnspacing=0.9,
    )

    # (b) Overlap between the two methods
    ax = axes[0, 1]
    ax.text(-0.14, 1.06, "(b)", transform=ax.transAxes, fontsize=FS_PANEL, fontweight="bold", va="bottom", ha="left")
    xb = np.arange(3)
    for i, eco in enumerate(ECOS):
        vals = stats[eco]["overlap"]
        bot = 0
        for k, (cnt, col) in enumerate(zip(vals, INTC)):
            ax.bar(xb[i], cnt, width=0.52, bottom=bot, color=col, edgecolor="white", linewidth=0.5)
            ax.text(xb[i], bot + cnt / 2.0, str(cnt), fontsize=FS_VAL, fontweight="bold",
                    color="white" if k != 1 else "#111827", ha="center", va="center")
            bot += cnt
        ax.text(xb[i], bot + 1.0, f"$J$ = {stats[eco]['jaccard'][-1]:.3f}", fontsize=FS_VAL, fontweight="bold", ha="center", va="bottom")
    ax.set_ylim(0, 42)
    ax.set_yticks(range(0, 41, 10))
    ax.set_ylabel("Number of indicators", fontsize=FS_AXIS, fontweight="bold")
    ax.set_xticks(xb)
    ax.set_xticklabels(ECO_NAMES, fontsize=FS_TICK, fontweight="bold")
    ax.tick_params(axis="y", labelsize=FS_TICK)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(
        [mpatches.Patch(color=c) for c in INTC],
        ["Shared", "Freq.-only", "TEIKG-only"],
        loc="upper center",
        bbox_to_anchor=(0.5, -0.20),
        ncol=3,
        frameon=False,
        fontsize=FS_LEGEND,
        handlelength=1.1,
        columnspacing=0.9,
    )

    # (c) Jaccard similarity by domain
    ax = axes[1, 0]
    ax.text(-0.14, 1.06, "(c)", transform=ax.transAxes, fontsize=FS_PANEL, fontweight="bold", va="bottom", ha="left")
    mat = np.array([stats[eco]["jaccard"] for eco in ECOS])
    im = ax.imshow(mat, cmap="Blues", vmin=0.0, vmax=1.0, aspect="auto")
    for r in range(3):
        for c_i in range(4):
            v = mat[r, c_i]
            ax.text(c_i, r, f"{v:.3f}", fontsize=FS_VAL, fontweight="bold",
                    color="white" if v >= 0.65 else "#111827", ha="center", va="center")
    ax.set_xticks(range(4))
    ax.set_xticklabels(["Health", "Physical\nservice", "Monetary", "Overall"], fontsize=FS_TICK)
    ax.set_yticks(range(3))
    ax.set_yticklabels(ECO_NAMES, fontsize=FS_TICK, fontweight="bold")
    cbar = fig.colorbar(im, ax=ax, fraction=0.05, pad=0.03)
    cbar.set_label("Jaccard coefficient", fontsize=FS_SMALL)
    cbar.ax.tick_params(labelsize=FS_SMALL)

    # (d) Shared indicators by domain
    ax = axes[1, 1]
    ax.text(-0.14, 1.06, "(d)", transform=ax.transAxes, fontsize=FS_PANEL, fontweight="bold", va="bottom", ha="left")
    xd = np.arange(3)
    w = 0.24
    for k, (col, dlab) in enumerate(zip(DOMC, ["Health", "Physical service", "Monetary"])):
        vals = [stats[eco]["shared"][k] for eco in ECOS]
        pos = xd + (k - 1) * w
        ax.bar(pos, vals, width=w, color=col, edgecolor="white", linewidth=0.4, label=dlab)
        for px, v in zip(pos, vals):
            ax.text(px, v + 0.25, str(v), fontsize=FS_VAL, fontweight="bold", ha="center", va="bottom")
    ax.set_ylim(0, 10.5)
    ax.set_yticks(range(0, 11, 2))
    ax.set_ylabel("Number of shared indicators", fontsize=FS_AXIS, fontweight="bold")
    ax.set_xticks(xd)
    ax.set_xticklabels(ECO_NAMES, fontsize=FS_TICK, fontweight="bold")
    ax.tick_params(axis="y", labelsize=FS_TICK)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.20), ncol=3, frameon=False, fontsize=FS_LEGEND, handlelength=1.1, columnspacing=0.8)

    save_fig(fig, "Figure_05")


def draw_fig06(stats: Dict[str, dict], weights: pd.DataFrame, selected: pd.DataFrame) -> None:
    """Figure 6: Ranking stability under 5,000 Dirichlet draws — panel letters ONLY, uniform fonts."""
    fig = plt.figure(figsize=(6.50, 5.75), dpi=300)
    gs = fig.add_gridspec(2, 2, width_ratios=[0.96, 1.04], left=0.11, right=0.98, top=0.95, bottom=0.09, wspace=0.46, hspace=0.52)

    BLUE, ORANGE, GREY, RANGE = "#086AFB", "#FF830E", "#8896A3", "#475569"
    BINS = ["#AECBFA", "#FED45D", "#FF9B40", "#49A2F8", BLUE]

    # (a) Weight perturbation setting
    ax = fig.add_subplot(gs[0, 0])
    ax.text(-0.24, 1.06, "(a)", transform=ax.transAxes, fontsize=FS_PANEL, fontweight="bold", va="bottom", ha="left")
    ys = np.arange(6)[::-1]
    ax.axvline(1.0 / 6.0, color="#DC2626", linestyle="--", linewidth=1.0, zorder=1)
    ax.text(1.0 / 6.0 + 0.005, 5.38, "Baseline = 1/6", fontsize=FS_SMALL, color="#DC2626", va="bottom", ha="left")
    for idx, y in enumerate(ys):
        row = weights.iloc[idx]
        ax.hlines(y, row.draw_p05, row.draw_p95, color=RANGE, linewidth=1.5, zorder=2)
        ax.plot([row.draw_p05, row.draw_p95], [y, y], "|", color=RANGE, markersize=5.5, markeredgewidth=1.4, zorder=2)
        ax.scatter([row.draw_mean], [y], s=24, color=BLUE, edgecolor="white", linewidth=0.5, zorder=3)
        ax.text(0.233, y, f"{row.draw_p05:.3f}–{row.draw_p95:.3f}", fontsize=6.6, va="center", ha="left", color="#334155")
    ax.set_yticks(ys)
    ax.set_yticklabels(CRIT_LABELS, fontsize=FS_SMALL)
    ax.set_xlim(0.10, 0.305)
    ax.set_ylim(-0.6, 5.75)
    ax.set_xticks([0.10, 0.14, 0.18, 0.22])
    ax.tick_params(axis="x", labelsize=FS_SMALL)
    ax.set_xlabel("Criterion weight", fontsize=FS_AXIS, fontweight="bold")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    h_mean = plt.Line2D([], [], marker="o", linestyle="None", color=BLUE, markersize=4.8, label="Draw mean")
    h_rng = plt.Line2D([], [], color=RANGE, linewidth=1.5, label="5th–95th percentile")
    ax.legend(handles=[h_mean, h_rng], loc="upper center", bbox_to_anchor=(0.48, -0.25), ncol=2, frameon=False, fontsize=FS_SMALL)

    # (b) Top-k inclusion frequency among selected indicators
    ax = fig.add_subplot(gs[0, 1])
    ax.text(-0.18, 1.06, "(b)", transform=ax.transAxes, fontsize=FS_PANEL, fontweight="bold", va="bottom", ha="left")
    xb = np.arange(3)
    for i, eco in enumerate(ECOS):
        vals = stats[eco]["top_bins"]
        bot = 0
        for k, (v, col) in enumerate(zip(vals, BINS)):
            if v == 0:
                continue
            ax.bar(xb[i], v, width=0.50, bottom=bot, color=col, edgecolor="white", linewidth=0.5)
            if eco == "river" and v == 1:
                side = -1 if k % 2 == 0 else 1
                anchor = xb[i] + side * 0.25
                mid = bot + v / 2
                offset_x = -8 if side < 0 else 5.5
                ax.annotate("1", xy=(anchor, mid), xytext=(offset_x, (1, 0, 3, 3)[k]),
                            textcoords="offset points", ha="center", va="center", fontsize=FS_SMALL,
                            fontweight="bold", color="#111827", annotation_clip=False,
                            arrowprops={"arrowstyle":"-", "color":"#475569", "lw":0.65,
                                        "shrinkA":1, "shrinkB":0})
            else:
                ax.text(xb[i], bot + v / 2.0, str(v), fontsize=FS_SMALL if v == 1 else FS_VAL, fontweight="bold",
                        color="white" if k == 4 else "#111827", ha="center", va="center")
            bot += v
        ax.text(xb[i], bot + 0.5, str(sum(vals)), fontsize=FS_VAL, fontweight="bold", ha="center", va="bottom")
    ax.set_ylim(0, 26)
    ax.set_yticks(range(0, 26, 5))
    ax.set_ylabel("Number of selected indicators", fontsize=FS_AXIS, fontweight="bold")
    ax.set_xticks(xb)
    ax.set_xticklabels(ECO_NAMES, fontsize=FS_TICK, fontweight="bold")
    ax.tick_params(axis="y", labelsize=FS_TICK)
    ax.grid(axis="y", linestyle=":", linewidth=0.5, alpha=0.5)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    bin_labels = ["$P=0$", "$0<P\\leq 0.5$", "$0.5<P\\leq 0.8$", "$0.8<P<1$", "$P=1$"]
    ax.legend(
        [mpatches.Patch(color=c) for c in BINS],
        bin_labels,
        loc="upper center",
        bbox_to_anchor=(0.48, -0.22),
        ncol=3,
        frameon=False,
        fontsize=FS_SMALL,
        handlelength=1.0,
        columnspacing=0.6,
    )

    # (c) Rank variability by ecosystem and domain
    ax = fig.add_subplot(gs[1, 0])
    ax.text(-0.24, 1.06, "(c)", transform=ax.transAxes, fontsize=FS_PANEL, fontweight="bold", va="bottom", ha="left")
    xc = np.arange(3)
    w = 0.25
    for k, (col, dlab) in enumerate(zip([BLUE, ORANGE, GREY], ["Health", "Physical service", "Monetary"])):
        vals = [stats[eco]["rank_sd"][k] for eco in ECOS]
        pos = xc + (k - 1) * w
        ax.bar(pos, vals, width=w, color=col, edgecolor="white", linewidth=0.4, label=dlab)
        for px, v in zip(pos, vals):
            ax.text(px, v + 0.03, f"{v:.2f}", fontsize=FS_SMALL, fontweight="bold", ha="center", va="bottom")
    ax.set_ylim(0, 1.15)
    ax.set_yticks(np.arange(0, 1.21, 0.2))
    ax.set_ylabel("Mean perturbed rank SD", fontsize=FS_AXIS, fontweight="bold")
    ax.set_xticks(xc)
    ax.set_xticklabels(ECO_NAMES, fontsize=FS_TICK, fontweight="bold")
    ax.tick_params(axis="y", labelsize=FS_TICK)
    ax.grid(axis="y", linestyle=":", linewidth=0.5, alpha=0.5)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.20), ncol=3, frameon=False, fontsize=FS_SMALL, handlelength=1.0, columnspacing=0.8)

    # (d) Selected indicators not always in the top-k set (P < 1)
    # Place ecosystem group headings cleanly as inline shaded section banners inside Panel (d)
    ax = fig.add_subplot(gs[1, 1])
    ax.text(-0.18, 1.06, "(d)", transform=ax.transAxes, fontsize=FS_PANEL, fontweight="bold", va="bottom", ha="left")
    orders = [
        ("grassland", "Grassland (n = 10)", ["IND-H-011", "IND-H-009", "IND-H-035", "IND-H-015", "IND-S-009", "IND-H-037", "IND-H-017", "IND-H-033", "IND-S-010", "IND-H-016"]),
        ("cropland", "Cropland (n = 7)", ["IND-H-011", "IND-H-033", "IND-H-035", "IND-H-009", "IND-S-009", "IND-S-003", "IND-H-032"]),
        ("river", "River (n = 4)", ["IND-S-013", "IND-H-011", "IND-H-042", "IND-H-009"]),
    ]
    kg = selected[selected.method == "graph"].set_index(["ecosystem_code", "entity_id"])

    y_pos = []
    y_lbls = []
    cur_y = 0.0
    for g_idx, (eco, ename, ids) in enumerate(orders):
        # Shaded section header band inside plot
        ax.axhspan(cur_y - 0.45, cur_y + 0.45, facecolor="#EEF2F7", edgecolor="none", zorder=0)
        ax.text(0.01, cur_y, ename, fontsize=6.6, fontweight="bold", color="#1E293B", va="center", ha="left", zorder=4)
        cur_y += 1.05
        for eid in ids:
            row = kg.loc[eco, eid]
            p = float(row.top_k)
            is_spec = row.selection_class == "type_specific"
            if p > 0:
                ax.hlines(cur_y, 0.0, p, color="#94A3B8", linewidth=0.7, zorder=1)
            ax.scatter(
                [p],
                [cur_y],
                s=16,
                color=ORANGE if is_spec else BLUE,
                edgecolor="#111827" if is_spec else "none",
                linewidth=0.5,
                zorder=3,
            )
            txt_x = p + 0.03 if p < 0.80 else p - 0.035
            ha = "left" if p < 0.80 else "right"
            ax.text(txt_x, cur_y, f"{p:.4f}", fontsize=6.2, va="center", ha=ha)
            y_pos.append(cur_y)
            y_lbls.append(LABELS[eid])
            cur_y += 1.0
        if g_idx < 2:
            cur_y += 0.35

    ax.invert_yaxis()
    ax.axvline(0.5, color="#64748B", linestyle="--", linewidth=0.65)
    ax.axvline(0.8, color="#64748B", linestyle="--", linewidth=0.65)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(y_lbls, fontsize=6.2)
    ax.tick_params(axis="y", length=0, pad=2)
    ax.set_xlim(-0.04, 1.06)
    ax.set_xticks([0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.tick_params(axis="x", labelsize=FS_SMALL)
    ax.set_xlabel("Top-$k$ inclusion frequency ($P$)", fontsize=FS_AXIS, fontweight="bold")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    h_core = plt.Line2D([], [], marker="o", linestyle="None", color=BLUE, markersize=4.5, label="Shared core")
    h_spec = plt.Line2D([], [], marker="o", linestyle="None", color=ORANGE, markeredgecolor="#111827", markeredgewidth=0.5, markersize=4.5, label="Ecosystem-specific")
    ax.legend(handles=[h_core, h_spec], loc="upper center", bbox_to_anchor=(0.48, -0.22), ncol=2, frameon=False, fontsize=FS_SMALL)

    save_fig(fig, "Figure_06")


def draw_fig07(stats: Dict[str, dict]) -> None:
    """Figure 7: Regional measurability & routes under 5-label baseline — panel letters ONLY."""
    fig, axes = plt.subplots(2, 2, figsize=(6.50, 5.30), dpi=300)
    plt.subplots_adjust(left=0.09, right=0.98, top=0.95, bottom=0.11, wspace=0.25, hspace=0.48)

    BLUE, ORANGE, GREY, PURPLE, TEAL, VIOLET = "#007FFD", "#FF8807", "#B4B4B4", "#6259ED", "#00AD9A", "#912AFA"

    # (a) Overall measurable rate (%)
    ax = axes[0, 0]
    ax.text(-0.15, 1.05, "(a)", transform=ax.transAxes, fontsize=FS_PANEL, fontweight="bold", va="bottom", ha="left")
    xa = np.arange(3)
    w = 0.34
    f_rates = [100 * sum(stats[e]["frequency"]["measurable"]) / 22 for e in ECOS]
    k_rates = [100 * sum(stats[e]["graph"]["measurable"]) / 22 for e in ECOS]
    ax.bar(xa - w / 2, f_rates, width=w, color=PURPLE, label="Frequency method")
    ax.bar(xa + w / 2, k_rates, width=w, color=BLUE, label="TEIKG-based selection")
    for i in range(3):
        ax.text(xa[i] - w / 2, f_rates[i] + 1.8, f"{f_rates[i]:.1f}", fontsize=FS_VAL, fontweight="bold", ha="center", va="bottom")
        ax.text(xa[i] + w / 2, k_rates[i] + 1.8, f"{k_rates[i]:.1f}", fontsize=FS_VAL, fontweight="bold", ha="center", va="bottom")
    ax.set_ylim(0, 108)
    ax.set_yticks(range(0, 101, 20))
    ax.set_ylabel("Measurable rate (%)", fontsize=FS_AXIS, fontweight="bold")
    ax.set_xticks(xa)
    ax.set_xticklabels(ECO_NAMES, fontsize=FS_TICK, fontweight="bold")
    ax.tick_params(axis="y", labelsize=FS_TICK)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.18), ncol=2, frameon=False, fontsize=FS_LEGEND, handlelength=1.1, columnspacing=0.9)

    # Helper for paired stacked bars (panels b, c, d)
    pair_x = np.array([0.0, 0.72, 1.85, 2.57, 3.70, 4.42])
    bw = 0.60

    def draw_paired_stack(ax_i, pletter, key, colors, ylabel, legend_labels, ncol_leg, show_totals=True, black_top=False):
        ax_i.text(-0.15, 1.05, pletter, transform=ax_i.transAxes, fontsize=FS_PANEL, fontweight="bold", va="bottom", ha="left")
        for i, x in enumerate(pair_x):
            eco = ECOS[i // 2]
            m = "frequency" if i % 2 == 0 else "graph"
            vals = stats[eco][m][key]
            bot = 0
            for k, (v, col) in enumerate(zip(vals, colors)):
                if v == 0:
                    continue
                ax_i.bar(x, v, width=bw, bottom=bot, color=col, edgecolor="white", linewidth=0.45)
                if v == 1:
                    if i % 2 == 0:
                        ax_i.text(x - bw / 2 - 0.04, bot + v / 2.0, "1", fontsize=FS_SMALL, fontweight="bold", color="#111827", ha="right", va="center")
                    else:
                        ax_i.text(x + bw / 2 + 0.04, bot + v / 2.0, "1", fontsize=FS_SMALL, fontweight="bold", color="#111827", ha="left", va="center")
                else:
                    txt_col = "#111827" if (black_top and k == len(colors) - 1) else "white"
                    ax_i.text(x, bot + v / 2.0, str(v), fontsize=FS_VAL, fontweight="bold", color=txt_col, ha="center", va="center")
                bot += v
            if show_totals:
                ax_i.text(x, bot + 0.5, str(sum(vals)), fontsize=FS_VAL, fontweight="bold", ha="center", va="bottom")
        for sep_x in [1.285, 3.135]:
            ax_i.axvline(sep_x, color="#94A3B8", linestyle="--", linewidth=0.6)
        ax_i.set_ylim(0, 26)
        ax_i.set_yticks(range(0, 26, 5))
        ax_i.set_ylabel(ylabel, fontsize=FS_AXIS, fontweight="bold")
        ax_i.set_xticks(pair_x)
        ax_i.set_xticklabels(["Freq.", "TEIKG"] * 3, fontsize=FS_SMALL)
        for cx, name in zip([0.36, 2.21, 4.06], ECO_NAMES):
            ax_i.text(cx, -4.5, name, fontsize=FS_TICK, fontweight="bold", ha="center", va="top")
        ax_i.tick_params(axis="y", labelsize=FS_TICK)
        ax_i.spines["top"].set_visible(False)
        ax_i.spines["right"].set_visible(False)
        ax_i.legend(
            [mpatches.Patch(color=c) for c in colors],
            legend_labels,
            loc="upper center",
            bbox_to_anchor=(0.5, -0.24),
            ncol=ncol_leg,
            frameon=False,
            fontsize=FS_SMALL,
            handlelength=1.0,
            columnspacing=0.8,
        )

    draw_paired_stack(
        axes[0, 1],
        "(b)",
        "measurable",
        [BLUE, ORANGE, GREY],
        "Number of measurable indicators",
        ["Health", "Physical service", "Monetary"],
        3,
    )
    draw_paired_stack(
        axes[1, 0],
        "(c)",
        "measurement",
        [TEAL, BLUE, ORANGE, GREY],
        "Number of selected indicators",
        ["Existing grid & local", "Proxy estimates", "Monetary scenarios", "Not available"],
        2,
        black_top=True,
    )
    draw_paired_stack(
        axes[1, 1],
        "(d)",
        "temporal",
        [VIOLET, BLUE, ORANGE, GREY],
        "Number of selected indicators",
        ["Four-period support", "Documented update route", "Statistics update route", "No documented route"],
        2,
        black_top=True,
    )

    save_fig(fig, "Figure_07")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--figure", type=int, choices=(4, 5, 6, 7))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    global OUT_FIG
    OUT_FIG = args.output
    OUT_FIG.mkdir(parents=True, exist_ok=True)
    selected = pd.read_csv(DATA / "indicator_comparison.csv")
    stats = json.loads((DATA / "panel_values_5label.json").read_text(encoding="utf-8-sig"))
    draws = pd.read_csv(DATA / "weight_draws.csv")[list(COLS)]
    if len(draws) != 5000 or len(selected) != 132:
        raise ValueError("The drawing inputs do not match the frozen study.")
    weights = pd.DataFrame({"draw_mean": draws.mean(), "draw_p05": draws.quantile(0.05),
                            "draw_p95": draws.quantile(0.95)}).loc[list(COLS)]
    if args.figure in (None, 4):
        draw_fig04(selected)
    if args.figure in (None, 5):
        draw_fig05(stats)
    if args.figure in (None, 6):
        draw_fig06(stats, weights, selected)
    if args.figure in (None, 7):
        draw_fig07(stats)


if __name__ == "__main__":
    main()
