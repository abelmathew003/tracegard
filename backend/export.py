"""Dataset export engine for CSV, JSON, metadata dictionary, and disk snapshots."""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Tuple

from database import PROJECT_ROOT, fetch_all_rows
from models import DATASET_VERSION
from preprocessing import (
    preprocess_browser_records,
    preprocess_keyboard_records,
    preprocess_mouse_records,
)

DATASET_DIR = PROJECT_ROOT / "dataset"

EXPORT_COLUMNS: Dict[str, List[str]] = {
    "sessions": [
        "session_id",
        "participant_id",
        "session_type",
        "session_label",
        "simulation_type",
        "data_origin",
        "consent_given",
        "age_confirmed",
        "start_time",
        "end_time",
        "duration",
        "completion_status",
        "mouse_event_count",
        "click_count",
        "keyboard_event_count",
        "scroll_event_count",
        "browser_event_count",
        "total_interactions",
        "quality_status",
        "quality_warnings",
        "created_at",
    ],
    "mouse_events": [
        "event_id",
        "session_id",
        "task_id",
        "timestamp",
        "time_diff",
        "x_position",
        "y_position",
        "event_type",
        "movement_distance",
        "speed",
        "acceleration",
        "jerk",
        "direction",
        "curvature",
        "click_interval",
        "scroll_delta_y",
        "label",
        "simulation_type",
        "data_origin",
        "created_at",
    ],
    "keyboard_events": [
        "event_id",
        "session_id",
        "task_id",
        "timestamp",
        "event_type",
        "key_hold_duration",
        "key_interval",
        "pause_duration",
        "label",
        "simulation_type",
        "data_origin",
        "created_at",
    ],
    "browser_events": [
        "event_id",
        "session_id",
        "task_id",
        "timestamp",
        "event_type",
        "element_type",
        "scroll_distance",
        "scroll_speed",
        "click_interval",
        "interaction_duration",
        "sequence_index",
        "label",
        "simulation_type",
        "data_origin",
        "created_at",
    ],
    "extracted_features": [
        "session_id",
        "average_speed",
        "maximum_speed",
        "speed_std",
        "average_acceleration",
        "average_jerk",
        "average_curvature",
        "average_click_interval",
        "average_key_hold_duration",
        "average_typing_interval",
        "typing_speed_cpm",
        "average_pause_duration",
        "typing_rhythm_std",
        "scroll_frequency",
        "average_scroll_speed",
        "session_duration",
        "mouse_event_count",
        "click_count",
        "keyboard_event_count",
        "browser_event_count",
        "scroll_event_count",
        "total_interactions",
        "simulation_type",
        "data_origin",
        "quality_status",
        "quality_warnings",
        "label",
        "processed_at",
    ],
    "all_raw": [
        "modality",
        "event_id",
        "session_id",
        "task_id",
        "timestamp",
        "event_type",
        "x_position",
        "y_position",
        "time_diff",
        "movement_distance",
        "speed",
        "acceleration",
        "jerk",
        "direction",
        "curvature",
        "click_interval",
        "scroll_delta_y",
        "key_hold_duration",
        "key_interval",
        "pause_duration",
        "element_type",
        "scroll_distance",
        "scroll_speed",
        "interaction_duration",
        "sequence_index",
        "label",
        "simulation_type",
        "data_origin",
        "created_at",
    ],
}

