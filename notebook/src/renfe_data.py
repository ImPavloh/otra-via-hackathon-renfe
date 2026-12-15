"""Carga, limpieza, auditoría de calidad y métricas base de GTFS y GTFS-RT de Renfe.

Prototipo no oficial. Origen de los datos: Renfe Operadora (Data Renfe, CC BY 4.0).
"""

from __future__ import annotations

import datetime as dt
import io
import json
import pathlib
import re
import unicodedata
import urllib.request
import zipfile
from collections import Counter
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

MADRID_TZ = ZoneInfo("Europe/Madrid")
ATTRIBUTION = (
    "Prototipo no oficial. Origen de los datos: Renfe Operadora (Data Renfe, CC BY 4.0)"
)
MADRID_ROUTE_PREFIX = "10T"

URLS = {
    "alerts": "https://gtfsrt.renfe.com/alerts.json",
    "trip_updates": "https://gtfsrt.renfe.com/trip_updates.json",
    "vehicle_positions": "https://gtfsrt.renfe.com/vehicle_positions.json",
    "gtfs": "https://ssl.renfe.com/ftransit/Fichero_CER_FOMENTO/fomento_transit.zip",
}

PLATF_RE = re.compile(r"PLATF\.\(([^)]+)\)", flags=re.IGNORECASE)

DELAY_BUCKETS = [
    ("≤ 0 min (en hora)", -999999, 0),
    ("1–4 min", 1, 299),
    ("5–9 min", 300, 599),
    ("10–14 min", 600, 899),
    ("≥ 15 min", 900, 999999),
]


def strip_accents_lower(text: str) -> str:
    """Normaliza texto en minúsculas y sin tildes para comparaciones deterministas."""
    nfkd = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).lower()


def parse_gtfs_time_to_sec(time_str: str | None) -> int | None:
    """Convierte HH:MM:SS (incluidas horas >= 24:00) a segundos desde medianoche."""
    if not time_str or not str(time_str).strip():
        return None
    parts = str(time_str).strip().split(":")
    if len(parts) != 3:
        return None
    h, m, s = int(parts[0]), int(parts[1]), int(parts[2])
    return h * 3600 + m * 60 + s


def format_sec_hhmm(sec: float | int | None, with_seconds: bool = False) -> str:
    """Formatea segundos desde medianoche en HH:MM (o HH:MM:SS) en reloj de 24 h."""
    if sec is None or pd.isna(sec):
        return "-"
    total = int(round(float(sec))) % 86400
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    return f"{h:02d}:{m:02d}:{s:02d}" if with_seconds else f"{h:02d}:{m:02d}"


def unix_to_madrid(ts: int | str | None) -> dt.datetime | None:
    """Convierte marca Unix (segundos UTC) a datetime en Europe/Madrid."""
    if ts is None or str(ts).strip() == "":
        return None
    return dt.datetime.fromtimestamp(int(ts), tz=dt.timezone.utc).astimezone(MADRID_TZ)


def _read_gtfs_table(zf: zipfile.ZipFile, filename: str) -> pd.DataFrame:
    with zf.open(filename) as fh:
        df = pd.read_csv(io.TextIOWrapper(fh, encoding="utf-8-sig"), dtype=str, keep_default_na=False)
    df.columns = [c.strip() for c in df.columns]
    for col in df.columns:
        df[col] = df[col].astype(str).str.strip()
    return df


