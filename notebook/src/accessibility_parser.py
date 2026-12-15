"""Lector determinista de avisos de ascensores y accesibilidad en GTFS-RT.

Aplica reglas fijas por expresiones regulares (sin IA), siguiendo la lógica
documentada para los avisos de Renfe Cercanías, preservando siempre el texto
original y explicitando las limitaciones de asignación por vía.

Prototipo no oficial. Origen de los datos: Renfe Operadora (Data Renfe, CC BY 4.0).
"""

from __future__ import annotations

import re
from typing import Any

import pandas as pd

from .renfe_data import strip_accents_lower

VIA_RE = re.compile(r"\bv[ií]as?\s*([0-9]+(?:\s*(?:y|,|-)\s*[0-9]+)*)", re.IGNORECASE)
ANDEN_RE = re.compile(r"\band[eé]n(?:es)?\s*([0-9]+(?:\s*(?:y|,|-)\s*[0-9]+)*)", re.IGNORECASE)
SENTIDO_RE = re.compile(r"\bsentido\s+([^.,;\n]+)", re.IGNORECASE)

ACCESS_KEYWORDS = (
    "vestibulo",
    "calle",
    "exterior",
    "pasarela",
    "metro",
    "paso urbano",
    "paso inferior",
)

def parse_single_elevator_alert(text: str) -> dict[str, str]:
    """Extrae vía, andén, sentido y nivel de asignación desde el texto original."""
    txt = (text or "").strip()
    norm = strip_accents_lower(txt)

    via_match = VIA_RE.search(txt)
    anden_match = ANDEN_RE.search(txt)
    sentido_match = SENTIDO_RE.search(txt)

    via_str = re.sub(r"\s+", " ", via_match.group(1)).strip() if via_match else ""
    anden_str = re.sub(r"\s+", " ", anden_match.group(1)).strip() if anden_match else ""
    sentido_str = re.sub(r"\s+", " ", sentido_match.group(1)).strip() if sentido_match else ""
    sentido_str = re.sub(r"\s+de\s+v[ií]as?\s*[0-9]+(?:\s*(?:y|,|-)\s*[0-9]+)*$", "", sentido_str, flags=re.IGNORECASE).strip()
    if "ambos sentidos" in norm and not sentido_str:
        sentido_str = "Ambos sentidos"

    has_access_kw = any(kw in norm for kw in ACCESS_KEYWORDS)

    if via_str:
        nivel = "Vía identificada en el aviso"
        estado = f"Avería comunicada (vía {via_str})"
    elif anden_str:
        nivel = "Andén identificado en el aviso"
        estado = f"Avería comunicada (andén {anden_str})"
    elif has_access_kw:
        nivel = "Acceso / vestíbulo (vía no asignable)"
        estado = "Avería comunicada (acceso exterior o vestíbulo, sin vía identificada)"
    else:
        nivel = "Estación completa (andén sin identificar)"
        estado = "Avería comunicada (andén sin identificar)"

    return {
        "via": via_str or "No especificada",
        "anden": anden_str or "No especificado",
        "sentido": sentido_str or "No especificado",
        "nivel_asignacion": nivel,
        "estado_seguro": estado,
    }


def analyze_elevator_alerts(
    dataset: dict[str, Any],
    corridor_stop_ids: set[str] | None = None,
    origin_id: str = "37012",
    dest_id: str = "18002",
) -> pd.DataFrame:
    """Analiza avisos reales de ascensor en Cercanías Madrid y cruza con el trayecto."""
    al_df = dataset["alerts_df"]
    stops_df = dataset["gtfs"]["stops"]
    stop_name_map = dict(zip(stops_df["stop_id"], stops_df["stop_name"]))
    corridor_stops = corridor_stop_ids or {origin_id, dest_id}
    nuc_name = dataset.get("nucleus_name", "Cercanías Madrid")
    col = "is_nucleus" if "is_nucleus" in al_df.columns else "is_madrid"
    dest_short = stop_name_map.get(dest_id, dest_id).replace("Madrid-", "")

    nuc_al = al_df[al_df[col]].copy()
    rows: list[dict[str, Any]] = []
    for _, row in nuc_al.iterrows():
        norm = strip_accents_lower(row["text_all"])
        if (
            "ascensor" not in norm
            and "escalera mecanica" not in norm
            and "accesibilidad" not in norm
            and "movilidad reducida" not in norm
        ):
            continue
        parsed = parse_single_elevator_alert(row["text_primary"])
        sids = row["stop_ids"]
        station_names = [stop_name_map.get(s, s) for s in sids] if sids else ["Sin stopId"]

        touches_dest = dest_id in sids
        touches_origin = origin_id in sids
        touches_corridor = any(s in corridor_stops for s in sids)

        if touches_dest and parsed["via"] != "No especificada":
            relevancia = f"Afecta a vía en destino ({dest_short})"
        elif touches_dest:
            relevancia = "Afecta a acceso en destino (vía no asignable)"
        elif touches_origin:
            relevancia = "Afecta a origen"
        elif touches_corridor:
            relevancia = "Parada intermedia del corredor"
        else:
            relevancia = f"Otra estación de {nuc_name}"

        rows.append(
            {
                "id": row["id"],
                "desde": row["start_str"],
                "stop_ids": ", ".join(sids) if sids else "-",
                "estacion": " / ".join(station_names),
                "via": parsed["via"],
                "sentido": parsed["sentido"],
                "nivel_asignacion": parsed["nivel_asignacion"],
                "estado_seguro": parsed["estado_seguro"],
                "en_trayecto_piloto": touches_corridor,
                "en_destino": touches_dest,
                "relevancia_trayecto": relevancia,
                "texto_original": row["text_primary"],
            }
        )

    res = pd.DataFrame(rows)
    if not res.empty:
        res = res.sort_values(
            by=["en_destino", "en_trayecto_piloto", "desde"],
            ascending=[False, False, False],
        ).reset_index(drop=True)
    return res
