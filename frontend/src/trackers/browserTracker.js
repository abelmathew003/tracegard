/**
 * Browser Interaction Telemetry Tracker (Module C).
 * Records button clicks, in-app navigation, scroll distance/speed, form timing,
 * task durations, and interaction sequences without accessing browser history.
 */

export class BrowserTracker {
  constructor({ sessionStartPerf, onEvent }) {
    this.sessionStartPerf = sessionStartPerf;
    this.onEvent = onEvent;
    this.activeTaskId = null;
    this.sequenceIndex = 0;
    this.lastClickTs = null;
    this.lastScrollTs = null;
    this.lastScrollTop = 0;
    this.taskStartedAt = null;
  }

  _now() {
    return Math.max(0, performance.now() - this.sessionStartPerf);
  }

  startTask(taskId) {
    const ts = this._now();
    this.activeTaskId = taskId;
    this.taskStartedAt = ts;
    this.sequenceIndex += 1;
    this.onEvent({
      task_id: taskId,
      timestamp: Number(ts.toFixed(3)),
      event_type: 'task_start',
      element_type: 'task_view',
      scroll_distance: 0,
      scroll_speed: 0,
      click_interval: null,
      interaction_duration: 0,
      sequence_index: this.sequenceIndex,
    });
  }

  completeTask(taskId) {
    const ts = this._now();
    const duration = this.taskStartedAt !== null ? Math.max(0, ts - this.taskStartedAt) : 0;
    this.sequenceIndex += 1;
    this.onEvent({
      task_id: taskId,
      timestamp: Number(ts.toFixed(3)),
      event_type: 'task_complete',
      element_type: 'task_view',
      scroll_distance: 0,
      scroll_speed: 0,
      click_interval: null,
      interaction_duration: Number(duration.toFixed(3)),
      sequence_index: this.sequenceIndex,
    });
  }

  recordButtonClick(elementType = 'button', interactionDuration = 0) {
    const ts = this._now();
    let clickInterval = null;
    if (this.lastClickTs !== null && ts >= this.lastClickTs) {
      clickInterval = ts - this.lastClickTs;
    }
    this.lastClickTs = ts;
    this.sequenceIndex += 1;

    this.onEvent({
      task_id: this.activeTaskId,
      timestamp: Number(ts.toFixed(3)),
      event_type: 'button_click',
      element_type: elementType,
      scroll_distance: 0,
      scroll_speed: 0,
      click_interval: clickInterval !== null ? Number(clickInterval.toFixed(3)) : null,
      interaction_duration: Number(interactionDuration.toFixed(3)),
      sequence_index: this.sequenceIndex,
    });
  }

  recordNavigation(elementType = 'tab') {
    const ts = this._now();
    this.sequenceIndex += 1;
    this.onEvent({
      task_id: this.activeTaskId,
      timestamp: Number(ts.toFixed(3)),
      event_type: 'navigation',
      element_type: elementType,
      scroll_distance: 0,
      scroll_speed: 0,
      click_interval: null,
      interaction_duration: 0,
      sequence_index: this.sequenceIndex,
    });
  }

  recordFormInteraction(elementType = 'form_control', interactionDuration = 0) {
    const ts = this._now();
    this.sequenceIndex += 1;
    this.onEvent({
      task_id: this.activeTaskId,
      timestamp: Number(ts.toFixed(3)),
      event_type: 'form_interaction',
      element_type: elementType,
      scroll_distance: 0,
      scroll_speed: 0,
      click_interval: null,
      interaction_duration: Number(interactionDuration.toFixed(3)),
      sequence_index: this.sequenceIndex,
    });
  }

  recordScroll(scrollTop, elementType = 'scroll_container') {
    const ts = this._now();
    const scrollDist = Math.abs(scrollTop - this.lastScrollTop);
    let scrollSpeed = 0;
    if (this.lastScrollTs !== null && ts > this.lastScrollTs) {
      const dtS = (ts - this.lastScrollTs) / 1000;
      if (dtS > 1e-4) {
        scrollSpeed = scrollDist / dtS;
      }
    }
    this.lastScrollTop = scrollTop;
    this.lastScrollTs = ts;
    this.sequenceIndex += 1;

    this.onEvent({
      task_id: this.activeTaskId,
      timestamp: Number(ts.toFixed(3)),
      event_type: 'scroll',
      element_type: elementType,
      scroll_distance: Number(scrollDist.toFixed(3)),
      scroll_speed: Number(scrollSpeed.toFixed(3)),
      click_interval: null,
      interaction_duration: 0,
      sequence_index: this.sequenceIndex,
    });
  }
}