DATASET_METADATA: Dict[str, Any] = {
    "project": "TRACEGUARD — Multimodal Behavioural Intelligence for Real-Time Bot Detection",
    "dataset_version": DATASET_VERSION,
    "generated_at": None,
    "privacy_guarantee": (
        "No names, email addresses, passwords, key characters, key codes, or browsing history "
        "are collected or stored. Keyboard telemetry captures timing intervals only."
    ),
    "ml_splitting_guidance": (
        "Always split datasets by 'session_id' (e.g., GroupKFold or StratifiedGroupKFold on "
        "session_id / participant_id) to prevent data leakage. Never normalize raw events "
        "before splitting; fit scalers strictly on training folds."
    ),
    "labels": {
        "HUMAN": "Real human participant who provided informed 18+ consent and completed interaction tasks.",
        "BOT": "Controlled automated browser bot simulation executed via Playwright with explicit simulation_type.",
    },
    "data_origins": {
        "REAL_HUMAN": "Human participant browser session.",
        "SCRIPTED_BOT": "Automated Playwright Chromium bot script interacting with the same UI tasks.",
        "SYNTHETIC": "Reserved for synthetic/augmented samples (not mixed with REAL_HUMAN).",
    },
    "missing_value_handling": (
        "Raw event tables preserve original records untouched. During preprocessing/feature extraction, "
        "non-finite or negative timestamps and out-of-bounds coordinates are filtered in the processed "
        "view; click_interval and first-key intervals are empty/NaN when undefined; missing feature metrics "
        "for empty modalities default to 0.0 and are accompanied by quality_warnings."
    ),
    "feature_definitions": [
        {"name": "session_id", "table": "all", "unit": "UUID string", "description": "Unique session identifier for leak-free train/test grouping."},
        {"name": "timestamp", "table": "raw_events", "unit": "ms", "description": "Event timestamp in milliseconds relative to session start."},
        {"name": "time_diff", "table": "mouse_events", "unit": "ms", "description": "Elapsed time since previous mouse sample."},
        {"name": "x_position", "table": "mouse_events", "unit": "px", "description": "Horizontal pointer coordinate inside viewport."},
        {"name": "y_position", "table": "mouse_events", "unit": "px", "description": "Vertical pointer coordinate inside viewport."},
        {"name": "movement_distance", "table": "mouse_events", "unit": "px", "description": "Euclidean displacement from previous mouse sample."},
        {"name": "speed", "table": "mouse_events", "unit": "px/s", "description": "Instantaneous pointer velocity."},
        {"name": "acceleration", "table": "mouse_events", "unit": "px/s^2", "description": "Rate of change of pointer velocity."},
        {"name": "jerk", "table": "mouse_events", "unit": "px/s^3", "description": "Rate of change of acceleration."},
        {"name": "direction", "table": "mouse_events", "unit": "radians", "description": "Pointer movement angle atan2(dy, dx) in [-pi, pi]."},
        {"name": "curvature", "table": "mouse_events", "unit": "rad/px", "description": "Absolute angular direction change per unit distance."},
        {"name": "key_hold_duration", "table": "keyboard_events", "unit": "ms", "description": "Duration between keydown and matching keyup (anonymous)."},
        {"name": "key_interval", "table": "keyboard_events", "unit": "ms", "description": "Inter-key press interval between consecutive keydowns."},
        {"name": "pause_duration", "table": "keyboard_events", "unit": "ms", "description": "Inter-key interval >= 500 ms indicating cognitive/typing pause."},
        {"name": "scroll_distance", "table": "browser_events", "unit": "px", "description": "Vertical scroll displacement."},
        {"name": "scroll_speed", "table": "browser_events", "unit": "px/s", "description": "Scroll velocity during scroll events."},
        {"name": "interaction_duration", "table": "browser_events", "unit": "ms", "description": "Time spent on task or UI control interaction."},
        {"name": "average_speed", "table": "extracted_features", "unit": "px/s", "description": "Session mean active mouse velocity."},
        {"name": "maximum_speed", "table": "extracted_features", "unit": "px/s", "description": "Session peak mouse velocity."},
        {"name": "average_acceleration", "table": "extracted_features", "unit": "px/s^2", "description": "Mean absolute pointer acceleration."},
        {"name": "average_jerk", "table": "extracted_features", "unit": "px/s^3", "description": "Mean absolute pointer jerk."},
        {"name": "average_curvature", "table": "extracted_features", "unit": "rad/px", "description": "Mean path curvature across movement segments."},
        {"name": "average_click_interval", "table": "extracted_features", "unit": "ms", "description": "Mean interval between consecutive clicks."},
        {"name": "average_key_hold_duration", "table": "extracted_features", "unit": "ms", "description": "Mean key hold duration."},
        {"name": "average_typing_interval", "table": "extracted_features", "unit": "ms", "description": "Mean inter-keystroke interval."},
        {"name": "typing_speed_cpm", "table": "extracted_features", "unit": "keys/min", "description": "Anonymous keydown cadence per minute."},
        {"name": "scroll_frequency", "table": "extracted_features", "unit": "events/s", "description": "Scroll events divided by session duration."},
        {"name": "session_duration", "table": "extracted_features", "unit": "s", "description": "Total active session duration in seconds."},
        {"name": "label", "table": "extracted_features", "unit": "categorical", "description": "Ground-truth class label: HUMAN or BOT."},
    ],
}


