/**
 * Session Behaviour & Telemetry Coordinator (Module D).
 * Streams batched behavioural events via WebSocket (with REST fallback),
 * maintains live session counters, and manages consent-enforced completion/withdrawal.
 */

import { apiRequest, buildWsUrl } from '../api';
import { BrowserTracker } from './browserTracker';
import { KeyboardTracker } from './keyboardTracker';
import { MouseTracker } from './mouseTracker';

export class SessionManager {
  constructor({ session, onStatsChange, onWsStatusChange }) {
    this.session = session;
    this.sessionId = session.session_id;
    this.sessionStartPerf = performance.now();
    this.onStatsChange = onStatsChange;
    this.onWsStatusChange = onWsStatusChange;

    this.mouseBuffer = [];
    this.keyboardBuffer = [];
    this.browserBuffer = [];

    this.stats = {
      mouseEvents: 0,
      clicks: 0,
      keyboardEvents: 0,
      scrollEvents: 0,
      browserEvents: 0,
      totalInteractions: 0,
      elapsedSeconds: 0,
    };

    this.ws = null;
    this.wsReady = false;
    this.flushTimer = null;
    this.clockTimer = null;
    this.isFlushing = false;
    this.stopped = false;

    this.mouseTracker = new MouseTracker({
      sessionStartPerf: this.sessionStartPerf,
      onEvent: (ev) => {
        this.mouseBuffer.push(ev);
        this.stats.mouseEvents += 1;
        if (ev.event_type === 'click') this.stats.clicks += 1;
        if (ev.event_type === 'wheel') this.stats.scrollEvents += 1;
        this.stats.totalInteractions += 1;
        this._emitStats();
      },
    });

    this.keyboardTracker = new KeyboardTracker({
      sessionStartPerf: this.sessionStartPerf,
      onEvent: (ev) => {
        this.keyboardBuffer.push(ev);
        this.stats.keyboardEvents += 1;
        this.stats.totalInteractions += 1;
        this._emitStats();
      },
    });

    this.browserTracker = new BrowserTracker({
      sessionStartPerf: this.sessionStartPerf,
      onEvent: (ev) => {
        this.browserBuffer.push(ev);
        this.stats.browserEvents += 1;
        if (ev.event_type === 'button_click') this.stats.clicks += 1;
        if (ev.event_type === 'scroll') this.stats.scrollEvents += 1;
        this.stats.totalInteractions += 1;
        this._emitStats();
      },
    });
  }

  start() {
    this.mouseTracker.attach(window);
    this._connectWebSocket();

    this.flushTimer = setInterval(() => {
      this.flush();
    }, 1200);

    this.clockTimer = setInterval(() => {
      this.stats.elapsedSeconds = Math.floor((performance.now() - this.sessionStartPerf) / 1000);
      this._emitStats();
    }, 500);
  }

  _emitStats() {
    if (this.onStatsChange) {
      this.onStatsChange({ ...this.stats });
    }
  }

  _connectWebSocket() {
    if (typeof window === 'undefined') return;
    const isLocal =
      window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1';
    const wsEnabled = isLocal || import.meta.env.VITE_ENABLE_WS === 'true';
    if (!wsEnabled) {
      this.wsReady = false;
      if (this.onWsStatusChange) this.onWsStatusChange('rest_fallback');
      return;
    }

    try {
      const ws = new WebSocket(buildWsUrl(this.sessionId));
      this.ws = ws;
      ws.onopen = () => {
        this.wsReady = true;
        if (this.onWsStatusChange) this.onWsStatusChange('connected');
      };
      ws.onclose = () => {
        this.wsReady = false;
        if (this.onWsStatusChange) this.onWsStatusChange('rest_fallback');
      };
      ws.onerror = () => {
        this.wsReady = false;
        if (this.onWsStatusChange) this.onWsStatusChange('rest_fallback');
      };
    } catch {
      this.wsReady = false;
      if (this.onWsStatusChange) this.onWsStatusChange('rest_fallback');
    }
  }

