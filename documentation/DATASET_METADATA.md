# TraceGuard Dataset Documentation & Feature Specification

**Dataset Version:** `1.0.0`  
**Project:** TRACEGUARD — Multimodal Behavioural Intelligence for Real-Time Bot Detection

## 1. Collection Methodology & Data Origin

TraceGuard separates every recorded session by origin and ground-truth label:

| Field | Values | Meaning |
| --- | --- | --- |
| `session_label` / `label` | `HUMAN`, `BOT` | Ground-truth classification target. |
| `session_type` | `HUMAN_COLLECTION`, `AUTOMATED_BOT` | Workflow used during collection. |
| `data_origin` | `REAL_HUMAN`, `SCRIPTED_BOT`, `SYNTHETIC` | Strict provenance flag preventing synthetic/human contamination. |
| `simulation_type` | `straight_line`, `bezier_curve`, `random_jitter`, `constant_speed`, `automated_clicking`, `replay_based`, `automated_keyboard`, `NULL` | Automated Playwright bot category (`NULL` for human sessions). |
| `completion_status` | `IN_PROGRESS`, `COMPLETED`, `INCOMPLETE`, `WITHDRAWN` | Only `COMPLETED` sessions should be used as primary training samples unless studying partial sessions. |

## 2. Privacy & Ethical Safeguards

- Informed consent and 18+ age verification are enforced before any tracking starts for human participants.
- Anonymous `participant_id` and `session_id` tokens are generated automatically; no names, emails, or IP profiles are stored.
- **Zero-Content Keystroke Telemetry:** `keyboard_events` records only event type (`keydown` / `keyup`), timestamps, `key_hold_duration`, `key_interval`, and `pause_duration`. Actual characters, key codes, and typed strings are never captured or transmitted.
- Participants can withdraw and permanently delete their session data at any time.

## 3. Feature Definitions & Units

### Raw Tables (`mouse_events`, `keyboard_events`, `browser_events`)
- `timestamp` (`ms`): Event time relative to session start (`performance.now()`).
- `time_diff` (`ms`): Time elapsed since previous mouse sample.
- `x_position`, `y_position` (`px`): Viewport pointer coordinates.
- `movement_distance` (`px`): Euclidean distance $\sqrt{\Delta x^2 + \Delta y^2}$.
- `speed` (`px/s`): Instantaneous velocity $\Delta s / \Delta t$.
- `acceleration` (`px/s^2`): Rate of change of velocity $\Delta v / \Delta t$.
- `jerk` (`px/s^3`): Rate of change of acceleration $\Delta a / \Delta t$.
- `direction` (`radians`): Movement angle $\operatorname{atan2}(\Delta y, \Delta x) \in [-\pi, \pi]$.
- `curvature` (`rad/px`): Unwrapped angular direction change $|\Delta \theta| / \Delta s$.
- `click_interval` (`ms`): Time between consecutive clicks.
- `key_hold_duration` (`ms`): Duration a key is held down (`keyup - keydown`).
- `key_interval` (`ms`): Inter-keystroke press latency (`keydown_i - keydown_{i-1}`).
- `pause_duration` (`ms`): Inter-keystroke latency $\ge 500\text{ ms}$.
- `scroll_distance` (`px`), `scroll_speed` (`px/s`), `interaction_duration` (`ms`).

### Processed Feature Vector (`extracted_features`)
- `average_speed` (`px/s`), `maximum_speed` (`px/s`), `speed_std` (`px/s`)
- `average_acceleration` (`px/s^2`), `average_jerk` (`px/s^3`), `average_curvature` (`rad/px`)
- `average_click_interval` (`ms`)
- `average_key_hold_duration` (`ms`), `average_typing_interval` (`ms`), `typing_speed_cpm` (`keys/min`), `average_pause_duration` (`ms`), `typing_rhythm_std` (`ms`)
- `scroll_frequency` (`events/s`), `average_scroll_speed` (`px/s`)
- `session_duration` (`s`), `mouse_event_count`, `click_count`, `keyboard_event_count`, `browser_event_count`, `scroll_event_count`, `total_interactions`
- `label`: `HUMAN` or `BOT`

## 4. Missing Value Handling & ML Splitting Protocol

- Raw tables retain original ingested records untouched.
- During preprocessing, rows with missing/negative timestamps or invalid coordinates are excluded from the processed feature computation and flagged in `quality_warnings`.
- **No Global Normalization:** Features are intentionally stored in raw physical units. Fit feature scalers (`StandardScaler`, `RobustScaler`) strictly on your **training split** after grouping by `session_id` / `participant_id` (`GroupKFold` or `StratifiedGroupKFold`) to avoid data leakage.
