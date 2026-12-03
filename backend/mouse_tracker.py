"""Mouse movement event ingestion and kinematic derivation module."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from schemas import MouseEventIn


def normalize_mouse_events(
    session_id: str,
    events: List[MouseEventIn],
    prev_event: Optional[Dict[str, Any]] = None,
    last_click_ts: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """Convert validated mouse input events into storage records with derived kinematics.

    Units:
    - timestamp: milliseconds (ms)
    - time_diff: milliseconds (ms)
    - x_position, y_position, movement_distance: pixels (px)
    - speed: pixels per second (px/s)
    - acceleration: pixels per second squared (px/s^2)
    - jerk: pixels per second cubed (px/s^3)
    - direction: radians [-pi, pi]
    - curvature: radians per pixel (rad/px)
    - click_interval: milliseconds (ms)
    """
    if not events:
        return []

    sorted_events = sorted(events, key=lambda e: e.timestamp)
    rows: List[Dict[str, Any]] = []

    prev = prev_event
    prev_speed = float(prev_event.get("speed", 0.0)) if prev_event else 0.0
    prev_accel = float(prev_event.get("acceleration", 0.0)) if prev_event else 0.0
    prev_dir = float(prev_event.get("direction", 0.0)) if prev_event else 0.0

    for ev in sorted_events:
        click_interval = ev.click_interval
        if ev.event_type == "click":
            if last_click_ts is not None and ev.timestamp >= last_click_ts:
                click_interval = ev.timestamp - last_click_ts
            last_click_ts = ev.timestamp

        if prev is None:
            time_diff = float(ev.time_diff or 0.0)
            dist = float(ev.movement_distance or 0.0)
            speed = float(ev.speed or 0.0)
            accel = float(ev.acceleration or 0.0)
            jerk = float(ev.jerk or 0.0)
            direction = float(ev.direction or 0.0)
            curvature = float(ev.curvature or 0.0)
        else:
            dt_ms = max(0.0, ev.timestamp - float(prev["timestamp"]))
            dt_s = dt_ms / 1000.0
            dx = ev.x_position - float(prev["x_position"])
            dy = ev.y_position - float(prev["y_position"])
            dist = math.hypot(dx, dy)

            if dt_s > 1e-6:
                speed = dist / dt_s
                accel = (speed - prev_speed) / dt_s
                jerk = (accel - prev_accel) / dt_s
            else:
                speed = float(ev.speed or 0.0)
                accel = float(ev.acceleration or 0.0)
                jerk = float(ev.jerk or 0.0)

            direction = math.atan2(dy, dx) if dist > 0 else prev_dir
            # Shortest angular delta wrapped to [-pi, pi]
            dtheta = math.atan2(
                math.sin(direction - prev_dir),
                math.cos(direction - prev_dir),
            )
            curvature = abs(dtheta) / dist if dist > 1e-6 else 0.0
            time_diff = dt_ms

        row = {
            "session_id": session_id,
            "task_id": ev.task_id,
            "timestamp": round(float(ev.timestamp), 3),
            "time_diff": round(float(time_diff), 3),
            "x_position": round(float(ev.x_position), 2),
            "y_position": round(float(ev.y_position), 2),
            "event_type": ev.event_type,
            "movement_distance": round(float(dist), 4),
            "speed": round(float(speed), 4),
            "acceleration": round(float(accel), 4),
            "jerk": round(float(jerk), 4),
            "direction": round(float(direction), 6),
            "curvature": round(float(curvature), 6),
            "click_interval": round(float(click_interval), 3) if click_interval is not None else None,
            "scroll_delta_y": round(float(ev.scroll_delta_y or 0.0), 3),
        }
        rows.append(row)
        prev = row
        prev_speed = speed
        prev_accel = accel
        prev_dir = direction

    return rows