  setActiveTask(taskId) {
    this.mouseTracker.setTask(taskId);
    this.keyboardTracker.setTask(taskId);
    this.browserTracker.startTask(taskId);
  }

  completeActiveTask(taskId) {
    this.browserTracker.completeTask(taskId);
    return this.flush();
  }

  attachKeyboardElement(el) {
    this.keyboardTracker.attach(el);
  }

  detachKeyboardElement() {
    this.keyboardTracker.detach();
  }

  async flush() {
    if (this.isFlushing) return;
    if (
      this.mouseBuffer.length === 0 &&
      this.keyboardBuffer.length === 0 &&
      this.browserBuffer.length === 0
    ) {
      return;
    }

    this.isFlushing = true;
    const payload = {
      mouse_events: this.mouseBuffer.splice(0, this.mouseBuffer.length),
      keyboard_events: this.keyboardBuffer.splice(0, this.keyboardBuffer.length),
      browser_events: this.browserBuffer.splice(0, this.browserBuffer.length),
    };

    try {
      if (this.wsReady && this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify(payload));
      } else {
        await apiRequest(`/api/sessions/${this.sessionId}/events`, {
          method: 'POST',
          body: JSON.stringify(payload),
        });
      }
    } catch {
      // Fallback to REST if WS send threw synchronously, or restore buffer if offline
      try {
        await apiRequest(`/api/sessions/${this.sessionId}/events`, {
          method: 'POST',
          body: JSON.stringify(payload),
        });
      } catch {
        this.mouseBuffer.unshift(...payload.mouse_events);
        this.keyboardBuffer.unshift(...payload.keyboard_events);
        this.browserBuffer.unshift(...payload.browser_events);
      }
    } finally {
      this.isFlushing = false;
    }
  }

  async completeSession(extraMetadata = {}) {
    this.stopped = true;
    this.stopTrackers();
    // Wait briefly for any in-flight flush then drain remaining buffers via REST
    let waits = 0;
    while (this.isFlushing && waits < 20) {
      await new Promise((r) => setTimeout(r, 50));
      waits += 1;
    }
    if (
      this.mouseBuffer.length > 0 ||
      this.keyboardBuffer.length > 0 ||
      this.browserBuffer.length > 0
    ) {
      const payload = {
        mouse_events: this.mouseBuffer.splice(0, this.mouseBuffer.length),
        keyboard_events: this.keyboardBuffer.splice(0, this.keyboardBuffer.length),
        browser_events: this.browserBuffer.splice(0, this.browserBuffer.length),
      };
      await apiRequest(`/api/sessions/${this.sessionId}/events`, {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    }

    const durationSec = (performance.now() - this.sessionStartPerf) / 1000;
    return apiRequest(`/api/sessions/${this.sessionId}/complete`, {
      method: 'POST',
      body: JSON.stringify({
        duration: Number(durationSec.toFixed(3)),
        completion_status: 'COMPLETED',
        metadata: {
          viewport_width: window.innerWidth,
          viewport_height: window.innerHeight,
          ...extraMetadata,
        },
      }),
    });
  }

  async withdrawAndDelete() {
    this.stopped = true;
    this.stopTrackers();
    return apiRequest(`/api/sessions/${this.sessionId}`, {
      method: 'DELETE',
    });
  }

  async markIncomplete() {
    if (this.stopped) return;
    this.stopped = true;
    this.stopTrackers();
    try {
      await this.flush();
      await apiRequest(`/api/sessions/${this.sessionId}/abandon`, { method: 'POST' });
    } catch {
      // ignore unmount errors
    }
  }

  stopTrackers() {
    this.mouseTracker.detach();
    this.keyboardTracker.detach();
    if (this.flushTimer) clearInterval(this.flushTimer);
    if (this.clockTimer) clearInterval(this.clockTimer);
    if (this.ws) {
      try {
        this.ws.close();
      } catch {
        // ignore
      }
    }
  }
}
