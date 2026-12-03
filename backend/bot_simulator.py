"""Controlled Playwright Chromium bot simulation engine for TraceGuard research.

Executes real browser-based automated interactions across the exact same UI tasks
completed by human participants, labeling every generated session as:
  session_type = 'AUTOMATED_BOT'
  session_label = 'BOT'
  data_origin = 'SCRIPTED_BOT'
  simulation_type = <one of 7 supported bot categories>
"""

from __future__ import annotations

import asyncio
import math
import os
import random
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from playwright.async_api import Page, async_playwright

from database import PROJECT_ROOT, get_supabase
from models import BotSimulationType, PRACTICE_TEXT_PROMPTS

# Ensure Playwright locates the project-local Chromium binary
if not os.getenv("PLAYWRIGHT_BROWSERS_PATH"):
    local_pw = PROJECT_ROOT / ".playwright"
    if local_pw.exists():
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(local_pw)

DEFAULT_FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")


def _generate_straight_line_points(
    x0: float, y0: float, x1: float, y1: float, steps: int = 22
) -> List[Tuple[float, float, float]]:
    pts: List[Tuple[float, float, float]] = []
    for i in range(1, steps + 1):
        t = i / steps
        pts.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, 0.014))
    return pts


def _generate_bezier_points(
    x0: float, y0: float, x1: float, y1: float, steps: int = 28
) -> List[Tuple[float, float, float]]:
    dx = x1 - x0
    dy = y1 - y0
    c1x = x0 + dx * 0.30 - dy * 0.25
    c1y = y0 + dy * 0.30 + dx * 0.25
    c2x = x0 + dx * 0.72 + dy * 0.22
    c2y = y0 + dy * 0.72 - dx * 0.22
    pts: List[Tuple[float, float, float]] = []
    for i in range(1, steps + 1):
        t = i / steps
        mt = 1.0 - t
        bx = (mt**3) * x0 + 3 * (mt**2) * t * c1x + 3 * mt * (t**2) * c2x + (t**3) * x1
        by = (mt**3) * y0 + 3 * (mt**2) * t * c1y + 3 * mt * (t**2) * c2y + (t**3) * y1
        # Smooth ease-in-out timing characteristic of parametric Bezier bots
        dt = 0.010 + 0.012 * math.sin(math.pi * t)
        pts.append((bx, by, dt))
    return pts


def _generate_random_jitter_points(
    x0: float, y0: float, x1: float, y1: float, steps: int = 26
) -> List[Tuple[float, float, float]]:
    rng = random.Random(42)
    pts: List[Tuple[float, float, float]] = []
    for i in range(1, steps + 1):
        t = i / steps
        jitter_x = 0.0 if i == steps else rng.uniform(-9.0, 9.0)
        jitter_y = 0.0 if i == steps else rng.uniform(-9.0, 9.0)
        dt = rng.uniform(0.008, 0.025)
        pts.append((x0 + (x1 - x0) * t + jitter_x, y0 + (y1 - y0) * t + jitter_y, dt))
    return pts


def _generate_constant_speed_points(
    x0: float, y0: float, x1: float, y1: float, step_px: float = 14.0
) -> List[Tuple[float, float, float]]:
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(5, int(math.ceil(dist / step_px)))
    pts: List[Tuple[float, float, float]] = []
    for i in range(1, steps + 1):
        t = i / steps
        pts.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, 0.015))
    return pts


def _generate_replay_points(
    x0: float, y0: float, x1: float, y1: float
) -> List[Tuple[float, float, float]]:
    """Deterministic normalized replay template trajectory scaled to any start/end pair."""
    normalized_template = [
        (0.05, 0.02, 0.016),
        (0.12, 0.08, 0.016),
        (0.24, 0.19, 0.016),
        (0.38, 0.31, 0.016),
        (0.52, 0.48, 0.016),
        (0.67, 0.63, 0.016),
        (0.81, 0.79, 0.016),
        (0.92, 0.91, 0.016),
        (1.00, 1.00, 0.016),
    ]
    pts: List[Tuple[float, float, float]] = []
    for tx, ty, dt in normalized_template:
        pts.append((x0 + (x1 - x0) * tx, y0 + (y1 - y0) * ty, dt))
    return pts


