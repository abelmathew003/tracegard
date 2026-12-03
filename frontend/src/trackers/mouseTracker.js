/**
 * Mouse Movement & Kinematic Telemetry Collector (Module A).
 * Captures pointer coordinates, clicks, click intervals, and scroll wheel events,
 * computing preliminary client-side kinematics (verified & recomputed in backend preprocessing).
 */

export class MouseTracker {
  constructor({ sessionStartPerf, onEvent }) {
    this.sessionStartPerf = sessionStartPerf;
    this.onEvent = onEvent;
    this.activeTaskId = null;
    this.prev = null;
    this.prevSpeed = 0;
    this.prevAccel = 0;
    this.prevDirection = 0;
    this.lastClickTs = null;
    this.lastMoveTs = -1;
    this.attached = false;

    this._handleMove = this._onMouseMove.bind(this);
    this._handleDown = this._onMouseEvent.bind(this, 'mousedown');
    this._handleUp = this._onMouseEvent.bind(this, 'mouseup');
    this._handleClick = this._onMouseEvent.bind(this, 'click');
    this._handleWheel = this._onWheel.bind(this);
  }

  setTask(taskId) {
    this.activeTaskId = taskId;
  }

  attach(target = window) {
    if (this.attached) return;
    this.target = target;
    target.addEventListener('mousemove', this._handleMove, { passive: true });
    target.addEventListener('mousedown', this._handleDown, { passive: true });
    target.addEventListener('mouseup', this._handleUp, { passive: true });
    target.addEventListener('click', this._handleClick, { passive: true });
    target.addEventListener('wheel', this._handleWheel, { passive: true });
    this.attached = true;
  }

  detach() {
    if (!this.attached || !this.target) return;
    this.target.removeEventListener('mousemove', this._handleMove);
    this.target.removeEventListener('mousedown', this._handleDown);
    this.target.removeEventListener('mouseup', this._handleUp);
    this.target.removeEventListener('click', this._handleClick);
    this.target.removeEventListener('wheel', this._handleWheel);
    this.attached = false;
  }

  _now() {
    return Math.max(0, performance.now() - this.sessionStartPerf);
  }

  _emit(eventType, x, y, scrollDeltaY = 0) {
    const ts = this._now();
    let timeDiff = 0;
    let dist = 0;
    let speed = 0;
    let accel = 0;
    let jerk = 0;
    let direction = this.prevDirection;
    let curvature = 0;
    let clickInterval = null;

    if (eventType === 'click') {
      if (this.lastClickTs !== null && ts >= this.lastClickTs) {
        clickInterval = ts - this.lastClickTs;
      }
      this.lastClickTs = ts;
    }

    if (this.prev) {
      timeDiff = Math.max(0, ts - this.prev.timestamp);
      const dtS = timeDiff / 1000;
      const dx = x - this.prev.x;
      const dy = y - this.prev.y;
      dist = Math.hypot(dx, dy);

      if (dtS > 1e-5) {
        speed = dist / dtS;
        accel = (speed - this.prevSpeed) / dtS;
        jerk = (accel - this.prevAccel) / dtS;
      }

      if (dist > 0) {
        direction = Math.atan2(dy, dx);
        const dTheta = Math.atan2(
          Math.sin(direction - this.prevDirection),
          Math.cos(direction - this.prevDirection)
        );
        curvature = Math.abs(dTheta) / dist;
      }
    }

    const record = {
      task_id: this.activeTaskId,
      timestamp: Number(ts.toFixed(3)),
      time_diff: Number(timeDiff.toFixed(3)),
      x_position: Number(x.toFixed(2)),
      y_position: Number(y.toFixed(2)),
      event_type: eventType,
      movement_distance: Number(dist.toFixed(4)),
      speed: Number(speed.toFixed(4)),
      acceleration: Number(accel.toFixed(4)),
      jerk: Number(jerk.toFixed(4)),
      direction: Number(direction.toFixed(6)),
      curvature: Number(curvature.toFixed(6)),
      click_interval: clickInterval !== null ? Number(clickInterval.toFixed(3)) : null,
      scroll_delta_y: Number(scrollDeltaY.toFixed(3)),
    };

    this.prev = { timestamp: ts, x, y };
    this.prevSpeed = speed;
    this.prevAccel = accel;
    this.prevDirection = direction;

    this.onEvent(record);
  }

  _onMouseMove(e) {
    const ts = this._now();
    // Sample mousemove at ~80Hz max unless moved significantly
    if (this.lastMoveTs >= 0 && ts - this.lastMoveTs < 12) {
      if (this.prev && Math.hypot(e.clientX - this.prev.x, e.clientY - this.prev.y) < 3) {
        return;
      }
    }
    this.lastMoveTs = ts;
    this._emit('mousemove', e.clientX, e.clientY, 0);
  }

  _onMouseEvent(eventType, e) {
    this._emit(eventType, e.clientX, e.clientY, 0);
  }

  _onWheel(e) {
    this._emit('wheel', e.clientX || 0, e.clientY || 0, e.deltaY || 0);
  }
}
