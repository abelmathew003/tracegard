/**
 * In-Browser Automated Bot Runner for TraceGuard Web Deployments (Vercel / Cloud).
 *
 * Executes all 7 structured behavioural collection tasks directly inside the live DOM
 * using the 7 distinct bot kinematic & timing strategies, triggering the exact same
 * MouseTracker, KeyboardTracker, BrowserTracker, and SessionManager pipeline.
 */

function sleep(ms) {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

async function waitForTestId(testId, timeoutMs = 10000) {
  const start = performance.now();
  while (performance.now() - start < timeoutMs) {
    const el = document.querySelector(`[data-testid="${testId}"]`);
    if (el) return el;
    await sleep(40);
  }
  throw new Error(`Timed out waiting for element [data-testid="${testId}"]`);
}

function generatePoints(x0, y0, x1, y1, simType) {
  const pts = [];
  if (simType === 'straight_line') {
    const steps = 20;
    for (let i = 1; i <= steps; i += 1) {
      const t = i / steps;
      pts.push([x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, 14]);
    }
  } else if (simType === 'bezier_curve') {
    const steps = 24;
    const dx = x1 - x0;
    const dy = y1 - y0;
    const c1x = x0 + dx * 0.3 - dy * 0.25;
    const c1y = y0 + dy * 0.3 + dx * 0.25;
    const c2x = x0 + dx * 0.72 + dy * 0.22;
    const c2y = y0 + dy * 0.72 - dx * 0.22;
    for (let i = 1; i <= steps; i += 1) {
      const t = i / steps;
      const mt = 1 - t;
      const bx = mt ** 3 * x0 + 3 * mt ** 2 * t * c1x + 3 * mt * t ** 2 * c2x + t ** 3 * x1;
      const by = mt ** 3 * y0 + 3 * mt ** 2 * t * c1y + 3 * mt * t ** 2 * c2y + t ** 3 * y1;
      const dt = Math.round(10 + 12 * Math.sin(Math.PI * t));
      pts.push([bx, by, dt]);
    }
  } else if (simType === 'random_jitter') {
    const steps = 22;
    for (let i = 1; i <= steps; i += 1) {
      const t = i / steps;
      const jx = i === steps ? 0 : (Math.random() - 0.5) * 18;
      const jy = i === steps ? 0 : (Math.random() - 0.5) * 18;
      const dt = Math.round(8 + Math.random() * 16);
      pts.push([x0 + (x1 - x0) * t + jx, y0 + (y1 - y0) * t + jy, dt]);
    }
  } else if (simType === 'constant_speed') {
    const dist = Math.hypot(x1 - x0, y1 - y0);
    const steps = Math.max(6, Math.ceil(dist / 16));
    for (let i = 1; i <= steps; i += 1) {
      const t = i / steps;
      pts.push([x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, 15]);
    }
  } else if (simType === 'replay_based') {
    const template = [0.05, 0.14, 0.26, 0.4, 0.55, 0.7, 0.84, 0.94, 1.0];
    for (const t of template) {
      pts.push([x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, 16]);
    }
  } else if (simType === 'automated_clicking') {
    const steps = 4;
    for (let i = 1; i <= steps; i += 1) {
      const t = i / steps;
      pts.push([x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, 10]);
    }
  } else {
    // automated_keyboard
    const steps = 8;
    for (let i = 1; i <= steps; i += 1) {
      const t = i / steps;
      pts.push([x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, 12]);
    }
  }
  return pts;
}

async function movePointer(curPos, targetX, targetY, simType, targetEl = window) {
  const [x0, y0] = curPos;
  const pts = generatePoints(x0, y0, targetX, targetY, simType);
  for (const [px, py, dt] of pts) {
    const ev = new MouseEvent('mousemove', {
      bubbles: true,
      cancelable: true,
      clientX: px,
      clientY: py,
    });
    (targetEl || window).dispatchEvent(ev);
    await sleep(dt);
  }
  curPos[0] = targetX;
  curPos[1] = targetY;
}

function getCenter(el) {
  const rect = el.getBoundingClientRect();
  return [rect.left + rect.width / 2, rect.top + rect.height / 2];
}

async function moveAndClick(curPos, testId, simType) {
  const el = await waitForTestId(testId);
  el.scrollIntoView({ block: 'center', behavior: 'instant' });
  const [tx, ty] = getCenter(el);
  await movePointer(curPos, tx, ty, simType, el);
  await sleep(simType === 'automated_clicking' ? 75 : 40);
  el.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, clientX: tx, clientY: ty }));
  el.dispatchEvent(new MouseEvent('mouseup', { bubbles: true, clientX: tx, clientY: ty }));
  el.click();
}

