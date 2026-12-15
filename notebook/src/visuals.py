"""Gráficos y tarjetas de Otra vía.

Colores de la app de Cercanías y de sus líneas. Los estados se distinguen por
texto además de por color.

Prototipo no oficial. Origen de los datos: Renfe Operadora (Data Renfe, CC BY 4.0).
"""

from __future__ import annotations

import textwrap
from typing import Any

import matplotlib.patches as mpatches
from matplotlib import font_manager
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .renfe_data import ATTRIBUTION, DELAY_BUCKETS, compute_delay_distribution, format_sec_hhmm

# Colores de la app (mismos que el prototipo de Figma)
RED = "#E1261C"
BLUE = "#2C2A86"
AMBER = "#B45309"
AMBER_BG = "#FFF3DC"
GREEN = "#1C6832"
GREEN_BG = "#E6F4EA"
INK = "#1A1A1A"
GREY = "#6B6F76"
LIGHT = "#D9DBE0"
BG = "#FFFFFF"
BAR_GREY = "#9AA0A6"
RED_TEXT = "#B01E15"

_FONTS = ["Figtree", "Inter", "Segoe UI", "Helvetica Neue", "Arial", "DejaVu Sans"]
_AVAILABLE = {f.name for f in font_manager.fontManager.ttflist}

plt.rcParams.update(
    {
        "font.family": [f for f in _FONTS if f in _AVAILABLE] or ["DejaVu Sans"],
        "axes.edgecolor": LIGHT,
        "axes.labelcolor": GREY,
        "xtick.color": GREY,
        "ytick.color": INK,
        "axes.titleweight": "bold",
    }
)


def _n(value: float | int) -> str:
    """Número con punto de miles, como se escribe en castellano."""
    return f"{int(value):,}".replace(",", ".")


def _signed(minutes: int) -> str:
    return f"+{minutes} min" if minutes >= 0 else f"{minutes} min"


def _pct(value: float) -> str:
    return f"{value:.1f}".replace(".", ",") + " %"


def _footer(fig: plt.Figure, capture_str: str) -> None:
    fig.text(0.02, 0.015, f"{ATTRIBUTION}. Datos de las {capture_str}", fontsize=8, color=GREY)


def _title(fig: plt.Figure, title: str, subtitle: str | None = None) -> None:
    fig.text(0.02, 0.95, title, fontsize=14, fontweight="bold", color=INK, va="top")
    if subtitle:
        fig.text(0.02, 0.885, subtitle, fontsize=10, color=GREY, va="top")


def _clean_axes(ax: plt.Axes) -> None:
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.tick_params(length=0)


def _save(fig: plt.Figure, save_path: str | None) -> None:
    if save_path:
        fig.savefig(save_path, bbox_inches="tight", dpi=160, facecolor=fig.get_facecolor())
    plt.show()
    plt.close(fig)


def plot_kpi_cards(
    kpis: dict[str, dict[str, Any]],
    capture_str: str,
    save_path: str | None = None,
) -> None:
    """Cifras principales de toda la red y del núcleo, en dos filas."""
    all_k = kpis["todos"]
    nuc_k = kpis.get("nucleo", kpis["madrid"])
    nuc_short = nuc_k.get("short_name", "Madrid")

    fig = plt.figure(figsize=(12, 4.4), dpi=160, facecolor=BG)
    hora = capture_str.split(" ")[1][:5] if " " in capture_str else capture_str
    _title(
        fig,
        f"Cercanías a las {hora}",
        f"Solo cuentan los trenes que aparecían en el tiempo real en ese momento: "
        f"{_n(all_k['trenes_observados_tu'])} de los {_n(all_k['trenes_programados_dia'])} del día. "
        f"Hay {_n(all_k['avisos_brutos'])} registros de avisos, con algunos repetidos.",
    )

    rows = [
        ("Toda la red", all_k, GREY),
        (nuc_short, nuc_k, BLUE),
    ]
    cols = [
        ("avisos distintos", lambda k: _n(k["avisos_distintos"]), lambda k: f"{_n(k['avisos_ascensor'])} de ascensores o accesibilidad"),
        ("con 5 min o más de retraso", lambda k: _n(k["retraso_ge_5min"]), lambda k: f"{_pct(k['pct_retraso_sobre_tu'])} de los trenes en marcha"),
        ("cancelados", lambda k: _n(k["cancelados"]), lambda k: ""),
    ]

    top = 0.72
    row_h = 0.30
    for r, (label, k, color) in enumerate(rows):
        y = top - r * row_h
        fig.add_artist(plt.Line2D([0.02, 0.98], [y + 0.035, y + 0.035], color=LIGHT, linewidth=1))
        fig.text(0.02, y, label, fontsize=11, fontweight="bold", color=color, va="top")
        fig.text(
            0.02, y - 0.06,
            f"{_n(k['trenes_observados_tu'])} trenes en tiempo real\n"
            f"{_n(k['trenes_observados_vp'])} con posición, {_n(k['vp_con_via'])} con vía\n"
            f"{_n(k['trenes_programados_dia'])} programados en el día",
            fontsize=8.5, color=GREY, va="top", linespacing=1.4,
        )
        for c, (name, value_fn, sub_fn) in enumerate(cols):
            x = 0.24 + c * 0.25
            fig.text(x, y + 0.01, value_fn(k), fontsize=26, fontweight="bold", color=INK, va="top")
            fig.text(x, y - 0.085, name, fontsize=10, color=INK, va="top")
            sub = sub_fn(k)
            if sub:
                fig.text(x, y - 0.14, sub, fontsize=8.8, color=GREY, va="top")

    _footer(fig, capture_str)
    _save(fig, save_path)