def get_metadata_payload() -> Dict[str, Any]:
    """Return complete dataset metadata with current timestamp."""
    payload = dict(DATASET_METADATA)
    payload["generated_at"] = datetime.now(timezone.utc).isoformat()
    return payload


def _filter_sessions(
    label_filter: Literal["ALL", "HUMAN", "BOT"] = "ALL",
    completed_only: bool = False,
) -> List[Dict[str, Any]]:
    filters: Dict[str, Any] = {}
    if label_filter in ("HUMAN", "BOT"):
        filters["session_label"] = label_filter
    if completed_only:
        filters["completion_status"] = "COMPLETED"
    return fetch_all_rows("sessions", filters=filters or None, order_by="created_at", desc=True)


def _attach_session_labels(
    rows: List[Dict[str, Any]],
    sessions_map: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    enriched: List[Dict[str, Any]] = []
    for row in rows:
        sess = sessions_map.get(row["session_id"], {})
        item = dict(row)
        item["label"] = sess.get("session_label", "")
        item["simulation_type"] = sess.get("simulation_type") or ""
        item["data_origin"] = sess.get("data_origin", "")
        enriched.append(item)
    return enriched


def _format_cell(val: Any) -> Any:
    if val is None:
        return ""
    if isinstance(val, (dict, list)):
        return json.dumps(val)
    return val


def build_export_rows(
    dataset_kind: str,
    label_filter: Literal["ALL", "HUMAN", "BOT"] = "ALL",
    completed_only: bool = False,
) -> Tuple[List[str], List[Dict[str, Any]], str]:
    """Return (columns, rows, filename) for the requested dataset scope."""
    if dataset_kind not in EXPORT_COLUMNS:
        raise ValueError(f"Unsupported dataset_kind '{dataset_kind}'.")

    columns = EXPORT_COLUMNS[dataset_kind]
    filename = f"traceguard_{dataset_kind}_{label_filter.lower()}.csv"

    sessions = _filter_sessions(label_filter=label_filter, completed_only=completed_only)
    session_ids = [s["session_id"] for s in sessions]
    sessions_map = {s["session_id"]: s for s in sessions}

    if dataset_kind == "sessions":
        return columns, sessions, filename

    if dataset_kind == "extracted_features":
        filters = {"label": label_filter} if label_filter in ("HUMAN", "BOT") else None
        feats = fetch_all_rows("extracted_features", filters=filters, order_by="processed_at", desc=True)
        if completed_only:
            feats = [f for f in feats if f["session_id"] in sessions_map]
        return columns, feats, filename

    if dataset_kind in ("mouse_events", "keyboard_events", "browser_events"):
        rows = (
            fetch_all_rows(dataset_kind, in_filters={"session_id": session_ids}, order_by="timestamp")
            if session_ids
            else []
        )
        return columns, _attach_session_labels(rows, sessions_map), filename

    if dataset_kind == "all_raw":
        if not session_ids:
            return columns, [], filename
        mouse = _attach_session_labels(
            fetch_all_rows("mouse_events", in_filters={"session_id": session_ids}, order_by="timestamp"),
            sessions_map,
        )
        kbd = _attach_session_labels(
            fetch_all_rows("keyboard_events", in_filters={"session_id": session_ids}, order_by="timestamp"),
            sessions_map,
        )
        br = _attach_session_labels(
            fetch_all_rows("browser_events", in_filters={"session_id": session_ids}, order_by="timestamp"),
            sessions_map,
        )
        for r in mouse:
            r["modality"] = "mouse"
        for r in kbd:
            r["modality"] = "keyboard"
        for r in br:
            r["modality"] = "browser"
        combined = mouse + kbd + br
        combined.sort(key=lambda r: (r.get("session_id", ""), float(r.get("timestamp") or 0.0)))
        return columns, combined, filename

    raise ValueError(f"Unsupported dataset_kind '{dataset_kind}'.")


def rows_to_csv_bytes(columns: List[str], rows: List[Dict[str, Any]]) -> bytes:
    """Serialize column schema + rows cleanly to UTF-8 CSV bytes (always emits header row)."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({col: _format_cell(row.get(col)) for col in columns})
    return buf.getvalue().encode("utf-8")


def build_complete_json_bundle(
    label_filter: Literal["ALL", "HUMAN", "BOT"] = "ALL",
    completed_only: bool = False,
) -> Dict[str, Any]:
    """Build complete structured JSON dataset keeping raw and processed layers distinct."""
    sessions = _filter_sessions(label_filter=label_filter, completed_only=completed_only)
    session_ids = [s["session_id"] for s in sessions]
    sessions_map = {s["session_id"]: s for s in sessions}

    mouse_rows = (
        _attach_session_labels(
            fetch_all_rows("mouse_events", in_filters={"session_id": session_ids}, order_by="timestamp"),
            sessions_map,
        )
        if session_ids
        else []
    )
    kbd_rows = (
        _attach_session_labels(
            fetch_all_rows("keyboard_events", in_filters={"session_id": session_ids}, order_by="timestamp"),
            sessions_map,
        )
        if session_ids
        else []
    )
    browser_rows = (
        _attach_session_labels(
            fetch_all_rows("browser_events", in_filters={"session_id": session_ids}, order_by="timestamp"),
            sessions_map,
        )
        if session_ids
        else []
    )
    feat_filters = {"label": label_filter} if label_filter in ("HUMAN", "BOT") else None
    extracted = fetch_all_rows("extracted_features", filters=feat_filters, order_by="processed_at", desc=True)
    if completed_only:
        extracted = [f for f in extracted if f["session_id"] in sessions_map]

    processed_mouse = preprocess_mouse_records(mouse_rows) if mouse_rows else []
    processed_kbd = preprocess_keyboard_records(kbd_rows) if kbd_rows else []
    processed_browser = preprocess_browser_records(browser_rows) if browser_rows else []

    return {
        "metadata": get_metadata_payload(),
        "filter": {"label": label_filter, "completed_only": completed_only},
        "counts": {
            "sessions": len(sessions),
            "mouse_events": len(mouse_rows),
            "keyboard_events": len(kbd_rows),
            "browser_events": len(browser_rows),
            "extracted_features": len(extracted),
        },
        "sessions": sessions,
        "raw": {
            "mouse_events": mouse_rows,
            "keyboard_events": kbd_rows,
            "browser_events": browser_rows,
        },
        "processed": {
            "mouse_events_cleaned": processed_mouse,
            "keyboard_events_cleaned": processed_kbd,
            "browser_events_cleaned": processed_browser,
            "extracted_features": extracted,
        },
    }


def sync_dataset_to_disk() -> Dict[str, Any]:
    """Write latest raw, processed, human, and bot CSV/JSON snapshots to TraceGuard/dataset/."""
    try:
        for sub in ["raw", "processed", "human", "bot"]:
            (DATASET_DIR / sub).mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return {
            "files_written": 0,
            "paths": [],
            "warning": f"Disk sync is unavailable on read-only serverless filesystem ({exc}). Use the browser CSV/JSON download buttons instead.",
        }

    written_files: List[str] = []

    for kind in ["sessions", "mouse_events", "keyboard_events", "browser_events", "all_raw"]:
        cols, rows, _ = build_export_rows(kind, label_filter="ALL")
        path = DATASET_DIR / "raw" / f"{kind}.csv"
        path.write_bytes(rows_to_csv_bytes(cols, rows))
        written_files.append(str(path))

    cols, feat_rows, _ = build_export_rows("extracted_features", label_filter="ALL")
    feat_path = DATASET_DIR / "processed" / "extracted_features.csv"
    feat_path.write_bytes(rows_to_csv_bytes(cols, feat_rows))
    written_files.append(str(feat_path))

    meta_path = DATASET_DIR / "processed" / "dataset_metadata.json"
    meta_path.write_text(json.dumps(get_metadata_payload(), indent=2), encoding="utf-8")
    written_files.append(str(meta_path))

    for lbl, folder in [("HUMAN", "human"), ("BOT", "bot")]:
        for kind in ["sessions", "mouse_events", "keyboard_events", "browser_events", "extracted_features"]:
            c, r, _ = build_export_rows(kind, label_filter=lbl)
            p = DATASET_DIR / folder / f"{kind}.csv"
            p.write_bytes(rows_to_csv_bytes(c, r))
            written_files.append(str(p))

        bundle = build_complete_json_bundle(label_filter=lbl)
        jp = DATASET_DIR / folder / f"complete_{folder}_dataset.json"
        jp.write_text(json.dumps(bundle, indent=2, default=str), encoding="utf-8")
        written_files.append(str(jp))

    return {"files_written": len(written_files), "paths": written_files}