def _load_frozen_gtfs(
    gtfs_zip_path: pathlib.Path,
    service_date: str,
    nucleus_prefix: str = MADRID_ROUTE_PREFIX,
) -> dict[str, pd.DataFrame]:
    """Carga tablas GTFS y filtra al día de servicio si el ZIP contiene múltiples días."""
    svc_compact = service_date.replace("-", "")
    target_date = dt.datetime.strptime(svc_compact, "%Y%m%d").date()
    weekday_col = [
        "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"
    ][target_date.weekday()]

    with zipfile.ZipFile(gtfs_zip_path, "r") as zf:
        calendar_df = _read_gtfs_table(zf, "calendar.txt")
        active_cal = calendar_df[
            (calendar_df["start_date"] <= svc_compact)
            & (calendar_df["end_date"] >= svc_compact)
            & (calendar_df[weekday_col] == "1")
        ].copy()
        active_svcs = set(active_cal["service_id"])

        routes_df = _read_gtfs_table(zf, "routes.txt")
        stops_df = _read_gtfs_table(zf, "stops.txt")
        trips_df = _read_gtfs_table(zf, "trips.txt")
        trips_df = trips_df[trips_df["service_id"].isin(active_svcs)].copy()
        active_trips = set(trips_df["trip_id"])

        stop_times_df = _read_gtfs_table(zf, "stop_times.txt")
        stop_times_df = stop_times_df[stop_times_df["trip_id"].isin(active_trips)].copy()
        stop_times_df["stop_sequence_int"] = pd.to_numeric(
            stop_times_df["stop_sequence"], errors="coerce"
        ).astype("Int64")
        stop_times_df["arrival_sec"] = stop_times_df["arrival_time"].map(parse_gtfs_time_to_sec)
        stop_times_df["departure_sec"] = stop_times_df["departure_time"].map(parse_gtfs_time_to_sec)

        transfers_df = (
            _read_gtfs_table(zf, "transfers.txt")
            if "transfers.txt" in zf.namelist()
            else pd.DataFrame()
        )
        agency_df = (
            _read_gtfs_table(zf, "agency.txt")
            if "agency.txt" in zf.namelist()
            else pd.DataFrame()
        )

    madrid_routes = set(routes_df.loc[routes_df["route_id"].str.startswith(MADRID_ROUTE_PREFIX), "route_id"])
    trips_df["is_madrid"] = trips_df["route_id"].isin(madrid_routes)
    madrid_trip_ids = set(trips_df.loc[trips_df["is_madrid"], "trip_id"])
    madrid_stop_ids = set(stop_times_df.loc[stop_times_df["trip_id"].isin(madrid_trip_ids), "stop_id"])

    nucleus_routes = set(routes_df.loc[routes_df["route_id"].str.startswith(nucleus_prefix), "route_id"])
    trips_df["is_nucleus"] = trips_df["route_id"].isin(nucleus_routes)
    nucleus_trip_ids = set(trips_df.loc[trips_df["is_nucleus"], "trip_id"])
    nucleus_stop_ids = set(stop_times_df.loc[stop_times_df["trip_id"].isin(nucleus_trip_ids), "stop_id"])

    return {
        "agency": agency_df,
        "calendar": active_cal,
        "routes": routes_df,
        "stops": stops_df,
        "trips": trips_df,
        "stop_times": stop_times_df,
        "transfers": transfers_df,
        "madrid_stop_ids": madrid_stop_ids,
        "nucleus_stop_ids": nucleus_stop_ids,
    }