def plot_delay_distribution(
    tu_df: pd.DataFrame,
    capture_str: str,
    save_path: str | None = None,
    nucleus_name: str = "Cercanías Madrid",
) -> None:
    """Reparto de los retrasos en toda la red y en el núcleo."""
    dist_df = compute_delay_distribution(tu_df, nucleus_name=nucleus_name)
    buckets = [b[0] for b in DELAY_BUCKETS]
    all_sub = dist_df[dist_df["ambito"] == "Todos los núcleos"].set_index("tramo").loc[buckets]
    nuc_sub = dist_df[dist_df["ambito"] == nucleus_name].set_index("tramo").loc[buckets]

    fig, ax = plt.subplots(figsize=(11, 4.8), dpi=160, facecolor=BG)
    fig.subplots_adjust(top=0.76, bottom=0.16, left=0.04, right=0.98)
    _title(fig, "Cuánto retraso llevan los trenes en marcha", "Porcentaje de trenes en cada tramo de retraso")

    x = np.arange(len(buckets))
    w = 0.38
    series = [
        (all_sub, -w / 2, BAR_GREY, f"Toda la red ({_n(all_sub['trenes'].sum())} trenes)"),
        (nuc_sub, w / 2, BLUE, f"{nucleus_name} ({_n(nuc_sub['trenes'].sum())} trenes)"),
    ]
    for sub_df, offset, color, label in series:
        bars = ax.bar(x + offset, sub_df["porcentaje"], width=w, color=color, label=label)
        for bar, (_, row) in zip(bars, sub_df.iterrows()):
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + 1, f"{_pct(h).replace(' %', '%')}\n{int(row['trenes'])} trenes",
                    ha="center", va="bottom", fontsize=8, color=INK, linespacing=1.2)

    ymax = max(all_sub["porcentaje"].max(), nuc_sub["porcentaje"].max()) * 1.2
    ax.set_ylim(0, ymax)
    ax.axvline(1.5, color=AMBER, linewidth=1, linestyle=(0, (3, 3)))
    ax.text(1.55, ymax * 0.95, "a partir de aquí\ncuenta como retraso", color=AMBER, fontsize=8.5, va="top")

    ax.set_xticks(x)
    ax.set_xticklabels(buckets, fontsize=9.5)
    ax.set_yticks([])
    _clean_axes(ax)
    ax.legend(loc="upper right", frameon=False, fontsize=9)

    _footer(fig, capture_str)
    _save(fig, save_path)