export async function runInBrowserBotTasks({ simType, onProgress }) {
  const curPos = [180, 180];
  const notify = (step, msg) => {
    if (onProgress) onProgress({ step, total: 7, message: msg });
  };

  // TASK 1: Natural canvas movement
  notify(1, 'Executing Task 1/7: Natural movement trajectory');
  const canvas = await waitForTestId('mouse-natural-canvas');
  const cRect = canvas.getBoundingClientRect();
  const waypoints = [
    [cRect.left + cRect.width * 0.2, cRect.top + cRect.height * 0.3],
    [cRect.left + cRect.width * 0.78, cRect.top + cRect.height * 0.25],
    [cRect.left + cRect.width * 0.65, cRect.top + cRect.height * 0.78],
    [cRect.left + cRect.width * 0.25, cRect.top + cRect.height * 0.7],
  ];
  for (const [wx, wy] of waypoints) {
    await movePointer(curPos, wx, wy, simType, canvas);
    await sleep(40);
  }
  await moveAndClick(curPos, 'next-task-btn', simType);

  // TASK 2: Target-to-Target precision
  notify(2, 'Executing Task 2/7: Target-to-target clicking');
  for (let i = 0; i < 5; i += 1) {
    await moveAndClick(curPos, `target-node-${i}`, simType);
  }
  await moveAndClick(curPos, 'next-task-btn', simType);

  // TASK 3: Curved path tracking
  notify(3, 'Executing Task 3/7: Curved path waypoints');
  for (const tid of ['curve-start', 'curve-wp-1', 'curve-wp-2', 'curve-wp-3', 'curve-end']) {
    await moveAndClick(curPos, tid, simType);
  }
  await moveAndClick(curPos, 'next-task-btn', simType);

  // TASK 4: Random buttons
  notify(4, 'Executing Task 4/7: Randomly positioned probe buttons');
  for (let i = 0; i < 5; i += 1) {
    await moveAndClick(curPos, `random-btn-${i}`, simType);
  }
  await moveAndClick(curPos, 'next-task-btn', simType);

  // TASK 5: Slow & Fast zones
  notify(5, 'Executing Task 5/7: Slow & rapid traversal zones');
  const slowZone = await waitForTestId('slow-zone');
  const [sx, sy] = getCenter(slowZone);
  await movePointer(curPos, sx, sy, simType, slowZone);
  await sleep(120);
  await moveAndClick(curPos, 'fast-zone', simType);
  await moveAndClick(curPos, 'next-task-btn', simType);

  // TASK 6: Keyboard dynamics (anonymous keydown/keyup timing only)
  notify(6, 'Executing Task 6/7: Automated keyboard timing');
  const typingInput = await waitForTestId('typing-input');
  await moveAndClick(curPos, 'typing-input', simType);
  typingInput.focus();

  const holdMs = simType === 'automated_keyboard' ? 50 : 65;
  const intervalMs = simType === 'automated_keyboard' ? 75 : 95;
  const totalKeys = 32;
  for (let k = 0; k < totalKeys; k += 1) {
    const syntheticCode = `Key${String.fromCharCode(65 + (k % 26))}`;
    typingInput.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, code: syntheticCode }));
    await sleep(holdMs);
    typingInput.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true, code: syntheticCode }));
    await sleep(intervalMs);
  }
  await moveAndClick(curPos, 'next-task-btn', simType);

  // TASK 7: Browser interactions (tabs, scroll, form, buttons, complete)
  notify(7, 'Executing Task 7/7: Browser interaction & submission');
  for (const tabIdx of [1, 2, 0]) {
    await moveAndClick(curPos, `browser-tab-${tabIdx}`, simType);
    await sleep(60);
  }

  const scrollBox = await waitForTestId('browser-scroll-box');
  const [sbx, sby] = getCenter(scrollBox);
  await movePointer(curPos, sbx, sby, simType, scrollBox);
  for (let s = 1; s <= 4; s += 1) {
    scrollBox.scrollTop = s * 45;
    scrollBox.dispatchEvent(new Event('scroll', { bubbles: true }));
    window.dispatchEvent(new WheelEvent('wheel', { bubbles: true, clientX: sbx, clientY: sby, deltaY: 120 }));
    await sleep(70);
  }

  const selectEl = await waitForTestId('form-select-device');
  const nativeSetter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value')?.set;
  if (nativeSetter) {
    nativeSetter.call(selectEl, 'automated_agent');
  } else {
    selectEl.value = 'automated_agent';
  }
  selectEl.dispatchEvent(new Event('change', { bubbles: true }));

  await moveAndClick(curPos, 'form-radio-ergonomics-1', simType);
  await moveAndClick(curPos, 'browser-action-btn-0', simType);
  await moveAndClick(curPos, 'browser-action-btn-1', simType);

  await moveAndClick(curPos, 'complete-session-btn', simType);
  await waitForTestId('session-complete-banner', 20000);
}
