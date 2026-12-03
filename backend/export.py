"""Dataset export engine for CSV, JSON, metadata dictionary, and disk snapshots."""

from __future__ import annotations

import io
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

import pandas as pd

from database import PROJECT_ROOT, fetch_all_rows
from models import DATASET_VERSION
from preprocessing import (
    preprocess_browser_dataframe,
    preprocess_keyboard_dataframe,
    preprocess_mouse_dataframe,
)

DATASET_DIR = PROJECT_ROOT / "dataset"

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
        "view; click_interval and first-key intervals are NaN when undefined; missing feature metrics "
        "for empty modalities default to 0.0 and are accompanied by quality_warnings."
    ),
    "feature_definitions": [
        {"name": "session_id", "table": "all", "unit": "UUID string", "description": "Unique session identifier for leak-free train/test grouping."},
        {"name": "timestamp", "table": "raw_events", "unit": "ms", "description": "Event timestamp in milliseconds relative to session start."},
        {"name": "time_diff", "table": "mouse_events", "unit": "ms", "description": "Elapsed time since previous mouse event."},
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


def build_export_dataframe(
    dataset_kind: str,
    label_filter: Literal["ALL", "HUMAN", "BOT"] = "ALL",
    completed_only: bool = False,
) -> Tuple[pd.DataFrame, str]:
    """Build a labeled Pandas DataFrame for the requested dataset scope."""
    sessions = _filter_sessions(label_filter=label_filter, completed_only=completed_only)
    session_ids = [s["session_id"] for s in sessions]
    sessions_map = {s["session_id"]: s for s in sessions}

    if dataset_kind == "sessions":
        df = pd.DataFrame(sessions)
        return df, f"traceguard_sessions_{label_filter.lower()}.csv"

    if dataset_kind == "extracted_features":
        filters = {"label": label_filter} if label_filter in ("HUMAN", "BOT") else None
        feats = fetch_all_rows("extracted_features", filters=filters, order_by="processed_at", desc=True)
        if completed_only and session_ids:
            feats = [f for f in feats if f["session_id"] in sessions_map]
        df = pd.DataFrame(feats)
        return df, f"traceguard_extracted_features_{label_filter.lower()}.csv"

    if dataset_kind == "mouse_events":
        rows = (
            fetch_all_rows("mouse_events", in_filters={"session_id": session_ids}, order_by="timestamp")
            if session_ids
            else []
        )
        enriched = _attach_session_labels(rows, sessions_map)
        df = pd.DataFrame(enriched)
        return df, f"traceguard_mouse_events_{label_filter.lower()}.csv"

    if dataset_kind == "keyboard_events":
        rows = (
            fetch_all_rows("keyboard_events", in_filters={"session_id": session_ids}, order_by="timestamp")
            if session_ids
            else []
        )
        enriched = _attach_session_labels(rows, sessions_map)
        df = pd.DataFrame(enriched)
        return df, f"traceguard_keyboard_events_{label_filter.lower()}.csv"

    if dataset_kind == "browser_events":
        rows = (
            fetch_all_rows("browser_events", in_filters={"session_id": session_ids}, order_by="timestamp")
            if session_ids
            else []
        )
        enriched = _attach_session_labels(rows, sessions_map)
        df = pd.DataFrame(enriched)
        return df, f"traceguard_browser_events_{label_filter.lower()}.csv"

    if dataset_kind == "all_raw":
        mouse = (
            _attach_session_labels(
                fetch_all_rows("mouse_events", in_filters={"session_id": session_ids}, order_by="timestamp"),
                sessions_map,
            )
            if session_ids
            else []
        )
        kbd = (
            _attach_session_labels(
                fetch_all_rows("keyboard_events", in_filters={"session_id": session_ids}, order_by="timestamp"),
                sessions_map,
            )
            if session_ids
            else []
        )
        br = (
            _attach_session_labels(
                fetch_all_rows("browser_events", in_filters={"session_id": session_ids}, order_by="timestamp"),
                sessions_map,
            )
            if session_ids
            else []
        )
        for r in mouse:
            r["modality"] = "mouse"
        for r in kbd:
            r["modality"] = "keyboard"
        for r in br:
            r["modality"] = "browser"
        combined = mouse + kbd + br
        combined.sort(key=lambda r: (r.get("session_id", ""), float(r.get("timestamp") or 0.0)))
        df = pd.DataFrame(combined)
        return df, f"traceguard_all_raw_{label_filter.lower()}.csv"

    raise ValueError(f"Unsupported dataset_kind '{dataset_kind}'.")


def dataframe_to_csv_bytes(df: pd.DataFrame) -> bytes:
    """Serialize DataFrame cleanly to UTF-8 CSV bytes."""
    buf = io.StringIO()
    df.to_csv(buf, index=False)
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
    if completed_only and session_ids:
        extracted = [f for f in extracted if f["session_id"] in sessions_map]

    # Also build preprocessed non-normalized cleaned arrays per modality
    processed_mouse = preprocess_mouse_dataframe(mouse_rows).to_dict(orient="records") if mouse_rows else []
    processed_kbd = preprocess_keyboard_dataframe(kbd_rows).to_dict(orient="records") if kbd_rows else []
    processed_browser = preprocess_browser_dataframe(browser_rows).to_dict(orient="records") if browser_rows else []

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
    for sub in ["raw", "processed", "human", "bot"]:
        (DATASET_DIR / sub).mkdir(parents=True, exist_ok=True)

    written_files: List[str] = []

    # Raw snapshots
    for kind in ["sessions", "mouse_events", "keyboard_events", "browser_events", "all_raw"]:
        df, _ = build_export_dataframe(kind, label_filter="ALL")
        path = DATASET_DIR / "raw" / f"{kind}.csv"
        df.to_csv(path, index=False)
        written_files.append(str(path))

    # Processed features
    feat_df, _ = build_export_dataframe("extracted_features", label_filter="ALL")
    feat_path = DATASET_DIR / "processed" / "extracted_features.csv"
    feat_df.to_csv(feat_path, index=False)
    written_files.append(str(feat_path))

    meta_path = DATASET_DIR / "processed" / "dataset_metadata.json"
    meta_path.write_text(json.dumps(get_metadata_payload(), indent=2), encoding="utf-8")
    written_files.append(str(meta_path))

    # Separated HUMAN & BOT folders
    for lbl, folder in [("HUMAN", "human"), ("BOT", "bot")]:
        for kind in ["sessions", "mouse_events", "keyboard_events", "browser_events", "extracted_features"]:
            sub_df, _ = build_export_dataframe(kind, label_filter=lbl)
            p = DATASET_DIR / folder / f"{kind}.csv"
            sub_df.to_csv(p, index=False)
            written_files.append(str(p))

        bundle = build_complete_json_bundle(label_filter=lbl)
        jp = DATASET_DIR / folder / f"complete_{folder}_dataset.json"
        jp.write_text(json.dumps(bundle, indent=2, default=str), encoding="utf-8")
        written_files.append(str(jp))

    return {"files_written": len(written_files), "paths": written_files}