def plot_alerts_breakdown(
    alerts_df: pd.DataFrame,
    capture_str: str,
    save_path: str | None = None,
    nucleus_name: str = "Cercanías Madrid",
    nucleus_short: str = "Madrid",
) -> None:
    """Avisos activos por tipo, separando el núcleo del resto."""
    col = "is_nucleus" if "is_nucleus" in alerts_df.columns else "is_madrid"
    pivot = (
        alerts_df.assign(ambito=np.where(alerts_df[col], nucleus_name, "Resto"))
        .groupby(["category", "ambito"])
        .size()
        .unstack(fill_value=0)
    )
    for c_name in [nucleus_name, "Resto"]:
        if c_name not in pivot.columns:
            pivot[c_name] = 0
    pivot["total"] = pivot[nucleus_name] + pivot["Resto"]
    pivot = pivot.sort_values("total", ascending=True)

    fig, ax = plt.subplots(figsize=(11, 4.4), dpi=160, facecolor=BG)
    fig.subplots_adjust(top=0.76, bottom=0.12, left=0.26, right=0.95)
    _title(fig, f"Qué dicen los {len(alerts_df)} avisos activos", f"En azul, los de {nucleus_short}")

    y = np.arange(len(pivot))
    ax.barh(y, pivot[nucleus_name], color=BLUE, height=0.6)
    ax.barh(y, pivot["Resto"], left=pivot[nucleus_name], color=BAR_GREY, height=0.6)
    for idx, (_, row) in enumerate(pivot.iterrows()):
        tot, nuc = int(row["total"]), int(row[nucleus_name])
        txt = f"{tot}" + (f"  ({nuc} en {nucleus_short})" if nuc else "")
        ax.text(tot + 0.4, idx, txt, va="center", fontsize=9, color=INK)

    ax.set_xlim(0, pivot["total"].max() * 1.3 if not pivot.empty else 10)
    ax.set_yticks(y)
    ax.set_yticklabels(pivot.index, fontsize=9.5)
    ax.set_xticks([])
    _clean_axes(ax)
    ax.spines["bottom"].set_visible(False)

    _footer(fig, capture_str)
    _save(fig, save_path)


