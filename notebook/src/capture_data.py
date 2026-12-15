"""Script de captura reproducible de los feeds GTFS y GTFS-RT oficiales de Renfe.

Descarga los tres feeds en tiempo real sin modificar y extrae del GTFS completo de
Cercanías únicamente los servicios vigentes en la fecha objetivo (2026-12-14)
para todos los núcleos, eliminando espacios de relleno y manteniendo los
identificadores como texto con ceros iniciales.

Prototipo no oficial. Origen de los datos: Renfe Operadora (Data Renfe, CC BY 4.0).
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import pathlib
import urllib.request
import zipfile
from zoneinfo import ZoneInfo

MADRID_TZ = ZoneInfo("Europe/Madrid")

URLS = {
    "alerts": "https://gtfsrt.renfe.com/alerts.json",
    "trip_updates": "https://gtfsrt.renfe.com/trip_updates.json",
    "vehicle_positions": "https://gtfsrt.renfe.com/vehicle_positions.json",
    "gtfs": "https://ssl.renfe.com/ftransit/Fichero_CER_FOMENTO/fomento_transit.zip",
}

WEEKDAY_COLS = [
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
]


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _download_bytes(url: str, timeout: int = 30) -> tuple[bytes, dict[str, str]]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "OtraVia/1.0"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        headers = {
            "last_modified": resp.headers.get("Last-Modified", ""),
            "etag": resp.headers.get("ETag", ""),
            "content_type": resp.headers.get("Content-Type", ""),
        }
    return raw, headers


def _iter_clean_csv(zf: zipfile.ZipFile, filename: str):
    """Lee un CSV del GTFS recortando espacios de relleno en cabeceras y valores."""
    with zf.open(filename) as fh:
        reader = csv.reader(io.TextIOWrapper(fh, encoding="utf-8-sig", newline=""))
        header = [col.strip() for col in next(reader)]
        for row in reader:
            if not row:
                continue
            cleaned = [val.strip() for val in row]
            if len(cleaned) < len(header):
                cleaned.extend([""] * (len(header) - len(cleaned)))
            yield header, dict(zip(header, cleaned))


def _write_clean_csv_to_zip(
    out_zf: zipfile.ZipFile,
    filename: str,
    header: list[str],
    rows: list[dict[str, str]],
) -> None:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow([row.get(col, "") for col in header])
    out_zf.writestr(filename, buf.getvalue().encode("utf-8"))


def build_filtered_gtfs(
    raw_gtfs_bytes: bytes,
    out_zip_path: pathlib.Path,
    service_date: str = "20261214",
) -> dict[str, int]:
    """Filtra el GTFS de Cercanías a los servicios activos en `service_date`."""
    target_date = dt.datetime.strptime(service_date, "%Y%m%d").date()
    weekday_col = WEEKDAY_COLS[target_date.weekday()]

    stats: dict[str, int] = {}
    with zipfile.ZipFile(io.BytesIO(raw_gtfs_bytes), "r") as in_zf:
        # 1. calendar.txt -> servicios activos en la fecha objetivo
        cal_header: list[str] = []
        cal_rows_all = 0
        cal_rows_kept: list[dict[str, str]] = []
        active_services: set[str] = set()
        for hdr, row in _iter_clean_csv(in_zf, "calendar.txt"):
            cal_header = hdr
            cal_rows_all += 1
            if (
                row.get("start_date", "") <= service_date <= row.get("end_date", "")
                and row.get(weekday_col) == "1"
            ):
                active_services.add(row["service_id"])
                cal_rows_kept.append(row)
        stats["calendar_raw"] = cal_rows_all
        stats["calendar_kept"] = len(cal_rows_kept)

        # 2. trips.txt -> viajes de los servicios activos
        trips_header: list[str] = []
        trips_raw = 0
        trips_kept: list[dict[str, str]] = []
        active_trip_ids: set[str] = set()
        for hdr, row in _iter_clean_csv(in_zf, "trips.txt"):
            trips_header = hdr
            trips_raw += 1
            if row.get("service_id") in active_services:
                active_trip_ids.add(row["trip_id"])
                trips_kept.append(row)
        stats["trips_raw"] = trips_raw
        stats["trips_kept"] = len(trips_kept)

        # 3. stop_times.txt -> pasos de los viajes activos
        st_header: list[str] = []
        st_raw = 0
        st_kept: list[dict[str, str]] = []
        for hdr, row in _iter_clean_csv(in_zf, "stop_times.txt"):
            st_header = hdr
            st_raw += 1
            if row.get("trip_id") in active_trip_ids:
                st_kept.append(row)
        stats["stop_times_raw"] = st_raw
        stats["stop_times_kept"] = len(st_kept)

        # 4. El resto de tablas, que son pequeñas, se copian enteras y limpias
        direct_tables: dict[str, tuple[list[str], list[dict[str, str]]]] = {}
        for tbl in ["agency.txt", "routes.txt", "stops.txt", "transfers.txt"]:
            if tbl not in in_zf.namelist():
                continue
            t_hdr: list[str] = []
            t_rows: list[dict[str, str]] = []
            for hdr, row in _iter_clean_csv(in_zf, tbl):
                t_hdr = hdr
                t_rows.append(row)
            direct_tables[tbl] = (t_hdr, t_rows)
            stats[f"{tbl.replace('.txt', '')}_rows"] = len(t_rows)

    with zipfile.ZipFile(out_zip_path, "w", compression=zipfile.ZIP_DEFLATED) as out_zf:
        for tbl, (t_hdr, t_rows) in direct_tables.items():
            _write_clean_csv_to_zip(out_zf, tbl, t_hdr, t_rows)
        _write_clean_csv_to_zip(out_zf, "calendar.txt", cal_header, cal_rows_kept)
        _write_clean_csv_to_zip(out_zf, "trips.txt", trips_header, trips_kept)
        _write_clean_csv_to_zip(out_zf, "stop_times.txt", st_header, st_kept)

    return stats


def capture_all(
    output_dir: pathlib.Path,
    service_date_iso: str = "2026-12-14",
    raw_gtfs_cache: pathlib.Path | None = None,
) -> dict:
    """Captura feeds GTFS-RT y genera GTFS filtrado + metadatos de auditoría."""
    output_dir.mkdir(parents=True, exist_ok=True)
    service_date_compact = service_date_iso.replace("-", "")

    captured_utc = dt.datetime.now(dt.timezone.utc)
    captured_madrid = captured_utc.astimezone(MADRID_TZ)

    metadata: dict = {
        "service_date": service_date_iso,
        "captured_at_utc": captured_utc.isoformat(),
        "captured_at_madrid": captured_madrid.isoformat(),
        "attribution": "Prototipo no oficial. Origen de los datos: Renfe Operadora (Data Renfe, CC BY 4.0)",
        "feeds": {},
    }

    for key in ["alerts", "trip_updates", "vehicle_positions"]:
        raw_bytes, headers = _download_bytes(URLS[key], timeout=30)
        dest = output_dir / f"{key}_{service_date_iso}.json"
        dest.write_bytes(raw_bytes)
        parsed = json.loads(raw_bytes.decode("utf-8"))
        hdr_ts = int(parsed["header"]["timestamp"])
        hdr_utc = dt.datetime.fromtimestamp(hdr_ts, tz=dt.timezone.utc)
        hdr_madrid = hdr_utc.astimezone(MADRID_TZ)
        metadata["feeds"][key] = {
            "url": URLS[key],
            "file": dest.name,
            "bytes": len(raw_bytes),
            "sha256": _sha256(raw_bytes),
            "entity_count": len(parsed.get("entity", [])),
            "header_timestamp_unix": hdr_ts,
            "header_timestamp_utc": hdr_utc.isoformat(),
            "header_timestamp_madrid": hdr_madrid.isoformat(),
            "http_headers": headers,
        }

    gtfs_raw_bytes, gtfs_headers = _download_bytes(URLS["gtfs"], timeout=60)
    if raw_gtfs_cache is not None:
        raw_gtfs_cache.parent.mkdir(parents=True, exist_ok=True)
        raw_gtfs_cache.write_bytes(gtfs_raw_bytes)

    gtfs_dest = output_dir / f"gtfs_{service_date_iso}.zip"
    gtfs_stats = build_filtered_gtfs(
        gtfs_raw_bytes, gtfs_dest, service_date=service_date_compact
    )
    metadata["feeds"]["gtfs"] = {
        "url": URLS["gtfs"],
        "file": gtfs_dest.name,
        "raw_zip_bytes": len(gtfs_raw_bytes),
        "raw_zip_sha256": _sha256(gtfs_raw_bytes),
        "filtered_zip_bytes": gtfs_dest.stat().st_size,
        "filtered_zip_sha256": _sha256(gtfs_dest.read_bytes()),
        "http_headers": gtfs_headers,
        "stats": gtfs_stats,
    }

    meta_path = output_dir / "capture_metadata.json"
    meta_path.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description="Descarga GTFS y GTFS-RT de Renfe")
    parser.add_argument(
        "--output-dir",
        type=pathlib.Path,
        default=pathlib.Path("data"),
        help="Directorio de salida para los datos capturados",
    )
    parser.add_argument(
        "--date",
        default="2026-12-14",
        help="Fecha de servicio YYYY-MM-DD (por defecto 2026-12-14)",
    )
    parser.add_argument(
        "--raw-gtfs-cache",
        type=pathlib.Path,
        default=pathlib.Path("/tmp/fomento_transit_raw.zip"),
        help="Ruta temporal donde guardar el ZIP bruto completo",
    )
    args = parser.parse_args()
    meta = capture_all(
        output_dir=args.output_dir,
        service_date_iso=args.date,
        raw_gtfs_cache=args.raw_gtfs_cache,
    )
    print(json.dumps(meta, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
