"""Motor de cruce GTFS + GTFS-RT para trayectos, alternativas y avisos personalizados.

Prototipo no oficial. Origen de los datos: Renfe Operadora (Data Renfe, CC BY 4.0).
"""

from __future__ import annotations

import re
from typing import Any

import pandas as pd

from .renfe_data import format_sec_hhmm


def extract_train_number(trip_id: str, service_id: str = "") -> str:
    """Extrae el número comercial/operativo de tren desde el trip_id de Cercanías."""
    tid = str(trip_id or "").strip()
    if service_id and tid.startswith(service_id):
        rest = tid[len(service_id):]
        m = re.match(r"^(\d{4,6})", rest)
        if m:
            return m.group(1)
    m = re.search(r"[A-Z](\d{4,6})[A-Z]", tid)
    if m:
        return m.group(1)
    m_any = re.search(r"(\d{5})", tid)
    return m_any.group(1) if m_any else tid


def build_corridor_schedule(
    dataset: dict[str, Any],
    origin_id: str = "37012",
    dest_id: str = "18002",
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Cruza GTFS + trip_updates + vehicle_positions + alerts para un trayecto O-D."""
    gtfs = dataset["gtfs"]
    trips_df = gtfs["trips"]
    routes_df = gtfs["routes"]
    stops_df = gtfs["stops"]
    stop_times_df = gtfs["stop_times"]
    tu_df = dataset["trip_updates_df"]
    vp_df = dataset["vehicle_positions_df"]
    al_df = dataset["alerts_df"]

    orig_st = stop_times_df[stop_times_df["stop_id"] == origin_id][
        ["trip_id", "stop_sequence_int", "departure_time", "departure_sec"]
    ].rename(
        columns={
            "stop_sequence_int": "orig_seq",
            "departure_time": "orig_dep_time",
            "departure_sec": "orig_dep_sec",
        }
    )
    dest_st = stop_times_df[stop_times_df["stop_id"] == dest_id][
        ["trip_id", "stop_sequence_int", "arrival_time", "arrival_sec"]
    ].rename(
        columns={
            "stop_sequence_int": "dest_seq",
            "arrival_time": "dest_arr_time",
            "arrival_sec": "dest_arr_sec",
        }
    )

    od = orig_st.merge(dest_st, on="trip_id", how="inner")
    od = od[od["orig_seq"] < od["dest_seq"]].copy()
    od = od.merge(
        trips_df[["trip_id", "route_id", "service_id", "wheelchair_accessible", "block_id"]],
        on="trip_id",
        how="left",
    )
    od = od.merge(
        routes_df[["route_id", "route_short_name", "route_long_name"]],
        on="route_id",
        how="left",
    )

    # Todas las paradas del corredor entre origen y destino
    od_seq_bounds = od[["trip_id", "orig_seq", "dest_seq"]]
    corridor_steps = stop_times_df.merge(od_seq_bounds, on="trip_id", how="inner")
    corridor_steps = corridor_steps[
        (corridor_steps["stop_sequence_int"] >= corridor_steps["orig_seq"])
        & (corridor_steps["stop_sequence_int"] <= corridor_steps["dest_seq"])
    ]
    corridor_stop_ids = set(corridor_steps["stop_id"])
    corridor_route_ids = set(od["route_id"])

    # Cruce con trip_updates y vehicle_positions
    tu_cols = [
        "trip_id",
        "schedule_relationship",
        "is_canceled",
        "delay_sec",
        "delay_min",
        "skipped_stops",
        "has_skipped_stops",
        "rt_wheelchair",
        "first_stop_id",
    ]
    od = od.merge(tu_df[tu_cols], on="trip_id", how="left")
    vp_cols = [
        "trip_id",
        "vehicle_id",
        "label",
        "platform",
        "has_platform",
        "current_status",
        "stop_id",
    ]
    od = od.merge(
        vp_df[vp_cols].rename(columns={"stop_id": "vp_stop_id"}),
        on="trip_id",
        how="left",
    )

    stop_name_map = dict(zip(stops_df["stop_id"], stops_df["stop_name"]))
    od["vp_stop_name"] = od["vp_stop_id"].map(stop_name_map).fillna("")

    # Avisos de ruta directa y de estaciones del trayecto
    route_alerts_map: dict[str, list[str]] = {}
    station_alerts_records: list[dict[str, Any]] = []

    for _, al in al_df.iterrows():
        for rid in al["route_ids"]:
            if rid in corridor_route_ids:
                route_alerts_map.setdefault(rid, []).append(al["id"])
        matched_stops = [s for s in al["stop_ids"] if s in corridor_stop_ids]
        if matched_stops:
            station_alerts_records.append(
                {
                    "id": al["id"],
                    "stop_ids": matched_stops,
                    "estaciones": [stop_name_map.get(s, s) for s in matched_stops],
                    "en_origen_o_destino": any(s in {origin_id, dest_id} for s in matched_stops),
                    "desde": al["start_str"],
                    "category": al["category"],
                    "texto": al["text_primary"],
                }
            )

    dest_alert_ids = [
        a["id"] for a in station_alerts_records if dest_id in a["stop_ids"]
    ]
    orig_alert_ids = [
        a["id"] for a in station_alerts_records if origin_id in a["stop_ids"]
    ]

    # Estado de cada tren y si la incidencia es del tren o de la estación
    od["tren"] = [
        extract_train_number(tid, sid)
        for tid, sid in zip(od["trip_id"], od["service_id"])
    ]
    od["salida_prog"] = od["orig_dep_sec"].map(format_sec_hhmm)
    od["llegada_prog"] = od["dest_arr_sec"].map(format_sec_hhmm)

    has_rt = od["schedule_relationship"].notna()
    od["has_rt"] = has_rt
    od["is_canceled"] = od["is_canceled"].eq(True)
    od["has_vp"] = od["current_status"].notna()

    skips_od_list: list[bool] = []
    estado_list: list[str] = []
    retraso_list: list[str] = []
    inc_tren_list: list[str] = []
    aviso_est_list: list[str] = []
    incidencia_col: list[str] = []
    arr_est_sec_list: list[float] = []
    dep_est_sec_list: list[float] = []

    for _, r in od.iterrows():
        skips = r["skipped_stops"] if isinstance(r["skipped_stops"], list) else []
        skips_od = origin_id in skips or dest_id in skips
        skips_od_list.append(skips_od)

        dl_sec = float(r["delay_sec"]) if pd.notna(r["delay_sec"]) else 0.0
        dl_min_round = int(round(dl_sec / 60.0)) if pd.notna(r["delay_sec"]) else None
        route_al_ids = route_alerts_map.get(r["route_id"], [])

        if r["is_canceled"]:
            estado = "Cancelado"
            retraso = "N/A (cancelado)"
            inc_tren = "Tren cancelado en trip_updates"
            arr_est = float("nan")
            dep_est = float("nan")
        elif skips_od:
            estado = "Parada omitida"
            retraso = f"+{dl_min_round} min" if dl_min_round is not None else "-"
            inc_tren = "No para en origen o destino"
            arr_est = float("nan")
            dep_est = float("nan")
        elif r["has_rt"]:
            if dl_sec >= 300:
                estado = "Con retraso"
                inc_tren = f"Retraso de +{dl_min_round} min"
            elif dl_sec > 0:
                estado = "En circulación (leve)"
                inc_tren = f"Demora leve (+{dl_min_round} min)"
            else:
                estado = "En hora"
                inc_tren = "Sin incidencia directa de tren"
            retraso = (
                f"+{dl_min_round} min"
                if dl_min_round > 0
                else (f"{dl_min_round} min" if dl_min_round < 0 else "0 min")
            )
            arr_est = float(r["dest_arr_sec"]) + max(dl_sec, 0.0)
            dep_est = float(r["orig_dep_sec"]) + max(dl_sec, 0.0)
        else:
            estado = "Programado, sin tiempo real"
            retraso = "Sin dato"
            inc_tren = "Aún sin tiempo real"
            arr_est = float(r["dest_arr_sec"])
            dep_est = float(r["orig_dep_sec"])

        if route_al_ids and not r["is_canceled"]:
            inc_tren += f", aviso de línea ({', '.join(route_al_ids)})"

        # Aviso general de estación (no implica cancelación del tren)
        est_parts = []
        dest_short_lbl = stop_name_map.get(dest_id, dest_id).replace("Madrid-", "")
        if dest_alert_ids:
            n_da = len(dest_alert_ids)
            est_parts.append(
                f"Destino {dest_short_lbl} ({n_da} {'aviso' if n_da == 1 else 'avisos'} de estación)"
            )
        if orig_alert_ids:
            est_parts.append(f"Origen ({len(orig_alert_ids)})")
        aviso_est = " | ".join(est_parts) if est_parts else "Sin avisos en extremos"

        if r["is_canceled"] or skips_od or (r["has_rt"] and dl_sec > 0):
            inc_resumen = f"{inc_tren} | Estación: {aviso_est}"
        else:
            inc_resumen = f"Sin incidencia de tren | Estación: {aviso_est}"

        estado_list.append(estado)
        retraso_list.append(retraso)
        inc_tren_list.append(inc_tren)
        aviso_est_list.append(aviso_est)
        incidencia_col.append(inc_resumen)
        arr_est_sec_list.append(arr_est)
        dep_est_sec_list.append(dep_est)

    od["skips_od"] = skips_od_list
    od["estado"] = estado_list
    od["retraso"] = retraso_list
    od["incidencia_tren"] = inc_tren_list
    od["aviso_estacion"] = aviso_est_list
    od["incidencia"] = incidencia_col
    od["arr_est_sec"] = arr_est_sec_list
    od["dep_est_sec"] = dep_est_sec_list
    od["llegada_est"] = od["arr_est_sec"].map(format_sec_hhmm)
    od["salida_est"] = od["dep_est_sec"].map(format_sec_hhmm)

    od = od.sort_values(by=["orig_dep_sec", "dest_arr_sec", "tren"]).reset_index(drop=True)

    corridor_meta = {
        "origin_id": origin_id,
        "origin_name": stop_name_map.get(origin_id, origin_id),
        "dest_id": dest_id,
        "dest_name": stop_name_map.get(dest_id, dest_id),
        "corridor_stop_ids": corridor_stop_ids,
        "corridor_route_ids": corridor_route_ids,
        "station_alerts": station_alerts_records,
        "dest_alert_ids": dest_alert_ids,
    }
    return od, corridor_meta


def _format_info_level(row: pd.Series) -> tuple[str, int]:
    """Devuelve el texto del nivel de confirmación y su prioridad."""
    if row["has_rt"] and not row["is_canceled"]:
        if bool(row["has_vp"]):
            platf = str(row.get("platform") or "").strip()
            vp_stop = str(row.get("vp_stop_name") or "").strip()
            if platf and platf.lower() != "nan":
                loc = f"{vp_stop}, vía {platf}" if vp_stop else f"vía {platf}"
                return (
                    f"En tiempo real y con posición ({loc}). Puede cambiar",
                    3,
                )
            return ("En tiempo real y con posición en ruta. Puede cambiar", 2)
        return ("En tiempo real, sin posición. Puede cambiar", 1)
    return ("Solo horario, aún sin tiempo real", 0)


def analyze_case_and_alternatives(
    corridor_df: pd.DataFrame,
    dataset: dict[str, Any],
    preferred_train: str = "20469",
    max_alternatives: int = 3,
) -> dict[str, Any]:
    """Elige el tren afectado y busca sus alternativas."""
    cap_dt = dataset["capture_dt_madrid"]
    cap_sec = cap_dt.hour * 3600 + cap_dt.minute * 60 + cap_dt.second

    # 1. Primero se mira el tren 20469, el caso que se preparó antes
    pref_rows = corridor_df[corridor_df["tren"] == str(preferred_train)]
    preferred_check: dict[str, Any] = {
        "tren": str(preferred_train),
        "encontrado_en_corredor": not pref_rows.empty,
        "es_cancelado_en_captura": False,
    }
    if not pref_rows.empty:
        pr = pref_rows.iloc[0]
        preferred_check.update(
            {
                "trip_id": pr["trip_id"],
                "linea": pr["route_short_name"],
                "salida_prog": pr["salida_prog"],
                "llegada_prog": pr["llegada_prog"],
                "estado": pr["estado"],
                "retraso": pr["retraso"],
                "es_cancelado_en_captura": bool(pr["is_canceled"]),
                "vp_status": str(pr.get("current_status") or "Sin posición"),
                "rt_wheelchair": str(pr.get("rt_wheelchair") or "No indicado"),
            }
        )

    # 2. Se elige el caso: un tren cancelado o, si no hay, el de más retraso
    canceled_df = corridor_df[corridor_df["is_canceled"]].copy()
    if preferred_check["es_cancelado_en_captura"]:
        affected = pref_rows.iloc[0]
        selection_reason = f"Coincide exactamente con el tren de referencia {preferred_train} (CANCELED)."
    elif not canceled_df.empty:
        future_canc = canceled_df[canceled_df["orig_dep_sec"] >= cap_sec]
        if not future_canc.empty:
            affected = future_canc.sort_values("orig_dep_sec").iloc[0]
            selection_reason = (
                f"El tren {preferred_train} ({preferred_check.get('salida_prog')}→{preferred_check.get('llegada_prog')}) "
                f"figura como '{preferred_check.get('estado')}' ({preferred_check.get('retraso')}) en la captura de las "
                f"{dataset['capture_hhmm']}. Se selecciona el tren {affected['tren']} ({affected['trip_id']}), "
                f"cancelado realmente en este corredor y posterior a la hora de captura."
            )
        else:
            affected = canceled_df.sort_values("orig_dep_sec", ascending=False).iloc[0]
            selection_reason = (
                f"El tren {preferred_train} no figura cancelado en la captura. Se selecciona la cancelación "
                f"real {affected['tren']} ({affected['trip_id']}) en el mismo corredor."
            )
    else:
        delayed = corridor_df[(~corridor_df["is_canceled"]) & (corridor_df["delay_sec"].fillna(0) >= 900)]
        if delayed.empty:
            delayed = corridor_df[(~corridor_df["is_canceled"]) & (corridor_df["delay_sec"].fillna(0) >= 300)]
        if delayed.empty:
            delayed = corridor_df[(~corridor_df["is_canceled"]) & (corridor_df["delay_sec"].fillna(0) > 0)]
        if not delayed.empty:
            future_del = delayed[delayed["orig_dep_sec"] >= cap_sec]
            pool = future_del if not future_del.empty else delayed
            affected = pool.sort_values(["delay_sec", "orig_dep_sec"], ascending=[False, True]).iloc[0]
            selection_reason = (
                f"No hay cancelaciones activas en el corredor en esta captura. Se selecciona la mayor demora "
                f"verificable ({affected['tren']}, {affected['retraso']})."
            )
        else:
            future_all = corridor_df[(~corridor_df["is_canceled"]) & (corridor_df["orig_dep_sec"] >= cap_sec)]
            affected = (future_all if not future_all.empty else corridor_df).iloc[0]
            selection_reason = (
                f"Sin cancelaciones ni demoras activas en el corredor. Se selecciona la próxima salida "
                f"({affected['tren']})."
            )

    # 3. Se buscan las salidas posteriores siguiendo los 7 pasos
    orig_dep_sec = float(affected["orig_dep_sec"])
    orig_arr_sec = float(affected["dest_arr_sec"])
    # Si el tren sigue circulando, las alternativas se comparan con su llegada con retraso
    if affected["is_canceled"] or pd.isna(affected["arr_est_sec"]):
        ref_arr_sec = orig_arr_sec
    else:
        ref_arr_sec = float(affected["arr_est_sec"])

    candidates = corridor_df[
        (corridor_df["orig_dep_sec"] > orig_dep_sec)
        & (~corridor_df["is_canceled"])
        & (~corridor_df["skips_od"])
    ].copy()

    alt_rows: list[dict[str, Any]] = []
    for _, cand in candidates.iterrows():
        est_arr_sec = float(cand["arr_est_sec"])
        extra_min = int(round((est_arr_sec - ref_arr_sec) / 60.0))
        info_txt, rt_prio = _format_info_level(cand)
        alt_rows.append(
            {
                "trip_id": cand["trip_id"],
                "tren": cand["tren"],
                "linea": cand["route_short_name"],
                "salida_prog": cand["salida_prog"],
                "salida_est": cand["salida_est"],
                "llegada_prog": cand["llegada_prog"],
                "llegada_est": cand["llegada_est"],
                "orig_dep_sec": float(cand["orig_dep_sec"]),
                "arr_est_sec": est_arr_sec,
                "estado": cand["estado"],
                "retraso": cand["retraso"],
                "minutos_extra": extra_min,
                "rt_prioridad": rt_prio,
                "nivel_info": info_txt,
                "gtfs_wc": cand["wheelchair_accessible"],
                "rt_wc": str(cand.get("rt_wheelchair") or "No informado"),
            }
        )

    alts_df = pd.DataFrame(alt_rows)
    if not alts_df.empty:
        alts_df = (
            alts_df.sort_values(
                by=["arr_est_sec", "rt_prioridad", "orig_dep_sec"],
                ascending=[True, False, True],
            )
            .head(max_alternatives)
            .reset_index(drop=True)
        )
        alts_df.insert(0, "opcion", [f"Alternativa {i + 1}" + (" (Recomendada)" if i == 0 else "") for i in range(len(alts_df))])

    # Minutos entre la hora de la captura y la salida prevista del tren afectado
    lead_time_min = (
        round((orig_dep_sec - cap_sec) / 60.0, 1) if orig_dep_sec > cap_sec else None
    )
    # Con un tren que solo va con retraso, cambiar solo compensa si se llega antes
    keep_original = (not bool(affected["is_canceled"])) and (
        alts_df.empty or float(alts_df.iloc[0]["arr_est_sec"]) >= ref_arr_sec
    )
    if keep_original and not alts_df.empty:
        alts_df["opcion"] = [f"Alternativa {i + 1}" for i in range(len(alts_df))]

    return {
        "preferred_check": preferred_check,
        "selection_reason": selection_reason,
        "capture_hhmm": dataset["capture_hhmm"],
        "capture_str": dataset["capture_str"],
        "lead_time_min": lead_time_min,
        "original": {
            "trip_id": affected["trip_id"],
            "tren": affected["tren"],
            "linea": affected["route_short_name"],
            "salida_prog": affected["salida_prog"],
            "llegada_prog": affected["llegada_prog"],
            "orig_dep_sec": orig_dep_sec,
            "orig_arr_sec": orig_arr_sec,
            "ref_arr_sec": ref_arr_sec,
            "llegada_est": format_sec_hhmm(ref_arr_sec),
            "estado": affected["estado"],
            "retraso": affected["retraso"],
            "is_canceled": bool(affected["is_canceled"]),
        },
        "alternatives_df": alts_df,
        "keep_original": keep_original,
        "criterion_explanation": (
            "Ordenación por menor hora estimada de llegada a destino (arr_est_sec = "
            "llegada programada + retraso RT positivo si existe) y, a igualdad, mayor confirmación en tiempo real "
            "(SCHEDULED + posición frente a solo horario programado)."
        ),
    }


def _signed_min(n: int) -> str:
    return f"+{n} min" if n >= 0 else f"{n} min"


def build_personalized_message(
    case_result: dict[str, Any],
    corridor_meta: dict[str, Any],
    elevator_df: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """Escribe el aviso con lo que ha calculado el motor."""
    orig = case_result["original"]
    alts_df = case_result["alternatives_df"]
    keep = bool(case_result.get("keep_original", False))
    dest_short = corridor_meta["dest_name"].replace("Madrid-", "")

    if orig["is_canceled"]:
        headline = f"Tu tren de las {orig['salida_prog']} está cancelado"
    else:
        headline = f"Tu tren de las {orig['salida_prog']} va con {str(orig['retraso']).lstrip('+')} de retraso"

    confirm_short = ""
    if not alts_df.empty:
        best = alts_df.iloc[0]
        extra = int(best["minutos_extra"])
        if orig["is_canceled"]:
            if extra > 0:
                delta = f"{extra} minutos más tarde de lo previsto"
            elif extra == 0:
                delta = "a la hora prevista"
            else:
                delta = f"{abs(extra)} minutos antes de lo previsto"
            body = (
                f"Coge el {best['linea']} de las {best['salida_est']} (tren {best['tren']}). "
                f"Llegas a {dest_short} a las {best['llegada_est']}, {delta}."
            )
        elif keep:
            body = (
                f"Sigue circulando y llega a {dest_short} hacia las {orig['llegada_est']}. "
                f"El siguiente tren, el {best['linea']} de las {best['salida_est']}, llega a las "
                f"{best['llegada_est']}. Compensa esperar al tuyo."
            )
        else:
            body = (
                f"Sigue circulando. El {best['linea']} de las {best['salida_est']} (tren {best['tren']}) "
                f"llega a {dest_short} a las {best['llegada_est']}, {abs(extra)} minutos antes que el tuyo."
            )
        prio = int(best.get("rt_prioridad", 0))
        confirm_short = (
            "Ese tren ya aparece en el tiempo real de Renfe."
            if prio >= 1
            else "Ese tren sale del horario y aún no aparece en el tiempo real."
        )
    else:
        body = "No hay otro tren directo más tarde ese día."

    elevator_note = ""
    if elevator_df is not None and not elevator_df.empty:
        dest_via_alerts = elevator_df[
            (elevator_df["en_destino"]) & (elevator_df["via"] != "No especificada")
        ]
        if not dest_via_alerts.empty:
            ea = dest_via_alerts.iloc[0]
            desde = str(ea["desde"])
            try:
                desde = f"{int(desde[8:10])}/{int(desde[5:7])}"
            except ValueError:
                pass
            elevator_note = (
                f"El ascensor de la vía {ea['via']} de {dest_short} tiene una avería comunicada "
                f"desde el {desde}."
            )

    return {
        "headline": headline,
        "body": body,
        "elevator_note": elevator_note,
        "confirm_short": confirm_short,
        "keep_original": keep,
        "lead_time_min": case_result["lead_time_min"],
        "capture_hhmm": case_result["capture_hhmm"],
    }


def compute_impact_indicators(
    corridor_df: pd.DataFrame,
    case_result: dict[str, Any],
    elevator_df: pd.DataFrame,
    dataset: dict[str, Any],
    corridor_meta: dict[str, Any] | None = None,
) -> pd.DataFrame:
    """Indicadores calculados con los datos de la captura."""
    tu_df = dataset["trip_updates_df"]
    al_df = dataset["alerts_df"]
    alts_df = case_result["alternatives_df"]
    best_extra = int(alts_df.iloc[0]["minutos_extra"]) if not alts_df.empty else None
    second_extra = int(alts_df.iloc[1]["minutos_extra"]) if len(alts_df) > 1 else None
    lead = case_result["lead_time_min"]

    nuc_short = dataset.get("nucleus_short", "Madrid")
    col = "is_nucleus" if "is_nucleus" in tu_df.columns else "is_madrid"

    if corridor_meta:
        orig_lbl = corridor_meta["origin_name"]
        dest_lbl = corridor_meta["dest_name"].replace("Madrid-", "")
        corridor_lbl = f"{orig_lbl} → {dest_lbl}"
    else:
        corridor_lbl = "Parla → Nuevos Ministerios"

    corridor_affected = int(
        (
            corridor_df["is_canceled"]
            | (corridor_df["delay_sec"].fillna(0) >= 300)
            | corridor_df["skips_od"]
        ).sum()
    )
    corridor_rt_obs = int(corridor_df["has_rt"].sum())

    nuc_affected = int(
        (
            tu_df[col]
            & (tu_df["is_canceled"] | (tu_df["delay_sec"].fillna(0) >= 300))
        ).sum()
    )
    all_affected = int(
        (tu_df["is_canceled"] | (tu_df["delay_sec"].fillna(0) >= 300)).sum()
    )

    affected_kind = "cancelado" if case_result["original"]["is_canceled"] else "con retraso"

    rows = [
        {
            "Indicador (14/12/2026)": f"Avisos activos distintos (toda la red y {nuc_short})",
            "Valor observado": f"{len(al_df)} avisos ({int(al_df[col].sum())} en {nuc_short})",
            "Fuente": "alerts_2026-12-14.json",
        },
        {
            "Indicador (14/12/2026)": f"Trenes cancelados o con 5 min o más de retraso (toda la red y {nuc_short})",
            "Valor observado": f"{all_affected} trenes ({nuc_affected} en {nuc_short})",
            "Fuente": "trip_updates_2026-12-14.json",
        },
        {
            "Indicador (14/12/2026)": f"Trenes afectados en el trayecto {corridor_lbl}",
            "Valor observado": f"{corridor_affected} de {corridor_rt_obs} con dato en tiempo real ({len(corridor_df)} programados en el día)",
            "Fuente": "GTFS cruzado con trip_updates",
        },
        {
            "Indicador (14/12/2026)": f"Alternativas válidas encontradas para el tren {affected_kind}",
            "Valor observado": f"{len(alts_df)} alternativas directas",
            "Fuente": "Motor de alternativas",
        },
        {
            "Indicador (14/12/2026)": "Minutos de diferencia de las alternativas",
            "Valor observado": (
                f"{_signed_min(best_extra)} (1.ª opción), {_signed_min(second_extra)} (2.ª opción)"
                if best_extra is not None and second_extra is not None
                else (_signed_min(best_extra) if best_extra is not None else "No disponible")
            ),
            "Fuente": "Horario más el retraso en tiempo real",
        },
        {
            "Indicador (14/12/2026)": "Minutos entre la captura y la salida del tren",
            "Valor observado": (
                f"{lead:.1f} min (captura a las {case_result['capture_hhmm']}, salida a las {case_result['original']['salida_prog']})"
                if lead is not None
                else "No se puede medir con esta captura (el tren ya había salido)"
            ),
            "Fuente": "header.timestamp frente a stop_times",
        },
        {
            "Indicador (14/12/2026)": f"Avisos de ascensores o accesibilidad en {nuc_short} y en el trayecto",
            "Valor observado": f"{len(elevator_df)} en {nuc_short} ({int(elevator_df['en_trayecto_piloto'].sum()) if not elevator_df.empty else 0} en paradas del trayecto)",
            "Fuente": "alerts_2026-12-14.json (expresiones regulares)",
        },
    ]
    return pd.DataFrame(rows)