def plot_alternatives_comparison(
    case_result: dict[str, Any],
    corridor_meta: dict[str, Any],
    capture_str: str,
    save_path: str | None = None,
) -> None:
    """Línea de tiempo del tren afectado y de sus alternativas."""
    orig = case_result["original"]
    alts_df = case_result["alternatives_df"]
    dest_short = corridor_meta["dest_name"].replace("Madrid-", "")
    is_canc = bool(orig.get("is_canceled", True))

    items = [
        {
            "label": f"Tu tren, {orig['tren']} ({orig['linea']})",
            "dep": orig["orig_dep_sec"],
            "arr": orig["orig_arr_sec"] if is_canc else orig.get("ref_arr_sec", orig["orig_arr_sec"]),
            "color": RED if is_canc else AMBER,
            "note": (f"cancelado, no circula (previsto {orig['salida_prog']} a {orig['llegada_prog']})" if is_canc
                     else f"llega hacia las {orig.get('llegada_est', orig['llegada_prog'])}, con {orig['retraso']} de retraso"),
            "dashed": is_canc,
        }
    ]
    keep = bool(case_result.get("keep_original", False))
    for i, row in alts_df.iterrows():
        prio = int(row["rt_prioridad"])
        rt = "en tiempo real y con posición" if prio >= 2 else ("en tiempo real, sin posición" if prio == 1 else "solo horario")
        items.append(
            {
                "label": f"{('Siguiente tren' if keep else 'Mejor opción') if i == 0 else 'Otra opción'}, {row['tren']} ({row['linea']})",
                "dep": row["orig_dep_sec"],
                "arr": row["arr_est_sec"],
                "color": GREEN if (i == 0 and not keep) else GREY,
                "note": f"{row['salida_est']} a {row['llegada_est']}, {_signed(int(row['minutos_extra']))}, {rt}",
                "dashed": False,
            }
        )

    fig, ax = plt.subplots(figsize=(11, 0.9 * len(items) + 2.2), dpi=160, facecolor=BG)
    fig.subplots_adjust(top=0.8, bottom=0.18, left=0.24, right=0.97)
    _title(fig, f"{corridor_meta['origin_name']} a {dest_short}: tu tren y las alternativas",
           f"Llegada prevista de tu tren: {orig['llegada_prog']}")

    y_pos = np.arange(len(items))[::-1]
    for y, it in zip(y_pos, items):
        ax.plot([it["dep"], it["arr"]], [y, y], color=it["color"], linewidth=6,
                linestyle=(0, (2, 1.5)) if it["dashed"] else "-", solid_capstyle="round")
        ax.text(it["arr"] + 90, y, it["note"], va="center", fontsize=9, color=it["color"])

    ax.axvline(orig["orig_arr_sec"], color=LIGHT, linewidth=1)
    min_t = min(it["dep"] for it in items) - 300
    max_t = max(it["arr"] for it in items) + 3000
    ticks = np.arange((int(min_t) // 600 + 1) * 600, int(max_t), 600)
    ax.set_xticks(ticks)
    ax.set_xticklabels([format_sec_hhmm(t) for t in ticks], fontsize=9)
    ax.set_xlim(min_t, max_t)
    ax.set_ylim(-0.6, len(items) - 0.4)
    ax.set_yticks(y_pos)
    ax.set_yticklabels([it["label"] for it in items], fontsize=9.5)
    _clean_axes(ax)

    _footer(fig, capture_str)
    _save(fig, save_path)


def plot_traveler_notification_card(
    case_result: dict[str, Any],
    msg_dict: dict[str, Any],
    corridor_meta: dict[str, Any],
    capture_str: str,
    save_path: str | None = None,
) -> None:
    """Ficha del aviso: qué pasa, la alternativa y el ascensor, en una fila."""
    orig = case_result["original"]
    alts_df = case_result["alternatives_df"]
    is_canc = bool(orig.get("is_canceled", True))
    dest_short = corridor_meta["dest_name"].replace("Madrid-", "")
    best = alts_df.iloc[0] if not alts_df.empty else None
    lead = msg_dict.get("lead_time_min")
    tint, strong = ("#FDE8E7", RED_TEXT) if is_canc else (AMBER_BG, AMBER)

    W, H = 960, 262
    fig = plt.figure(figsize=(W / 72, H / 72), dpi=160, facecolor="none")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")

    def box(x, y, w, h, color, r=12):
        ax.add_patch(mpatches.FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}",
                                             facecolor=color, edgecolor="none"))

    def block(x, y, w, title, body, sub, bg, fg, chars):
        box(x, y, w, 126, bg)
        ax.text(x + 16, y + 16, title, fontsize=12, color=fg, fontweight="bold", va="top")
        yy = y + 42
        for line in textwrap.wrap(body, chars):
            ax.text(x + 16, yy, line, fontsize=13, color=fg, va="top")
            yy += 19
        if sub:
            yy += 6
            for line in textwrap.wrap(sub, chars + 6):
                ax.text(x + 16, yy, line, fontsize=10.5, color=fg, va="top", alpha=0.85)
                yy += 15

    box(0, 0, W, H, "#FFFFFF", r=18)
    ax.text(24, 22, f"{corridor_meta['origin_name']} a {dest_short}, tren {orig['tren']} ({orig['linea']}). "
            f"Dato de Renfe de las {msg_dict['capture_hhmm']}", fontsize=11, color=GREY, va="top")
    ax.add_patch(mpatches.Circle((31, 62), 6, color=strong))
    ax.text(46, 50, msg_dict["headline"], fontsize=19, color=INK, fontweight="bold", va="top")

    if is_canc:
        what = "Renfe lo marca como cancelado."
    else:
        what = f"Sigue circulando y llega hacia las {orig.get('llegada_est', orig['llegada_prog'])}."
    lead_txt = (f"La captura de las {msg_dict['capture_hhmm']} es {lead:.0f} minutos antes de su salida."
                if lead is not None else "")
    blocks = [("Qué pasa", what, lead_txt, tint, strong)]
    if best is not None:
        extra = int(best["minutos_extra"])
        keep = bool(msg_dict.get("keep_original", False))
        body = (f"{best['linea']} de las {best['salida_est']} (tren {best['tren']}). "
                f"Llega a las {best['llegada_est']}, {_signed(extra)}.")
        if keep:
            blocks.append(("Mejor espera al tuyo", f"El siguiente es el {body}", msg_dict.get("confirm_short", ""), GREEN_BG, GREEN))
        else:
            blocks.append(("Mejor opción", body, msg_dict.get("confirm_short", ""), GREEN_BG, GREEN))
    if msg_dict.get("elevator_note"):
        blocks.append(("Ascensor en el destino", msg_dict["elevator_note"], "", AMBER_BG, AMBER))

    gap = 16
    bw = (W - 48 - gap * (len(blocks) - 1)) / len(blocks)
    chars = int(bw / 6.6)
    for i, (t, b, sub, bg, fg) in enumerate(blocks):
        block(24 + i * (bw + gap), 98, bw, t, b, sub, bg, fg, chars)

    ax.text(24, H - 12, "Prototipo no oficial. Datos de Renfe Operadora (CC BY 4.0).", fontsize=9, color=GREY, va="bottom")
    if save_path:
        fig.savefig(save_path, dpi=160, transparent=True)
    plt.show()
    plt.close(fig)
