import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import {
  ArrowRight,
  Bot,
  CheckCircle2,
  Cpu,
  Globe,
  Keyboard,
  MousePointer2,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import { apiRequest } from '../api';
import TelemetryHUD from '../components/TelemetryHUD';
import { runInBrowserBotTasks } from '../trackers/inBrowserBotRunner';
import { SessionManager } from '../trackers/sessionManager';

const TASKS = [
  {
    id: 'mouse_natural',
    module: 'Module A1 • Mouse Dynamics',
    title: 'Natural Mouse Movement',
    instruction:
      'Move your cursor naturally around the dark telemetry field below for a few seconds, tracing smooth everyday gestures.',
  },
  {
    id: 'mouse_targets',
    module: 'Module A2 • Mouse Dynamics',
    title: 'Target-to-Target Precision',
    instruction: 'Move between and click each of the 5 sequential targets in order (1 → 5).',
  },
  {
    id: 'mouse_curve',
    module: 'Module A3 • Mouse Dynamics',
    title: 'Curved Path Tracking',
    instruction:
      'Follow the glowing cyan curve from START through waypoints W1, W2, W3 to END, clicking each node along the path.',
  },
  {
    id: 'mouse_random_buttons',
    module: 'Module A4 • Mouse Dynamics',
    title: 'Randomly Positioned Buttons',
    instruction: 'Click all 5 randomly positioned security probe buttons inside the arena.',
  },
  {
    id: 'mouse_speed_zones',
    module: 'Module A5 • Mouse Dynamics',
    title: 'Slow & Rapid Movement Zones',
    instruction:
      'Glide slowly across the Left Slow Zone, then sweep rapidly to click inside the Right Rapid Zone.',
  },
  {
    id: 'keyboard_dynamics',
    module: 'Module B • Keyboard Dynamics',
    title: 'Anonymous Keystroke Timing',
    instruction:
      'Type the practice sentence below naturally. Only key press/release timing intervals are recorded—never the typed characters.',
  },
  {
    id: 'browser_interaction',
    module: 'Module C • Browser Interactions',
    title: 'Browser Navigation, Scroll & Form Timing',
    instruction:
      'Switch between tabs, scroll through the research brief, select non-sensitive device preferences, and click the action controls before submitting.',
  },
];

const FALLBACK_PROMPTS = [
  'Network telemetry confirms all encrypted channels remain stable across nodes.',
  'Behavioural biometrics evaluate timing cadence without inspecting typed words.',
];

const TARGET_POSITIONS = [
  { left: '12%', top: '20%' },
  { left: '78%', top: '22%' },
  { left: '50%', top: '52%' },
  { left: '18%', top: '76%' },
  { left: '82%', top: '74%' },
];

export default function CollectionTasksPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  const isBotMode = searchParams.get('bot_mode') === '1';
  const botSimType = searchParams.get('sim_type') || 'straight_line';
  const autoRunBot = searchParams.get('auto_run') === '1';
  const isEmbedMode = searchParams.get('embed') === '1';

  const [session, setSession] = useState(() => {
    if (isBotMode) return null;
    if (location.state?.session) return location.state.session;
    return null;
  });

  const [taskIdx, setTaskIdx] = useState(0);
  const [wsStatus, setWsStatus] = useState('connecting');
  const [stats, setStats] = useState({
    mouseEvents: 0,
    clicks: 0,
    keyboardEvents: 0,
    scrollEvents: 0,
    browserEvents: 0,
    totalInteractions: 0,
    elapsedSeconds: 0,
  });

  const [trailPoints, setTrailPoints] = useState([]);
  const [targetsClicked, setTargetsClicked] = useState([]);
  const [curveNodesClicked, setCurveNodesClicked] = useState([]);
  const [randomBtnsClicked, setRandomBtnsClicked] = useState([]);
  const [zoneVisited, setZoneVisited] = useState({ slow: false, fast: false });

  const [prompts, setPrompts] = useState(FALLBACK_PROMPTS);
  const [promptIdx, setPromptIdx] = useState(0);
  const [typedPreviewLength, setTypedPreviewLength] = useState(0);

  const [activeBrowserTab, setActiveBrowserTab] = useState(0);
  const [scrollCount, setScrollCount] = useState(0);
  const [deviceType, setDeviceType] = useState('');
  const [ergonomicsPref, setErgonomicsPref] = useState('');
  const [comfortSlider, setComfortSlider] = useState(7);
  const [browserActionClicks, setBrowserActionClicks] = useState([]);

  const [completing, setCompleting] = useState(false);
  const [completedResult, setCompletedResult] = useState(null);
  const [withdrawing, setWithdrawing] = useState(false);
  const [withdrawn, setWithdrawn] = useState(false);
  const [error, setError] = useState('');

  const sessionManagerRef = useRef(null);
  const typingInputRef = useRef(null);
  const autoBotStartedRef = useRef(false);
  const autoBotRunningRef = useRef(false);
  const [autoBotProgress, setAutoBotProgress] = useState(null);

  const [randomPositions, setRandomPositions] = useState([
    { left: '16%', top: '20%' },
    { left: '72%', top: '22%' },
    { left: '45%', top: '48%' },
    { left: '20%', top: '74%' },
    { left: '74%', top: '72%' },
  ]);

  // Restore consented session from sessionStorage or redirect human users without consent
  useEffect(() => {
    if (isBotMode || session || withdrawn || completedResult || typeof window === 'undefined') return;
    const saved = window.sessionStorage.getItem('traceguard_active_session');
    if (saved) {
      try {
        setSession(JSON.parse(saved));
        return;
      } catch {
        // ignore invalid json
      }
    }
    navigate('/consent', { replace: true });
  }, [isBotMode, session, withdrawn, completedResult, navigate]);

  // Randomize prompt and button positions strictly on client after hydration
  useEffect(() => {
    setPromptIdx(Math.floor(Math.random() * 4));
    const slots = [
      { left: 10 + Math.random() * 14, top: 14 + Math.random() * 18 },
      { left: 66 + Math.random() * 18, top: 12 + Math.random() * 18 },
      { left: 38 + Math.random() * 18, top: 42 + Math.random() * 14 },
      { left: 12 + Math.random() * 18, top: 68 + Math.random() * 16 },
      { left: 68 + Math.random() * 16, top: 66 + Math.random() * 16 },
    ];
    setRandomPositions(
      slots.map((s) => ({ left: `${s.left.toFixed(1)}%`, top: `${s.top.toFixed(1)}%` }))
    );
  }, [session?.session_id]);

  // Fetch random non-sensitive practice prompts
  useEffect(() => {
    apiRequest('/api/prompts')
      .then((res) => {
        if (res?.prompts?.length) setPrompts(res.prompts);
      })
      .catch(() => {});
  }, []);

  // Initialize SessionManager ONLY once a valid session exists
  useEffect(() => {
    if (!session) return undefined;
    const manager = new SessionManager({
      session,
      onStatsChange: setStats,
      onWsStatusChange: setWsStatus,
    });
    sessionManagerRef.current = manager;
    manager.start();
    manager.setActiveTask(TASKS[0].id);

    const handleBeforeUnload = () => {
      if (!manager.stopped) {
        navigator.sendBeacon?.(`/api/sessions/${session.session_id}/abandon`);
      }
    };
    window.addEventListener('beforeunload', handleBeforeUnload);

    return () => {
      window.removeEventListener('beforeunload', handleBeforeUnload);
      if (!manager.stopped) {
        manager.markIncomplete();
      }
    };
  }, [session?.session_id]);

  // Attach privacy-preserving keyboard listener strictly during typing task
  useEffect(() => {
    const manager = sessionManagerRef.current;
    if (!manager) return;
    if (TASKS[taskIdx]?.id === 'keyboard_dynamics' && typingInputRef.current) {
      manager.attachKeyboardElement(typingInputRef.current);
    } else {
      manager.detachKeyboardElement();
    }
  }, [taskIdx, session]);

  async function handleStartBotSession() {
    setError('');
    try {
      const data = await apiRequest('/api/sessions', {
        method: 'POST',
        body: JSON.stringify({
          participant_id: `BOT-${botSimType.toUpperCase()}`,
          session_type: 'AUTOMATED_BOT',
          simulation_type: botSimType,
          consent_given: true,
          age_confirmed: true,
          metadata: {
            controlled_bot_simulation: true,
            runner: autoRunBot ? 'in_browser_dom_bot' : 'playwright_chromium',
          },
        }),
      });
      setSession(data.session);
    } catch (err) {
      const msg = err.message || 'Failed to initialize bot simulation session.';
      setError(msg);
      if (isEmbedMode && typeof window !== 'undefined' && window.parent !== window) {
        window.parent.postMessage({ type: 'TRACEGUARD_BOT_ERROR', message: msg }, window.location.origin);
      }
    }
  }

  // Auto-initialize bot session when launched with ?bot_mode=1&auto_run=1
  useEffect(() => {
    if (!isBotMode || !autoRunBot || session || completedResult || autoBotStartedRef.current) return;
    autoBotStartedRef.current = true;
    handleStartBotSession();
  }, [isBotMode, autoRunBot, session, completedResult]);

  // Execute all 7 DOM bot tasks automatically once session is active
  useEffect(() => {
    if (!isBotMode || !autoRunBot || !session || completedResult || autoBotRunningRef.current) return;
    autoBotRunningRef.current = true;
    runInBrowserBotTasks({
      simType: botSimType,
      onProgress: (prog) => {
        setAutoBotProgress(prog);
        if (isEmbedMode && window.parent !== window) {
          window.parent.postMessage(
            { type: 'TRACEGUARD_BOT_PROGRESS', progress: prog, sessionId: session.session_id },
            window.location.origin
          );
        }
      },
    }).catch((err) => {
      const msg = err.message || 'In-browser bot execution failed.';
      setError(msg);
      if (isEmbedMode && window.parent !== window) {
        window.parent.postMessage({ type: 'TRACEGUARD_BOT_ERROR', message: msg }, window.location.origin);
      }
    });
  }, [isBotMode, autoRunBot, session, completedResult, botSimType, isEmbedMode]);

  // Notify parent dashboard frame when embedded bot completes
  useEffect(() => {
    if (isEmbedMode && completedResult && typeof window !== 'undefined' && window.parent !== window) {
      window.parent.postMessage(
        { type: 'TRACEGUARD_BOT_COMPLETE', result: completedResult },
        window.location.origin
      );
    }
  }, [isEmbedMode, completedResult]);

  async function handleNextTask() {
    const manager = sessionManagerRef.current;
    const currentTask = TASKS[taskIdx];
    if (manager) {
      manager.browserTracker.recordButtonClick('next_task_button');
      await manager.completeActiveTask(currentTask.id);
    }
    const nextIdx = taskIdx + 1;
    if (nextIdx < TASKS.length) {
      setTaskIdx(nextIdx);
      if (manager) {
        manager.setActiveTask(TASKS[nextIdx].id);
      }
    }
  }

  async function handleCompleteSession() {
    const manager = sessionManagerRef.current;
    if (!manager || completing) return;
    setCompleting(true);
    setError('');
    try {
      manager.browserTracker.recordButtonClick('complete_session_button');
      manager.browserTracker.completeTask(TASKS[taskIdx].id);
      const res = await manager.completeSession({
        tasks_completed: TASKS.length,
        device_category_selected: deviceType || 'unspecified',
      });
      sessionStorage.removeItem('traceguard_active_session');
      setCompletedResult(res);
    } catch (err) {
      setError(err.message || 'Failed to complete and extract session features.');
    } finally {
      setCompleting(false);
    }
  }

  async function handleWithdraw() {
    const manager = sessionManagerRef.current;
    if (!manager) return;
    setWithdrawing(true);
    try {
      await manager.withdrawAndDelete();
      sessionStorage.removeItem('traceguard_active_session');
      setWithdrawn(true);
      setSession(null);
    } catch (err) {
      setError(err.message || 'Failed to withdraw session.');
    } finally {
      setWithdrawing(false);
    }
  }

  if (withdrawn) {
    return (
      <div className="max-w-2xl mx-auto px-4 py-16 text-center">
        <div className="tg-card p-8 border-rose-500/30">
          <CheckCircle2 className="w-12 h-12 text-rose-400 mx-auto mb-4" />
          <h1 className="text-2xl font-bold text-white">Consent Withdrawn & Data Deleted</h1>
          <p className="text-sm text-slate-400 mt-2">
            Your session and all raw behavioural telemetry records have been permanently deleted
            from the Supabase database.
          </p>
          <Link
            to="/"
            className="inline-flex items-center gap-2 mt-6 px-5 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-white text-sm font-medium"
          >
            Return to Home
          </Link>
        </div>
      </div>
    );
  }

  // Bot staging view for Playwright automation
  if (isBotMode && !session && !completedResult) {
    return (
      <div className="max-w-2xl mx-auto px-4 py-16">
        <div className="tg-card p-8 border-amber-500/30 text-center">
          <Bot className="w-12 h-12 text-amber-400 mx-auto mb-4" />
          <span className="text-xs font-mono uppercase tracking-widest text-amber-300">
            Controlled Research Simulation Mode
          </span>
          <h1 className="text-2xl font-bold text-white mt-2">
            Playwright Bot Simulation: <code className="text-cyan-300">{botSimType}</code>
          </h1>
          <p className="text-sm text-slate-400 mt-3">
            Sessions initiated from this endpoint are permanently tagged with{' '}
            <code className="text-amber-300">session_label = BOT</code> and{' '}
            <code className="text-amber-300">data_origin = SCRIPTED_BOT</code>.
          </p>
          {error && <p className="text-rose-400 text-sm mt-3">{error}</p>}
          <button
            type="button"
            data-testid="start-bot-session-btn"
            onClick={handleStartBotSession}
            className="mt-6 px-6 py-3 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-sm transition-colors"
          >
            Initialize Automated Bot Session
          </button>
        </div>
      </div>
    );
  }

  if (completedResult) {
    const feat = completedResult.extracted_features || {};
    const sess = completedResult.session || {};
    return (
      <div className="max-w-3xl mx-auto px-4 py-12">
        <div
          data-testid="session-complete-banner"
          className="tg-card p-8 border-emerald-500/35"
        >
          <div className="flex items-center gap-3 text-emerald-400 mb-3">
            <CheckCircle2 className="w-8 h-8" />
            <div>
              <span className="text-xs font-mono uppercase tracking-widest">
                Session Saved & Preprocessed
              </span>
              <h1 className="text-2xl font-bold text-white">
                Behavioural Session Submitted Successfully
              </h1>
            </div>
          </div>

          <p className="text-sm text-slate-300 mt-2">
            Thank you for contributing to the TraceGuard academic dataset. Your session has been
            validated, preprocessed, and stored in Supabase PostgreSQL.
          </p>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-6">
            <div className="bg-slate-950/80 border border-slate-800 rounded-lg p-3">
              <div className="text-[11px] text-slate-400">Session ID</div>
              <div className="font-mono text-xs font-semibold text-cyan-300 mt-1">
                {sess.session_id}
              </div>
            </div>
            <div className="bg-slate-950/80 border border-slate-800 rounded-lg p-3">
              <div className="text-[11px] text-slate-400">Assigned Label</div>
              <div className="font-mono text-sm font-bold text-emerald-300 mt-1">
                {sess.session_label}
              </div>
            </div>
            <div className="bg-slate-950/80 border border-slate-800 rounded-lg p-3">
              <div className="text-[11px] text-slate-400">Quality Status</div>
              <div className="font-mono text-xs font-semibold text-white mt-1">
                {feat.quality_status || sess.quality_status}
              </div>
            </div>
            <div className="bg-slate-950/80 border border-slate-800 rounded-lg p-3">
              <div className="text-[11px] text-slate-400">Duration</div>
              <div className="font-mono text-sm font-semibold text-white mt-1">
                {Number(feat.session_duration || sess.duration || 0).toFixed(2)}s
              </div>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 mt-3">
            <div className="bg-slate-950/60 border border-slate-800/80 rounded-lg p-3 text-xs">
              <span className="text-slate-400">Avg Mouse Speed:</span>{' '}
              <span className="font-mono text-cyan-300">{Number(feat.average_speed || 0).toFixed(1)} px/s</span>
            </div>
            <div className="bg-slate-950/60 border border-slate-800/80 rounded-lg p-3 text-xs">
              <span className="text-slate-400">Avg Key Hold:</span>{' '}
              <span className="font-mono text-cyan-300">{Number(feat.average_key_hold_duration || 0).toFixed(1)} ms</span>
            </div>
            <div className="bg-slate-950/60 border border-slate-800/80 rounded-lg p-3 text-xs">
              <span className="text-slate-400">Total Interactions:</span>{' '}
              <span className="font-mono text-cyan-300">{feat.total_interactions || 0}</span>
            </div>
          </div>

          {feat.quality_warnings?.length > 0 && (
            <div className="mt-5 p-4 rounded-xl bg-amber-500/10 border border-amber-500/30">
              <div className="text-xs font-semibold text-amber-300 mb-1.5">
                Data Quality Notices ({feat.quality_warnings.length})
              </div>
              <ul className="text-xs text-amber-200/80 space-y-1">
                {feat.quality_warnings.map((w, idx) => (
                  <li key={idx}>• [{w.code}] {w.message}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="mt-7 flex flex-wrap gap-3">
            <Link
              to="/consent"
              className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-white text-sm font-semibold"
            >
              Start Another Session
            </Link>
            <Link
              to="/"
              className="px-5 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-sm font-medium"
            >
              Back to Home
            </Link>
          </div>
        </div>
      </div>
    );
  }

  if (!session) return null;

  const currentTask = TASKS[taskIdx];
  const progressPct = Math.round(((taskIdx + 1) / TASKS.length) * 100);
  const currentPrompt = prompts[promptIdx % prompts.length] || FALLBACK_PROMPTS[0];

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      <TelemetryHUD
        session={session}
        stats={stats}
        wsStatus={wsStatus}
        onWithdraw={handleWithdraw}
        withdrawing={withdrawing}
      />

      {/* Task Progress Header */}
      <div className="mb-6">
        <div className="flex items-center justify-between text-xs font-mono text-slate-400 mb-2">
          <span>
            TASK {taskIdx + 1} OF {TASKS.length} • {currentTask.module}
          </span>
          <span className="text-cyan-400">{progressPct}%</span>
        </div>
        <div className="w-full h-2 rounded-full bg-slate-900 border border-slate-800 overflow-hidden">
          <div
            className="h-full bg-gradient-to-r from-cyan-500 to-blue-500 transition-all duration-300"
            style={{ width: `${progressPct}%` }}
          />
        </div>
      </div>

      {error && (
        <div className="mb-4 p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm flex items-center gap-2">
          <ShieldAlert className="w-4 h-4 shrink-0" />
          {error}
        </div>
      )}

      {/* Active Task Workspace */}
      <div className="tg-card p-6 sm:p-8">
        <div className="flex items-start justify-between gap-4 mb-6">
          <div>
            <h1 className="text-2xl font-bold text-white">{currentTask.title}</h1>
            <p className="text-sm text-slate-300 mt-1">{currentTask.instruction}</p>
          </div>
          <span className="shrink-0 px-3 py-1 rounded-lg bg-blue-500/10 border border-blue-500/30 text-blue-300 font-mono text-xs">
            {currentTask.id}
          </span>
        </div>

        {/* TASK 1: Natural Mouse Movement */}
        {currentTask.id === 'mouse_natural' && (
          <div
            data-testid="mouse-natural-canvas"
            onMouseMove={(e) => {
              const rect = e.currentTarget.getBoundingClientRect();
              const pt = { x: e.clientX - rect.left, y: e.clientY - rect.top };
              setTrailPoints((prev) => [...prev.slice(-45), pt]);
            }}
            className="relative h-80 rounded-xl bg-slate-950 border border-cyan-500/25 overflow-hidden select-none cursor-crosshair"
          >
            <div className="absolute inset-0 cyber-grid opacity-60 pointer-events-none" />
            <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
              <div className="text-center">
                <MousePointer2 className="w-8 h-8 text-cyan-400/70 mx-auto mb-2" />
                <p className="text-xs font-mono text-slate-400">
                  Move cursor naturally inside this telemetry arena ({trailPoints.length} trail samples rendered)
                </p>
              </div>
            </div>
            <svg className="absolute inset-0 w-full h-full pointer-events-none">
              {trailPoints.length > 1 && (
                <polyline
                  fill="none"
                  stroke="#06b6d4"
                  strokeWidth="2.5"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  points={trailPoints.map((p) => `${p.x},${p.y}`).join(' ')}
                />
              )}
            </svg>
          </div>
        )}

        {/* TASK 2: Target-to-Target Movement */}
        {currentTask.id === 'mouse_targets' && (
          <div className="relative h-80 rounded-xl bg-slate-950 border border-slate-800 overflow-hidden">
            <div className="absolute inset-0 cyber-grid opacity-50 pointer-events-none" />
            {TARGET_POSITIONS.map((pos, idx) => {
              const done = targetsClicked.includes(idx);
              return (
                <button
                  key={idx}
                  type="button"
                  data-testid={`target-node-${idx}`}
                  onClick={() => {
                    sessionManagerRef.current?.browserTracker.recordButtonClick(`target_node_${idx}`);
                    if (!done) setTargetsClicked((prev) => [...prev, idx]);
                  }}
                  style={{ left: pos.left, top: pos.top }}
                  className={`absolute -translate-x-1/2 -translate-y-1/2 w-12 h-12 rounded-full font-mono text-sm font-bold transition-all border-2 ${
                    done
                      ? 'bg-emerald-500/25 border-emerald-400 text-emerald-200 scale-95'
                      : 'bg-cyan-500/20 border-cyan-400 text-cyan-200 hover:scale-110 shadow-lg shadow-cyan-500/20'
                  }`}
                >
                  {done ? '✓' : idx + 1}
                </button>
              );
            })}
            <div className="absolute bottom-3 right-4 text-xs font-mono text-slate-400">
              Targets clicked: {targetsClicked.length} / 5
            </div>
          </div>
        )}

        {/* TASK 3: Curved Path Following */}
        {currentTask.id === 'mouse_curve' && (
          <div className="relative h-80 rounded-xl bg-slate-950 border border-slate-800 overflow-hidden">
            <svg
              data-testid="curved-path-svg"
              viewBox="0 0 800 320"
              className="w-full h-full"
            >
              <path
                d="M 80 240 C 200 40, 340 40, 400 160 C 460 280, 600 280, 720 80"
                fill="none"
                stroke="rgba(6, 182, 212, 0.35)"
                strokeWidth="16"
                strokeLinecap="round"
              />
              <path
                d="M 80 240 C 200 40, 340 40, 400 160 C 460 280, 600 280, 720 80"
                fill="none"
                stroke="#06b6d4"
                strokeWidth="3"
                strokeDasharray="8 6"
              />
            </svg>

            {[
              { id: 'curve-start', label: 'START', left: '10%', top: '75%' },
              { id: 'curve-wp-1', label: 'W1', left: '32%', top: '28%' },
              { id: 'curve-wp-2', label: 'W2', left: '50%', top: '50%' },
              { id: 'curve-wp-3', label: 'W3', left: '68%', top: '72%' },
              { id: 'curve-end', label: 'END', left: '90%', top: '25%' },
            ].map((node) => {
              const hit = curveNodesClicked.includes(node.id);
              return (
                <button
                  key={node.id}
                  type="button"
                  data-testid={node.id}
                  onClick={() => {
                    sessionManagerRef.current?.browserTracker.recordButtonClick(node.id);
                    if (!hit) setCurveNodesClicked((prev) => [...prev, node.id]);
                  }}
                  style={{ left: node.left, top: node.top }}
                  className={`absolute -translate-x-1/2 -translate-y-1/2 px-3 py-1.5 rounded-full text-xs font-mono font-bold border transition-all ${
                    hit
                      ? 'bg-emerald-500/30 border-emerald-400 text-emerald-200'
                      : 'bg-blue-600/30 border-cyan-400 text-white hover:bg-cyan-500/30'
                  }`}
                >
                  {node.label}
                </button>
              );
            })}
          </div>
        )}

        {/* TASK 4: Randomly Positioned Buttons */}
        {currentTask.id === 'mouse_random_buttons' && (
          <div className="relative h-80 rounded-xl bg-slate-950 border border-slate-800 overflow-hidden">
            <div className="absolute inset-0 cyber-grid opacity-50 pointer-events-none" />
            {randomPositions.map((pos, idx) => {
              const clicked = randomBtnsClicked.includes(idx);
              return (
                <button
                  key={idx}
                  type="button"
                  data-testid={`random-btn-${idx}`}
                  onClick={() => {
                    sessionManagerRef.current?.browserTracker.recordButtonClick(`random_btn_${idx}`);
                    if (!clicked) setRandomBtnsClicked((prev) => [...prev, idx]);
                  }}
                  style={{ left: pos.left, top: pos.top }}
                  className={`absolute -translate-x-1/2 -translate-y-1/2 px-4 py-2 rounded-lg text-xs font-mono font-semibold border transition-all ${
                    clicked
                      ? 'bg-emerald-500/20 border-emerald-400 text-emerald-200'
                      : 'bg-slate-900 border-blue-500/50 text-cyan-200 hover:bg-blue-600/30'
                  }`}
                >
                  {clicked ? `Node #${idx + 1} ✓` : `Probe #${idx + 1}`}
                </button>
              );
            })}
          </div>
        )}

        {/* TASK 5: Slow & Fast Movement Zones */}
        {currentTask.id === 'mouse_speed_zones' && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-6 h-72">
            <div
              data-testid="slow-zone"
              onMouseMove={() => {
                if (!zoneVisited.slow) setZoneVisited((z) => ({ ...z, slow: true }));
              }}
              className={`rounded-xl border-2 border-dashed p-6 flex flex-col items-center justify-center text-center transition-colors ${
                zoneVisited.slow
                  ? 'bg-blue-950/30 border-cyan-400'
                  : 'bg-slate-950 border-slate-700'
              }`}
            >
              <Sparkles className="w-8 h-8 text-cyan-400 mb-3" />
              <h3 className="font-semibold text-white">Slow Precision Zone</h3>
              <p className="text-xs text-slate-400 mt-2">
                Move slowly and deliberately inside this left panel.
              </p>
              <span className="mt-3 text-xs font-mono text-cyan-300">
                {zoneVisited.slow ? 'Slow traversal captured ✓' : 'Awaiting slow motion'}
              </span>
            </div>

            <div
              data-testid="fast-zone"
              onClick={() => setZoneVisited((z) => ({ ...z, fast: true }))}
              className={`rounded-xl border-2 border-dashed p-6 flex flex-col items-center justify-center text-center cursor-pointer transition-colors ${
                zoneVisited.fast
                  ? 'bg-emerald-950/30 border-emerald-400'
                  : 'bg-slate-950 border-slate-700 hover:border-blue-400'
              }`}
            >
              <Cpu className="w-8 h-8 text-blue-400 mb-3" />
              <h3 className="font-semibold text-white">Rapid Traversal Zone</h3>
              <p className="text-xs text-slate-400 mt-2">
                Sweep rapidly from left to right and click inside this zone.
              </p>
              <span className="mt-3 text-xs font-mono text-blue-300">
                {zoneVisited.fast ? 'Rapid sweep & click captured ✓' : 'Click inside after sweeping'}
              </span>
            </div>
          </div>
        )}

        {/* TASK 6: Keyboard Dynamics */}
        {currentTask.id === 'keyboard_dynamics' && (
          <div className="space-y-5">
            <div className="p-4 rounded-xl bg-emerald-500/5 border border-emerald-500/25 flex items-start gap-3 text-xs text-emerald-200">
              <Keyboard className="w-4 h-4 mt-0.5 shrink-0 text-emerald-400" />
              <span>
                <strong>Privacy Notice:</strong> Keystroke content is never saved or transmitted. Only
                anonymous press/release timestamps, hold durations, and inter-key intervals are recorded.
              </span>
            </div>

            <div className="p-5 rounded-xl bg-slate-950 border border-slate-800">
              <div className="text-xs font-mono text-slate-400 mb-2">PRACTICE PROMPT (NON-SENSITIVE)</div>
              <p
                data-testid="typing-prompt-text"
                className="font-mono text-base text-cyan-200 leading-relaxed select-none"
              >
                {currentPrompt}
              </p>
            </div>

            <div>
              <label className="block text-xs text-slate-400 mb-2">
                Type the sentence above naturally inside this box:
              </label>
              <textarea
                ref={typingInputRef}
                data-testid="typing-input"
                rows={3}
                onChange={(e) => setTypedPreviewLength(e.target.value.length)}
                placeholder="Start typing the practice prompt here..."
                className="w-full px-4 py-3 rounded-xl bg-slate-950 border border-slate-700 text-slate-100 font-mono text-sm focus:outline-none focus:border-cyan-400"
              />
              <div className="mt-2 flex items-center justify-between text-xs font-mono text-slate-400">
                <span>Local keystrokes typed: {typedPreviewLength} chars (discarded locally)</span>
                <span className="text-cyan-300">
                  Timing events captured: {stats.keyboardEvents}
                </span>
              </div>
            </div>
          </div>
        )}

        {/* TASK 7: Browser Interaction Collection */}
        {currentTask.id === 'browser_interaction' && (
          <div className="space-y-6">
            {/* In-app navigation tabs */}
            <div>
              <div className="text-xs font-mono text-slate-400 mb-2 flex items-center gap-1.5">
                <Globe className="w-3.5 h-3.5 text-cyan-400" />
                1. In-App Tab Navigation
              </div>
              <div className="flex flex-wrap gap-2">
                {['Protocol Overview', 'Telemetry Ethics', 'Feature Vector'].map((tabLabel, idx) => (
                  <button
                    key={tabLabel}
                    type="button"
                    data-testid={`browser-tab-${idx}`}
                    onClick={() => {
                      setActiveBrowserTab(idx);
                      sessionManagerRef.current?.browserTracker.recordNavigation(`tab_${idx}`);
                    }}
                    className={`px-4 py-2 rounded-lg text-xs font-medium border transition-colors ${
                      activeBrowserTab === idx
                        ? 'bg-cyan-500/20 border-cyan-400 text-cyan-200'
                        : 'bg-slate-950 border-slate-800 text-slate-400 hover:text-white'
                    }`}
                  >
                    {tabLabel}
                  </button>
                ))}
              </div>
            </div>

            {/* Scrollable container */}
            <div>
              <div className="text-xs font-mono text-slate-400 mb-2">
                2. Scroll Dynamics Container (Scroll down to inspect notes — {scrollCount} scroll events)
              </div>
              <div
                data-testid="browser-scroll-box"
                onScroll={(e) => {
                  setScrollCount((c) => c + 1);
                  sessionManagerRef.current?.browserTracker.recordScroll(
                    e.currentTarget.scrollTop,
                    'research_brief_scrollbox'
                  );
                }}
                className="h-36 overflow-y-auto rounded-xl bg-slate-950 border border-slate-800 p-4 text-xs text-slate-300 space-y-3 leading-relaxed"
              >
                <p>
                  <strong>Behavioural Biometrics Context:</strong> Unlike static CAPTCHA challenges
                  that interrupt user workflows, passive behavioural intelligence analyses natural
                  motor-control patterns over time.
                </p>
                <p>
                  Human pointer trajectories exhibit subtle physiological acceleration curves,
                  Fitts&apos; Law deceleration near targets, and micro-corrective curvature.
                </p>
                <p>
                  Automated bots often follow parametric interpolation (linear or smooth cubic Bezier),
                  constant-velocity steps, or fixed-cadence synthetic delays.
                </p>
                <p>
                  Keystroke dynamics reinforce spatial telemetry by comparing key hold durations and
                  cognitive pause distributions across sessions.
                </p>
                <p>
                  All collected records preserve session identifiers so researchers can enforce strict
                  group-aware train/test splits without leakage.
                </p>
              </div>
            </div>

            {/* Non-sensitive form interaction timing */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 p-4 rounded-xl bg-slate-950/70 border border-slate-800">
              <div>
                <label className="block text-xs text-slate-400 mb-1.5">
                  3. Input Device Category (Non-Personal)
                </label>
                <select
                  data-testid="form-select-device"
                  value={deviceType}
                  onChange={(e) => {
                    setDeviceType(e.target.value);
                    sessionManagerRef.current?.browserTracker.recordFormInteraction('select_device');
                  }}
                  className="w-full px-3 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs text-white"
                >
                  <option value="">Select device...</option>
                  <option value="desktop_mouse">External Mouse</option>
                  <option value="laptop_trackpad">Laptop Trackpad</option>
                  <option value="automated_agent">Automated Test Agent</option>
                </select>
              </div>

              <div>
                <label className="block text-xs text-slate-400 mb-1.5">
                  Task Clarity Rating
                </label>
                <div className="flex gap-2">
                  {['Clear', 'Moderate'].map((opt, idx) => (
                    <button
                      key={opt}
                      type="button"
                      data-testid={`form-radio-ergonomics-${idx}`}
                      onClick={() => {
                        setErgonomicsPref(opt);
                        sessionManagerRef.current?.browserTracker.recordFormInteraction(
                          `radio_clarity_${idx}`
                        );
                      }}
                      className={`flex-1 py-2 rounded-lg text-xs border ${
                        ergonomicsPref === opt
                          ? 'bg-blue-600/30 border-blue-400 text-white'
                          : 'bg-slate-900 border-slate-700 text-slate-400'
                      }`}
                    >
                      {opt}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label className="block text-xs text-slate-400 mb-1.5">
                  Interaction Comfort ({comfortSlider}/10)
                </label>
                <input
                  type="range"
                  data-testid="form-range-comfort"
                  min={1}
                  max={10}
                  value={comfortSlider}
                  onChange={(e) => {
                    setComfortSlider(Number(e.target.value));
                    sessionManagerRef.current?.browserTracker.recordFormInteraction('range_comfort');
                  }}
                  className="w-full accent-cyan-500 mt-1.5"
                />
              </div>
            </div>

            {/* Action buttons */}
            <div className="flex flex-wrap gap-3">
              {['Verify Telemetry Sync', 'Log Interaction Checkpoint'].map((lbl, idx) => (
                <button
                  key={lbl}
                  type="button"
                  data-testid={`browser-action-btn-${idx}`}
                  onClick={() => {
                    sessionManagerRef.current?.browserTracker.recordButtonClick(`action_btn_${idx}`);
                    if (!browserActionClicks.includes(idx)) {
                      setBrowserActionClicks((p) => [...p, idx]);
                    }
                  }}
                  className={`px-4 py-2 rounded-lg text-xs font-medium border transition-colors ${
                    browserActionClicks.includes(idx)
                      ? 'bg-emerald-500/20 border-emerald-400 text-emerald-200'
                      : 'bg-slate-900 border-slate-700 text-slate-200 hover:border-cyan-400'
                  }`}
                >
                  {browserActionClicks.includes(idx) ? `${lbl} ✓` : lbl}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Footer Controls */}
        <div className="mt-8 pt-5 border-t border-slate-800 flex items-center justify-between">
          <span className="text-xs text-slate-400 font-mono">
            {taskIdx < TASKS.length - 1
              ? 'Proceed to the next behavioural module when ready.'
              : 'All 4 modalities captured. Ready to finalize & preprocess session.'}
          </span>

          {taskIdx < TASKS.length - 1 ? (
            <button
              type="button"
              data-testid="next-task-btn"
              onClick={handleNextTask}
              className="inline-flex items-center gap-2 px-6 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white text-sm font-semibold shadow-md transition-all"
            >
              Next Task
              <ArrowRight className="w-4 h-4" />
            </button>
          ) : (
            <button
              type="button"
              data-testid="complete-session-btn"
              disabled={completing}
              onClick={handleCompleteSession}
              className="inline-flex items-center gap-2 px-6 py-2.5 rounded-xl bg-gradient-to-r from-emerald-500 to-cyan-600 hover:from-emerald-400 hover:to-cyan-500 text-white text-sm font-semibold shadow-md disabled:opacity-50 transition-all"
            >
              <CheckCircle2 className="w-4 h-4" />
              {completing ? 'Processing & Saving...' : 'Complete & Submit Session'}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
