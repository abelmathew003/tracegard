/**
 * Privacy-Preserving Keyboard Dynamics Tracker (Module B).
 *
 * STRICT PRIVACY RULE:
 * Never records, buffers, or transmits typed characters, words, or key codes.
 * An ephemeral in-memory Map pairs keydown/keyup solely to compute key hold duration,
 * and discards the transient key identifier immediately upon release.
 */

const PAUSE_THRESHOLD_MS = 500;

export class KeyboardTracker {
  constructor({ sessionStartPerf, onEvent }) {
    this.sessionStartPerf = sessionStartPerf;
    this.onEvent = onEvent;
    this.activeTaskId = null;
    this.activeKeyPresses = new Map();
    this.lastKeydownTs = null;
    this.attachedElement = null;

    this._onKeyDown = this._handleKeyDown.bind(this);
    this._onKeyUp = this._handleKeyUp.bind(this);
  }

  setTask(taskId) {
    this.activeTaskId = taskId;
  }

  attach(element) {
    if (!element || this.attachedElement === element) return;
    this.detach();
    this.attachedElement = element;
    element.addEventListener('keydown', this._onKeyDown);
    element.addEventListener('keyup', this._onKeyUp);
  }

  detach() {
    if (!this.attachedElement) return;
    this.attachedElement.removeEventListener('keydown', this._onKeyDown);
    this.attachedElement.removeEventListener('keyup', this._onKeyUp);
    this.attachedElement = null;
    this.activeKeyPresses.clear();
  }

  _now() {
    return Math.max(0, performance.now() - this.sessionStartPerf);
  }

  _handleKeyDown(e) {
    if (e.repeat) return;
    const ts = this._now();
    // Ephemeral slot key stays strictly inside browser RAM and is never emitted
    const slotKey = e.code || 'anon';
    if (!this.activeKeyPresses.has(slotKey)) {
      this.activeKeyPresses.set(slotKey, ts);
    }

    let keyInterval = null;
    let pauseDuration = null;
    if (this.lastKeydownTs !== null && ts >= this.lastKeydownTs) {
      keyInterval = ts - this.lastKeydownTs;
      if (keyInterval >= PAUSE_THRESHOLD_MS) {
        pauseDuration = keyInterval;
      }
    }
    this.lastKeydownTs = ts;

    this.onEvent({
      task_id: this.activeTaskId,
      timestamp: Number(ts.toFixed(3)),
      event_type: 'keydown',
      key_hold_duration: null,
      key_interval: keyInterval !== null ? Number(keyInterval.toFixed(3)) : null,
      pause_duration: pauseDuration !== null ? Number(pauseDuration.toFixed(3)) : null,
    });
  }

  _handleKeyUp(e) {
    const ts = this._now();
    const slotKey = e.code || 'anon';
    let holdDuration = null;
    if (this.activeKeyPresses.has(slotKey)) {
      const downTs = this.activeKeyPresses.get(slotKey);
      holdDuration = Math.max(0, ts - downTs);
      this.activeKeyPresses.delete(slotKey);
    }

    this.onEvent({
      task_id: this.activeTaskId,
      timestamp: Number(ts.toFixed(3)),
      event_type: 'keyup',
      key_hold_duration: holdDuration !== null ? Number(holdDuration.toFixed(3)) : null,
      key_interval: null,
      pause_duration: null,
    });
  }
}