def _fetch_live_json(url: str, timeout: int = 15) -> dict[str, Any]:
    req = urllib.request.Request(
        url, headers={"User-Agent": "OtraVia/1.0"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def parse_trip_updates_df(
    tu_json: dict[str, Any],
    trips_df: pd.DataFrame,
    routes_df: pd.DataFrame,
    nucleus_prefix: str = MADRID_ROUTE_PREFIX,
) -> tuple[pd.DataFrame, int]:
    """Convierte trip_updates.json en DataFrame deduplicado por trip_id.

    Si un trip_id apareciera repetido, se prioriza CANCELED sobre SCHEDULED.
    Devuelve (dataframe, registros_brutos).
    """
    trip_route_map = dict(zip(trips_df["trip_id"], trips_df["route_id"]))
    trip_wc_map = dict(zip(trips_df["trip_id"], trips_df["wheelchair_accessible"]))
    route_short_map = dict(zip(routes_df["route_id"], routes_df["route_short_name"]))
    gtfs_trip_ids = set(trips_df["trip_id"])

    rows: list[dict[str, Any]] = []
    entities = tu_json.get("entity", [])
    for ent in entities:
        tu = ent.get("tripUpdate", {})
        trip_info = tu.get("trip", {})
        trip_id = str(trip_info.get("tripId", "")).strip()
        if not trip_id:
            continue
        sched_rel = str(trip_info.get("scheduleRelationship", "SCHEDULED")).strip() or "SCHEDULED"
        delay_raw = tu.get("delay")
        delay_sec = int(delay_raw) if delay_raw is not None else np.nan
        delay_min = delay_sec / 60.0 if pd.notna(delay_sec) else np.nan

        stus = tu.get("stopTimeUpdate", []) or []
        skipped_stops = [
            str(s.get("stopId", "")).strip()
            for s in stus
            if s.get("scheduleRelationship") == "SKIPPED"
        ]
        first_stop_id = str(stus[0].get("stopId", "")).strip() if stus else ""
        rt_wc = str(tu.get("vehicle", {}).get("wheelchairAccessible", "")).strip()

        route_id = trip_route_map.get(trip_id, "")
        is_madrid = bool(
            route_id.startswith(MADRID_ROUTE_PREFIX) or trip_id.startswith("10")
        )
        nuc_trip_prefix = nucleus_prefix[:2]
        is_nucleus = bool(
            route_id.startswith(nucleus_prefix) or trip_id.startswith(nuc_trip_prefix)
        )
        rows.append(
            {
                "entity_id": str(ent.get("id", "")).strip(),
                "trip_id": trip_id,
                "route_id": route_id,
                "route_short_name": route_short_map.get(route_id, ""),
                "is_madrid": is_madrid,
                "is_nucleus": is_nucleus,
                "in_gtfs_today": trip_id in gtfs_trip_ids,
                "schedule_relationship": sched_rel,
                "is_canceled": sched_rel == "CANCELED",
                "delay_sec": delay_sec,
                "delay_min": delay_min,
                "stop_update_count": len(stus),
                "first_stop_id": first_stop_id,
                "skipped_stops": skipped_stops,
                "has_skipped_stops": len(skipped_stops) > 0,
                "rt_wheelchair": rt_wc,
                "gtfs_wheelchair": trip_wc_map.get(trip_id, ""),
            }
        )

    df = pd.DataFrame(rows)
    if df.empty:
        return df, len(entities)
    df = (
        df.sort_values(by=["is_canceled", "stop_update_count"], ascending=[False, False])
        .drop_duplicates(subset=["trip_id"], keep="first")
        .reset_index(drop=True)
    )
    return df, len(entities)


def parse_vehicle_positions_df(
    vp_json: dict[str, Any],
    trips_df: pd.DataFrame,
    routes_df: pd.DataFrame,
    nucleus_prefix: str = MADRID_ROUTE_PREFIX,
) -> tuple[pd.DataFrame, int]:
    """Convierte vehicle_positions.json en DataFrame con extracción de vía PLATF.(n)."""
    trip_route_map = dict(zip(trips_df["trip_id"], trips_df["route_id"]))
    route_short_map = dict(zip(routes_df["route_id"], routes_df["route_short_name"]))
    gtfs_trip_ids = set(trips_df["trip_id"])

    rows: list[dict[str, Any]] = []
    entities = vp_json.get("entity", [])
    for ent in entities:
        v = ent.get("vehicle", {})
        trip_id = str(v.get("trip", {}).get("tripId", "")).strip()
        veh_meta = v.get("vehicle", {})
        label = str(veh_meta.get("label", "")).strip()
        m_platf = PLATF_RE.search(label)
        platform = m_platf.group(1).strip() if m_platf else ""
        route_id = trip_route_map.get(trip_id, "")
        is_madrid = bool(
            route_id.startswith(MADRID_ROUTE_PREFIX) or trip_id.startswith("10")
        )
        nuc_trip_prefix = nucleus_prefix[:2]
        is_nucleus = bool(
            route_id.startswith(nucleus_prefix) or trip_id.startswith(nuc_trip_prefix)
        )
        pos = v.get("position", {})
        rows.append(
            {
                "entity_id": str(ent.get("id", "")).strip(),
                "trip_id": trip_id,
                "route_id": route_id,
                "route_short_name": route_short_map.get(route_id, ""),
                "is_madrid": is_madrid,
                "is_nucleus": is_nucleus,
                "in_gtfs_today": trip_id in gtfs_trip_ids,
                "vehicle_id": str(veh_meta.get("id", "")).strip(),
                "label": label,
                "platform": platform,
                "has_platform": bool(platform),
                "current_status": str(v.get("currentStatus", "")).strip(),
                "stop_id": str(v.get("stopId", "")).strip(),
                "latitude": pos.get("latitude"),
                "longitude": pos.get("longitude"),
                "timestamp_unix": int(v["timestamp"]) if v.get("timestamp") else np.nan,
            }
        )

    df = pd.DataFrame(rows)
    if df.empty:
        return df, len(entities)
    df = df.drop_duplicates(subset=["trip_id"], keep="first").reset_index(drop=True)
    return df, len(entities)


def classify_alert_category(text: str) -> str:
    """Clasifica determinísticamente un aviso de Renfe según su contenido textual."""
    n = strip_accents_lower(text)
    if any(
        kw in n
        for kw in [
            "ascensor",
            "igogailu",
            "escalera mecanica",
            "eskailera",
            "no es accesible",
            "inaccesible",
            "no garantiza accesibilidad",
            "no habilitado para pmr",
        ]
    ):
        return "Ascensor / accesibilidad"
    if any(
        kw in n
        for kw in [
            "obras",
            "plan alternativo",
            "servicio por autobus",
            "servicio alternativo",
            "suspendido",
            "interrumpida",
            "modifican su horario",
            "acceso principal",
            "acceso a la estacion",
        ]
    ):
        return "Obras / servicio alternativo"
    if any(
        kw in n
        for kw in [
            "demora",
            "retraso",
            "no presta servicio",
            "suprimid",
            "incidencia en la infraestructura",
            "incidencia operativa",
            "transbordo",
        ]
    ):
        return "Retraso / supresión puntual"
    return "Otros avisos informativos"


def parse_alerts_df(
    al_json: dict[str, Any],
    madrid_stop_ids: set[str],
    nucleus_stop_ids: set[str] | None = None,
    nucleus_prefix: str = MADRID_ROUTE_PREFIX,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Construye DataFrame de avisos únicos (deduplicados por id preservando entidades)."""
    entities = al_json.get("entity", [])
    raw_ids = [str(e.get("id", "")).strip() for e in entities]
    id_counts = Counter(raw_ids)
    duplicate_ids = sorted([k for k, v in id_counts.items() if v > 1])

    grouped: dict[str, dict[str, Any]] = {}
    has_end_count = 0
    has_cause_count = 0
    has_effect_count = 0
    langs_declared: set[str] = set()

    for ent in entities:
        aid = str(ent.get("id", "")).strip()
        alert = ent.get("alert", {})
        periods = alert.get("activePeriod", []) or []
        if any("end" in p for p in periods):
            has_end_count += 1
        if "cause" in alert:
            has_cause_count += 1
        if "effect" in alert:
            has_effect_count += 1

        start_ts = int(periods[0]["start"]) if periods and periods[0].get("start") else None
        ies = alert.get("informedEntity", []) or []
        sids = [str(x["stopId"]).strip() for x in ies if x.get("stopId")]
        rids = [str(x["routeId"]).strip() for x in ies if x.get("routeId")]

        translations = alert.get("descriptionText", {}).get("translation", []) or []
        texts = []
        for tr in translations:
            if tr.get("language"):
                langs_declared.add(str(tr["language"]).strip())
            txt = str(tr.get("text", "")).strip()
            if txt:
                texts.append(txt)

        if aid not in grouped:
            grouped[aid] = {
                "id": aid,
                "occurrences": id_counts[aid],
                "start_ts": start_ts,
                "stop_ids": [],
                "route_ids": [],
                "texts": [],
            }
        rec = grouped[aid]
        for s in sids:
            if s not in rec["stop_ids"]:
                rec["stop_ids"].append(s)
        for r in rids:
            if r not in rec["route_ids"]:
                rec["route_ids"].append(r)
        for t in texts:
            if t not in rec["texts"]:
                rec["texts"].append(t)

    rows: list[dict[str, Any]] = []
    for aid, rec in grouped.items():
        start_dt = unix_to_madrid(rec["start_ts"])
        joined_text = " | ".join(rec["texts"])
        text_primary = rec["texts"][0] if rec["texts"] else ""
        is_madrid = any(r.startswith(MADRID_ROUTE_PREFIX) for r in rec["route_ids"]) or any(
            s in madrid_stop_ids for s in rec["stop_ids"]
        )
        nuc_stops = nucleus_stop_ids if nucleus_stop_ids is not None else madrid_stop_ids
        is_nucleus = any(r.startswith(nucleus_prefix) for r in rec["route_ids"]) or any(
            s in nuc_stops for s in rec["stop_ids"]
        )
        rows.append(
            {
                "id": aid,
                "occurrences": rec["occurrences"],
                "start_ts": rec["start_ts"],
                "start_madrid": start_dt,
                "start_str": start_dt.strftime("%Y-%m-%d %H:%M") if start_dt else "-",
                "stop_ids": rec["stop_ids"],
                "route_ids": rec["route_ids"],
                "n_stops": len(rec["stop_ids"]),
                "n_routes": len(rec["route_ids"]),
                "is_madrid": is_madrid,
                "is_nucleus": is_nucleus,
                "category": classify_alert_category(joined_text),
                "text_primary": text_primary,
                "text_all": joined_text,
            }
        )

    df = pd.DataFrame(rows)
    stats = {
        "raw_count": len(entities),
        "unique_count": len(df),
        "duplicate_ids": duplicate_ids,
        "has_end_count": has_end_count,
        "has_cause_count": has_cause_count,
        "has_effect_count": has_effect_count,
        "langs_declared": sorted(langs_declared),
    }
    return df, stats


def load_dataset(
    data_dir: str | pathlib.Path = "data",
    use_frozen: bool = True,
    service_date: str = "2026-12-14",
    nucleus_prefix: str = MADRID_ROUTE_PREFIX,
    nucleus_name: str = "Cercanías Madrid",
    nucleus_short: str = "Madrid",
) -> dict[str, Any]:
    """Carga los conjuntos de datos reales (captura reproducible por defecto o en directo)."""
    data_path = pathlib.Path(data_dir)
    meta_file = data_path / "capture_metadata.json"
    meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}

    gtfs_zip = data_path / f"gtfs_{service_date}.zip"
    if not gtfs_zip.exists():
        raise FileNotFoundError(f"No se encuentra el GTFS en {gtfs_zip}")
    gtfs = _load_frozen_gtfs(gtfs_zip, service_date=service_date, nucleus_prefix=nucleus_prefix)

    mode = "captura_reproducible"
    fallback_reason = ""
    if use_frozen:
        al_json = json.loads((data_path / f"alerts_{service_date}.json").read_text(encoding="utf-8"))
        tu_json = json.loads((data_path / f"trip_updates_{service_date}.json").read_text(encoding="utf-8"))
        vp_json = json.loads((data_path / f"vehicle_positions_{service_date}.json").read_text(encoding="utf-8"))
    else:
        try:
            al_json = _fetch_live_json(URLS["alerts"], timeout=15)
            tu_json = _fetch_live_json(URLS["trip_updates"], timeout=15)
            vp_json = _fetch_live_json(URLS["vehicle_positions"], timeout=15)
            mode = "tiempo_real_en_vivo"
        except Exception as exc:
            fallback_reason = str(exc)
            al_json = json.loads((data_path / f"alerts_{service_date}.json").read_text(encoding="utf-8"))
            tu_json = json.loads((data_path / f"trip_updates_{service_date}.json").read_text(encoding="utf-8"))
            vp_json = json.loads((data_path / f"vehicle_positions_{service_date}.json").read_text(encoding="utf-8"))
            mode = "captura_reproducible_fallback"

    tu_df, tu_raw_count = parse_trip_updates_df(
        tu_json, gtfs["trips"], gtfs["routes"], nucleus_prefix=nucleus_prefix
    )
    vp_df, vp_raw_count = parse_vehicle_positions_df(
        vp_json, gtfs["trips"], gtfs["routes"], nucleus_prefix=nucleus_prefix
    )
    alerts_df, alerts_stats = parse_alerts_df(
        al_json,
        gtfs["madrid_stop_ids"],
        nucleus_stop_ids=gtfs["nucleus_stop_ids"],
        nucleus_prefix=nucleus_prefix,
    )

    feed_ts = {
        "alerts": unix_to_madrid(al_json.get("header", {}).get("timestamp")),
        "trip_updates": unix_to_madrid(tu_json.get("header", {}).get("timestamp")),
        "vehicle_positions": unix_to_madrid(vp_json.get("header", {}).get("timestamp")),
    }
    capture_dt_madrid = max(
        [t for t in feed_ts.values() if t is not None],
        default=dt.datetime.now(MADRID_TZ),
    )

    return {
        "mode": mode,
        "fallback_reason": fallback_reason,
        "service_date": service_date,
        "data_dir": str(data_path),
        "nucleus_prefix": nucleus_prefix,
        "nucleus_name": nucleus_name,
        "nucleus_short": nucleus_short,
        "metadata": meta,
        "feed_timestamps": feed_ts,
        "capture_dt_madrid": capture_dt_madrid,
        "capture_str": capture_dt_madrid.strftime("%d/%m/%Y %H:%M:%S %Z"),
        "capture_hhmm": capture_dt_madrid.strftime("%H:%M"),
        "gtfs": gtfs,
        "trip_updates_df": tu_df,
        "trip_updates_raw_count": tu_raw_count,
        "vehicle_positions_df": vp_df,
        "vehicle_positions_raw_count": vp_raw_count,
        "alerts_df": alerts_df,
        "alerts_stats": alerts_stats,
    }


def audit_data_quality(dataset: dict[str, Any]) -> pd.DataFrame:
    """Genera una tabla de auditoría técnica y calidad de todas las fuentes cargadas."""
    gtfs = dataset["gtfs"]
    tu_df = dataset["trip_updates_df"]
    vp_df = dataset["vehicle_positions_df"]
    al_df = dataset["alerts_df"]
    al_st = dataset["alerts_stats"]

    tu_match = int(tu_df["in_gtfs_today"].sum()) if not tu_df.empty else 0
    vp_match = int(vp_df["in_gtfs_today"].sum()) if not vp_df.empty else 0
    vp_platf = int(vp_df["has_platform"].sum()) if not vp_df.empty else 0
    vp_zero_stop = int((vp_df["stop_id"] == "00000").sum()) if not vp_df.empty else 0
    tu_neg_delay = int((tu_df["delay_sec"].dropna() < 0).sum()) if not tu_df.empty else 0
    tu_skipped = int(tu_df["has_skipped_stops"].sum()) if not tu_df.empty else 0
    oldest_alert = (
        al_df["start_madrid"].min().strftime("%Y-%m-%d")
        if not al_df.empty and al_df["start_madrid"].notna().any()
        else "-"
    )

    rows = [
        {
            "Fuente": "GTFS Horarios (Cercanías)",
            "Registros brutos": f"{len(gtfs['trips']):,} viajes, {len(gtfs['stop_times']):,} pasos",
            "Únicos / Deduplicados": f"{len(gtfs['routes'])} líneas, {len(gtfs['stops'])} paradas",
            "Duplicados": f"0 (filtrado al {dataset['service_date']})",
            "Ausentes / Limitaciones detectadas": (
                f"{int((gtfs['trips']['trip_headsign'] == '').sum()):,} viajes sin trip_headsign. "
                "No incluye la vía de cada tren"
            ),
        },
        {
            "Fuente": "GTFS-RT trip_updates",
            "Registros brutos": f"{dataset['trip_updates_raw_count']:,}",
            "Únicos / Deduplicados": f"{len(tu_df):,} trip_id",
            "Duplicados": f"{dataset['trip_updates_raw_count'] - len(tu_df)}",
            "Ausentes / Limitaciones detectadas": (
                f"Cruce con el GTFS: {tu_match}/{len(tu_df)} ({tu_match / max(len(tu_df), 1) * 100:.0f} %). "
                f"{tu_neg_delay} retrasos negativos (adelantos), {tu_skipped} con paradas SKIPPED"
            ),
        },
        {
            "Fuente": "GTFS-RT vehicle_positions",
            "Registros brutos": f"{dataset['vehicle_positions_raw_count']:,}",
            "Únicos / Deduplicados": f"{len(vp_df):,} trenes",
            "Duplicados": f"{dataset['vehicle_positions_raw_count'] - len(vp_df)}",
            "Ausentes / Limitaciones detectadas": (
                f"Cruce con el GTFS: {vp_match}/{len(vp_df)}. Vía PLATF.(n) solo en {vp_platf}/{len(vp_df)} "
                f"({str(round(vp_platf / len(vp_df) * 100, 1)).replace('.', ',')} %), {vp_zero_stop} registro stopId=00000"
            ),
        },
        {
            "Fuente": "GTFS-RT alerts",
            "Registros brutos": f"{al_st['raw_count']:,}",
            "Únicos / Deduplicados": f"{al_st['unique_count']:,} id únicos",
            "Duplicados": f"{al_st['raw_count'] - al_st['unique_count']} ({', '.join(al_st['duplicate_ids']) or 'ninguno'})",
            "Ausentes / Limitaciones detectadas": (
                f"{al_st['has_end_count']}/{al_st['raw_count']} con fecha de fin, {al_st['has_cause_count']} con causa y {al_st['has_effect_count']} con efecto. "
                f"Texto libre, a veces en otra lengua aunque se marque como 'es'. Aviso más antiguo: {oldest_alert}"
            ),
        },
    ]
    return pd.DataFrame(rows)


def _compute_scope_kpis(
    tu_sub: pd.DataFrame,
    vp_sub: pd.DataFrame,
    al_sub: pd.DataFrame,
    al_raw_scope: int | None,
    gtfs_trips_count: int,
    label: str,
) -> dict[str, Any]:
    tu_obs = len(tu_sub)
    canceled = int(tu_sub["is_canceled"].sum()) if tu_obs else 0
    sched_df = tu_sub[~tu_sub["is_canceled"]].copy() if tu_obs else pd.DataFrame()
    sched_obs = len(sched_df)
    delays_valid = sched_df["delay_sec"].dropna() if sched_obs else pd.Series(dtype=float)
    ge5 = int((delays_valid >= 300).sum())
    pct_over_tu = (ge5 / tu_obs * 100.0) if tu_obs else 0.0
    pct_over_sched = (ge5 / len(delays_valid) * 100.0) if len(delays_valid) else 0.0

    delays_min = delays_valid / 60.0
    median_min = float(delays_min.median()) if len(delays_min) else 0.0
    p90_min = float(np.percentile(delays_min, 90)) if len(delays_min) else 0.0
    max_min = float(delays_min.max()) if len(delays_min) else 0.0

    vp_obs = len(vp_sub)
    vp_platf = int(vp_sub["has_platform"].sum()) if vp_obs else 0

    return {
        "ambito": label,
        "avisos_distintos": len(al_sub),
        "avisos_brutos": al_raw_scope if al_raw_scope is not None else len(al_sub),
        "avisos_ascensor": int((al_sub["category"] == "Ascensor / accesibilidad").sum()) if len(al_sub) else 0,
        "trenes_programados_dia": gtfs_trips_count,
        "trenes_observados_tu": tu_obs,
        "trenes_observados_vp": vp_obs,
        "vp_con_via": vp_platf,
        "trenes_en_circulacion_tu": len(delays_valid),
        "retraso_ge_5min": ge5,
        "cancelados": canceled,
        "pct_retraso_sobre_tu": pct_over_tu,
        "pct_retraso_sobre_circ": pct_over_sched,
        "mediana_retraso_min": median_min,
        "p90_retraso_min": p90_min,
        "max_retraso_min": max_min,
    }


def compute_network_kpis(dataset: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Calcula dinámicamente los indicadores para toda la red y para el núcleo seleccionado."""
    gtfs_trips = dataset["gtfs"]["trips"]
    tu_df = dataset["trip_updates_df"]
    vp_df = dataset["vehicle_positions_df"]
    al_df = dataset["alerts_df"]
    nuc_name = dataset.get("nucleus_name", "Cercanías Madrid")
    nuc_prefix = dataset.get("nucleus_prefix", MADRID_ROUTE_PREFIX)
    nuc_short = dataset.get("nucleus_short", "Madrid")
    col = "is_nucleus" if "is_nucleus" in tu_df.columns else "is_madrid"

    all_kpis = _compute_scope_kpis(
        tu_sub=tu_df,
        vp_sub=vp_df,
        al_sub=al_df,
        al_raw_scope=dataset["alerts_stats"]["raw_count"],
        gtfs_trips_count=len(gtfs_trips),
        label="Todos los núcleos de Cercanías",
    )
    nuc_kpis = _compute_scope_kpis(
        tu_sub=tu_df[tu_df[col]],
        vp_sub=vp_df[vp_df[col]],
        al_sub=al_df[al_df[col]],
        al_raw_scope=None,
        gtfs_trips_count=int(gtfs_trips[col].sum()),
        label=nuc_name,
    )
    nuc_kpis["prefix"] = nuc_prefix
    nuc_kpis["short_name"] = nuc_short
    return {"todos": all_kpis, "nucleo": nuc_kpis, "madrid": nuc_kpis}


def compute_delay_distribution(
    tu_df: pd.DataFrame,
    nucleus_name: str = "Cercanías Madrid",
) -> pd.DataFrame:
    """Resume la distribución de retrasos por tramos para Todos los núcleos y el núcleo activo."""
    col = "is_nucleus" if "is_nucleus" in tu_df.columns else "is_madrid"
    rows: list[dict[str, Any]] = []
    for scope_name, sub in [
        ("Todos los núcleos", tu_df[~tu_df["is_canceled"]]),
        (nucleus_name, tu_df[(~tu_df["is_canceled"]) & (tu_df[col])]),
    ]:
        valid = sub["delay_sec"].dropna()
        total = len(valid)
        for label, lo, hi in DELAY_BUCKETS:
            cnt = int(((valid >= lo) & (valid <= hi)).sum())
            rows.append(
                {
                    "ambito": scope_name,
                    "tramo": label,
                    "trenes": cnt,
                    "porcentaje": (cnt / total * 100.0) if total else 0.0,
                }
            )
    return pd.DataFrame(rows)
