"""Privacy-preserving keyboard dynamics ingestion module.

Strictly records anonymous timing intervals (keydown/keyup timestamps, hold durations,
inter-key intervals, and pause durations). Never captures or stores key characters or codes.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from schemas import KeyboardEventIn

PAUSE_THRESHOLD_MS = 500.0


def normalize_keyboard_events(
    session_id: str,
    events: List[KeyboardEventIn],
    last_keydown_ts: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """Convert validated anonymous keyboard timing events into database records."""
    if not events:
        return []

    sorted_events = sorted(events, key=lambda e: e.timestamp)
    rows: List[Dict[str, Any]] = []

    for ev in sorted_events:
        key_interval = ev.key_interval
        pause_duration = ev.pause_duration

        if ev.event_type == "keydown":
            if key_interval is None and last_keydown_ts is not None and ev.timestamp >= last_keydown_ts:
                key_interval = ev.timestamp - last_keydown_ts
            if pause_duration is None and key_interval is not None and key_interval >= PAUSE_THRESHOLD_MS:
                pause_duration = key_interval
            last_keydown_ts = ev.timestamp

        row = {
            "session_id": session_id,
            "task_id": ev.task_id,
            "timestamp": round(float(ev.timestamp), 3),
            "event_type": ev.event_type,
            "key_hold_duration": (
                round(float(ev.key_hold_duration), 3)
                if ev.key_hold_duration is not None
                else None
            ),
            "key_interval": (
                round(float(key_interval), 3)
                if key_interval is not None
                else None
            ),
            "pause_duration": (
                round(float(pause_duration), 3)
                if pause_duration is not None
                else None
            ),
        }
        rows.append(row)

    return rows