async def _move_pointer(
    page: Page,
    cur_pos: List[float],
    target_x: float,
    target_y: float,
    sim_type: BotSimulationType,
) -> None:
    x0, y0 = cur_pos[0], cur_pos[1]
    if sim_type == BotSimulationType.STRAIGHT_LINE:
        pts = _generate_straight_line_points(x0, y0, target_x, target_y)
    elif sim_type == BotSimulationType.BEZIER_CURVE:
        pts = _generate_bezier_points(x0, y0, target_x, target_y)
    elif sim_type == BotSimulationType.RANDOM_JITTER:
        pts = _generate_random_jitter_points(x0, y0, target_x, target_y)
    elif sim_type == BotSimulationType.CONSTANT_SPEED:
        pts = _generate_constant_speed_points(x0, y0, target_x, target_y)
    elif sim_type == BotSimulationType.REPLAY_BASED:
        pts = _generate_replay_points(x0, y0, target_x, target_y)
    elif sim_type == BotSimulationType.AUTOMATED_CLICKING:
        pts = _generate_straight_line_points(x0, y0, target_x, target_y, steps=4)
    else:  # AUTOMATED_KEYBOARD
        pts = _generate_straight_line_points(x0, y0, target_x, target_y, steps=10)

    for px, py, dt in pts:
        await page.mouse.move(px, py)
        await asyncio.sleep(dt)
    cur_pos[0], cur_pos[1] = target_x, target_y


async def _element_center(page: Page, testid: str) -> Tuple[float, float]:
    locator = page.get_by_test_id(testid)
    await locator.wait_for(state="visible", timeout=10000)
    await locator.scroll_into_view_if_needed()
    box = await locator.bounding_box()
    if not box:
        raise RuntimeError(f"Element [data-testid='{testid}'] has no bounding box.")
    return box["x"] + box["width"] / 2.0, box["y"] + box["height"] / 2.0


async def _move_and_click(
    page: Page,
    cur_pos: List[float],
    testid: str,
    sim_type: BotSimulationType,
) -> None:
    tx, ty = await _element_center(page, testid)
    await _move_pointer(page, cur_pos, tx, ty, sim_type)
    if sim_type == BotSimulationType.AUTOMATED_CLICKING:
        await asyncio.sleep(0.08)
    else:
        await asyncio.sleep(0.05)
    await page.mouse.click(tx, ty)


async def run_single_bot_session(
    simulation_type: BotSimulationType,
    frontend_url: Optional[str] = None,
    run_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Launch headless Chromium via Playwright and execute all TraceGuard tasks as a BOT."""
    base_url = (frontend_url or DEFAULT_FRONTEND_URL).rstrip("/")
    target_url = f"{base_url}/collect?bot_mode=1&sim_type={simulation_type.value}"
    sb = get_supabase()
    session_id: Optional[str] = None

    if run_id:
        sb.table("bot_simulation_runs").update(
            {"status": "RUNNING", "started_at": datetime.now(timezone.utc).isoformat()}
        ).eq("run_id", run_id).execute()

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(viewport={"width": 1280, "height": 800})
            page = await context.new_page()

            await page.goto(target_url, wait_until="networkidle", timeout=25000)
            await page.get_by_test_id("start-bot-session-btn").wait_for(state="visible", timeout=10000)

            cur_pos = [180.0, 180.0]
            await page.mouse.move(cur_pos[0], cur_pos[1])
            await _move_and_click(page, cur_pos, "start-bot-session-btn", simulation_type)

            # Wait until session ID badge is rendered
            sess_badge = page.get_by_test_id("active-session-id")
            await sess_badge.wait_for(state="visible", timeout=10000)
            session_id = (await sess_badge.inner_text()).strip()

            # TASK 1: Natural mouse movement inside canvas
            canvas = page.get_by_test_id("mouse-natural-canvas")
            await canvas.wait_for(state="visible", timeout=10000)
            cbox = await canvas.bounding_box()
            if cbox:
                waypoints = [
                    (cbox["x"] + cbox["width"] * 0.20, cbox["y"] + cbox["height"] * 0.30),
                    (cbox["x"] + cbox["width"] * 0.78, cbox["y"] + cbox["height"] * 0.25),
                    (cbox["x"] + cbox["width"] * 0.65, cbox["y"] + cbox["height"] * 0.78),
                    (cbox["x"] + cbox["width"] * 0.25, cbox["y"] + cbox["height"] * 0.70),
                ]
                for wx, wy in waypoints:
                    await _move_pointer(page, cur_pos, wx, wy, simulation_type)
                    await asyncio.sleep(0.06)
            await _move_and_click(page, cur_pos, "next-task-btn", simulation_type)

            # TASK 2: Target-to-Target movement
            for i in range(5):
                await _move_and_click(page, cur_pos, f"target-node-{i}", simulation_type)
                if simulation_type == BotSimulationType.AUTOMATED_CLICKING:
                    await asyncio.sleep(0.08)
            await _move_and_click(page, cur_pos, "next-task-btn", simulation_type)

            # TASK 3: Follow curved path
            for tid in ["curve-start", "curve-wp-1", "curve-wp-2", "curve-wp-3", "curve-end"]:
                tx, ty = await _element_center(page, tid)
                await _move_pointer(page, cur_pos, tx, ty, simulation_type)
                await page.mouse.click(tx, ty)
            await _move_and_click(page, cur_pos, "next-task-btn", simulation_type)

            # TASK 4: Randomly positioned buttons
            for i in range(5):
                await _move_and_click(page, cur_pos, f"random-btn-{i}", simulation_type)
                if simulation_type == BotSimulationType.AUTOMATED_CLICKING:
                    await asyncio.sleep(0.08)
            await _move_and_click(page, cur_pos, "next-task-btn", simulation_type)

            # TASK 5: Slow and fast zones
            s_box = await page.get_by_test_id("slow-zone").bounding_box()
            f_box = await page.get_by_test_id("fast-zone").bounding_box()
            if s_box and f_box:
                await _move_pointer(
                    page,
                    cur_pos,
                    s_box["x"] + s_box["width"] * 0.25,
                    s_box["y"] + s_box["height"] * 0.5,
                    simulation_type,
                )
                await asyncio.sleep(0.15)
                await _move_pointer(
                    page,
                    cur_pos,
                    f_box["x"] + f_box["width"] * 0.80,
                    f_box["y"] + f_box["height"] * 0.5,
                    simulation_type,
                )
                await page.mouse.click(f_box["x"] + f_box["width"] * 0.80, f_box["y"] + f_box["height"] * 0.5)
            await _move_and_click(page, cur_pos, "next-task-btn", simulation_type)

            # TASK 6: Keyboard dynamics (non-sensitive practice prompt)
            await _move_and_click(page, cur_pos, "typing-input", simulation_type)
            prompt_text = (await page.get_by_test_id("typing-prompt-text").inner_text()).strip()
            sample_to_type = prompt_text[:48] if prompt_text else PRACTICE_TEXT_PROMPTS[0][:48]

            if simulation_type == BotSimulationType.AUTOMATED_KEYBOARD:
                hold_s = 0.050
                interval_s = 0.075
            else:
                hold_s = 0.065
                interval_s = 0.095

            for ch in sample_to_type:
                await page.keyboard.down(ch)
                await asyncio.sleep(hold_s)
                await page.keyboard.up(ch)
                await asyncio.sleep(interval_s)

            await _move_and_click(page, cur_pos, "next-task-btn", simulation_type)

            # TASK 7: Browser interaction collection (tabs, scroll, non-sensitive form, buttons)
            for tab_idx in [1, 2, 0]:
                await _move_and_click(page, cur_pos, f"browser-tab-{tab_idx}", simulation_type)
                await asyncio.sleep(0.08)

            sx, sy = await _element_center(page, "browser-scroll-box")
            await _move_pointer(page, cur_pos, sx, sy, simulation_type)
            for _ in range(4):
                await page.mouse.wheel(0, 180)
                await asyncio.sleep(0.08)

            await page.get_by_test_id("form-select-device").select_option("desktop_mouse")
            await _move_and_click(page, cur_pos, "form-radio-ergonomics-1", simulation_type)
            await _move_and_click(page, cur_pos, "browser-action-btn-0", simulation_type)
            await _move_and_click(page, cur_pos, "browser-action-btn-1", simulation_type)

            # Complete session
            await _move_and_click(page, cur_pos, "complete-session-btn", simulation_type)
            await page.get_by_test_id("session-complete-banner").wait_for(state="visible", timeout=15000)

            await context.close()
            await browser.close()

        if run_id:
            sb.table("bot_simulation_runs").update(
                {
                    "status": "COMPLETED",
                    "session_id": session_id,
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                }
            ).eq("run_id", run_id).execute()

        return {
            "status": "COMPLETED",
            "simulation_type": simulation_type.value,
            "session_id": session_id,
            "run_id": run_id,
        }

    except Exception as exc:
        if run_id:
            sb.table("bot_simulation_runs").update(
                {
                    "status": "FAILED",
                    "session_id": session_id,
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                    "error_message": str(exc)[:500],
                }
            ).eq("run_id", run_id).execute()
        raise
