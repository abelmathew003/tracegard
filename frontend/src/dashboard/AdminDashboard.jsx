import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Bot,
  CheckCircle2,
  Database,
  Download,
  Eye,
  FolderSync,
  Globe,
  Keyboard,
  LogOut,
  MousePointer2,
  Play,
  RefreshCw,
  Trash2,
  Users,
  X,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  apiRequest,
  clearAdminToken,
  downloadProtectedExport,
  getAdminToken,
} from '../api';
import AdminLogin from './AdminLogin';

const BOT_TYPES = [
  { id: 'straight_line', name: 'Straight-Line Movement Bot' },
  { id: 'bezier_curve', name: 'Bezier Curve Movement Bot' },
  { id: 'random_jitter', name: 'Random Jitter Movement Bot' },
  { id: 'constant_speed', name: 'Constant-Speed Movement Bot' },
  { id: 'automated_clicking', name: 'Automated Clicking Bot' },
  { id: 'replay_based', name: 'Replay-Based Movement Bot' },
  { id: 'automated_keyboard', name: 'Automated Keyboard Timing Bot' },
];

const CHART_TOOLTIP_STYLE = {
  backgroundColor: '#060e22',
  border: '1px solid #1e3a5f',
  borderRadius: '8px',
  color: '#e2e8f0',
  fontSize: '12px',
};

export default function AdminDashboard() {
  const [authenticated, setAuthenticated] = useState(false);
  const [hasMounted, setHasMounted] = useState(false);
  const [adminUser, setAdminUser] = useState(null);

  useEffect(() => {
    setHasMounted(true);
    if (getAdminToken()) {
      setAuthenticated(true);
    }
  }, []);

  const [stats, setStats] = useState(null);
  const [sessions, setSessions] = useState([]);
  const [botRuns, setBotRuns] = useState([]);
  const [dbHealth, setDbHealth] = useState(null);
  const [playwrightAvailable, setPlaywrightAvailable] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  // Filters
  const [labelFilter, setLabelFilter] = useState('');
  const [modalityFilter, setModalityFilter] = useState('');
  const [completedOnlyFilter, setCompletedOnlyFilter] = useState(false);

  // Bot Runner State
  const [selectedBotType, setSelectedBotType] = useState('straight_line');
  const [botCount, setBotCount] = useState(1);
  const [runningBot, setRunningBot] = useState(false);
  const [botNotice, setBotNotice] = useState('');
  const [webBotIframeSrc, setWebBotIframeSrc] = useState('');

  // Export State
  const [exportLabel, setExportLabel] = useState('ALL');
  const [exportCompletedOnly, setExportCompletedOnly] = useState(false);
  const [exportNotice, setExportNotice] = useState('');

  // Detail Modal
  const [selectedSessionDetail, setSelectedSessionDetail] = useState(null);

  const fetchAllDashboardData = useCallback(async () => {
    if (!getAdminToken()) {
      setAuthenticated(false);
      return;
    }
    setLoading(true);
    setError('');
    try {
      const me = await apiRequest('/api/admin/me', { auth: true });
      setAdminUser(me);

      const queryParams = new URLSearchParams();
      if (labelFilter) queryParams.set('label', labelFilter);
      if (modalityFilter) queryParams.set('modality', modalityFilter);
      if (completedOnlyFilter) queryParams.set('completion_status', 'COMPLETED');

      const [healthRes, statsRes, sessionsRes, runsRes] = await Promise.all([
        apiRequest('/api/health').catch(() => null),
        apiRequest('/api/admin/stats', { auth: true }),
        apiRequest(`/api/admin/sessions?${queryParams.toString()}`, { auth: true }),
        apiRequest('/api/admin/bots/runs', { auth: true }),
      ]);

      if (healthRes?.database) setDbHealth(healthRes.database);
      if (typeof healthRes?.playwright_available === 'boolean') {
        setPlaywrightAvailable(healthRes.playwright_available);
      }
      setStats(statsRes);
      setSessions(sessionsRes.sessions || []);
      setBotRuns(runsRes.runs || []);
    } catch (err) {
      if (err.status === 401 || err.status === 403) {
        clearAdminToken();
        setAuthenticated(false);
      } else {
        setError(err.message || 'Failed to load dashboard data.');
      }
    } finally {
      setLoading(false);
    }
  }, [labelFilter, modalityFilter, completedOnlyFilter]);

  useEffect(() => {
    if (authenticated) {
      fetchAllDashboardData();
    }
  }, [authenticated, fetchAllDashboardData]);

  // Poll bot runs while any run is QUEUED or RUNNING
  useEffect(() => {
    const hasActiveRun = botRuns.some((r) => r.status === 'QUEUED' || r.status === 'RUNNING');
    if (!authenticated || !hasActiveRun) return undefined;
    const timer = setInterval(() => {
      fetchAllDashboardData();
    }, 3000);
    return () => clearInterval(timer);
  }, [authenticated, botRuns, fetchAllDashboardData]);

  function runSingleWebBotInIframe(simType, runIndex, totalRuns) {
    return new Promise((resolve, reject) => {
      const nonce = `${Date.now()}-${runIndex}`;
      const url = `/collect?bot_mode=1&sim_type=${encodeURIComponent(simType)}&auto_run=1&embed=1&run=${nonce}`;

      const handleMessage = (event) => {
        if (event.origin !== window.location.origin) return;
        const msg = event.data;
        if (!msg || typeof msg !== 'object') return;
        if (msg.type === 'TRACEGUARD_BOT_PROGRESS') {
          setBotNotice(
            `Web Bot (${runIndex + 1}/${totalRuns} • ${simType}): ${msg.progress?.message || 'Running...'}`
          );
        } else if (msg.type === 'TRACEGUARD_BOT_COMPLETE') {
          window.removeEventListener('message', handleMessage);
          setWebBotIframeSrc('');
          resolve(msg.result);
        } else if (msg.type === 'TRACEGUARD_BOT_ERROR') {
          window.removeEventListener('message', handleMessage);
          setWebBotIframeSrc('');
          reject(new Error(msg.message || 'Web bot execution failed.'));
        }
      };

      window.addEventListener('message', handleMessage);
      setWebBotIframeSrc(url);
    });
  }

  async function handleRunBotSimulation() {
    setRunningBot(true);
    setBotNotice('');
    const countNum = Math.max(1, Math.min(5, Number(botCount) || 1));

    try {
      if (playwrightAvailable) {
        const res = await apiRequest('/api/admin/bots/run', {
          method: 'POST',
          auth: true,
          body: JSON.stringify({
            simulation_type: selectedBotType,
            count: countNum,
            frontend_url: window.location.origin,
          }),
        });
        setBotNotice(
          `Queued ${res.run_ids.length} Playwright simulation(s) for '${res.simulation_type}'. Refreshing status...`
        );
        await fetchAllDashboardData();
        return;
      }

      // Serverless / Web deployment mode: execute automated bot directly in live DOM iframe
      const completedIds = [];
      for (let i = 0; i < countNum; i += 1) {
        setBotNotice(`Initializing Web Bot ${i + 1}/${countNum} (${selectedBotType})...`);
        const result = await runSingleWebBotInIframe(selectedBotType, i, countNum);
        const sid = result?.session?.session_id;
        if (sid) completedIds.push(sid);
        await fetchAllDashboardData();
      }
      setBotNotice(
        `Completed ${completedIds.length} automated '${selectedBotType}' bot session(s): ${completedIds.join(', ')}`
      );
    } catch (err) {
      if (err.status === 501) {
        // Fallback to in-browser runner if server reports Playwright unavailable
        try {
          const completedIds = [];
          for (let i = 0; i < countNum; i += 1) {
            setBotNotice(`Initializing Web Bot ${i + 1}/${countNum} (${selectedBotType})...`);
            const result = await runSingleWebBotInIframe(selectedBotType, i, countNum);
            const sid = result?.session?.session_id;
            if (sid) completedIds.push(sid);
            await fetchAllDashboardData();
          }
          setBotNotice(
            `Completed ${completedIds.length} automated '${selectedBotType}' bot session(s): ${completedIds.join(', ')}`
          );
          return;
        } catch (webErr) {
          setBotNotice(`Bot simulation failed: ${webErr.message}`);
          return;
        }
      }
      setBotNotice(`Failed to trigger bot simulation: ${err.message}`);
    } finally {
      setWebBotIframeSrc('');
      setRunningBot(false);
    }
  }

  async function handleInspectSession(sessionId) {
    try {
      const detail = await apiRequest(`/api/admin/sessions/${sessionId}`, { auth: true });
      setSelectedSessionDetail(detail);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDeleteSession(sessionId) {
    if (!window.confirm(`Permanently delete session ${sessionId} and all raw telemetry?`)) {
      return;
    }
    try {
      await apiRequest(`/api/admin/sessions/${sessionId}`, {
        method: 'DELETE',
        auth: true,
      });
      await fetchAllDashboardData();
      if (selectedSessionDetail?.session?.session_id === sessionId) {
        setSelectedSessionDetail(null);
      }
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleExport(kind) {
    setExportNotice('');
    try {
      const info = await downloadProtectedExport(kind, exportLabel, exportCompletedOnly);
      setExportNotice(
        `Downloaded ${info.filename} (${info.bytes.toLocaleString()} bytes) successfully.`
      );
    } catch (err) {
      setExportNotice(`Export failed: ${err.message}`);
    }
  }

  async function handleSyncDisk() {
    setExportNotice('');
    try {
      const res = await apiRequest('/api/admin/export/sync-disk', {
        method: 'POST',
        auth: true,
      });
      setExportNotice(
        `Synced ${res.files_written} CSV/JSON dataset files to TraceGuard/dataset/{raw,processed,human,bot}.`
      );
    } catch (err) {
      setExportNotice(`Disk sync failed: ${err.message}`);
    }
  }

  if (!authenticated) {
    return (
      <AdminLogin
        onLoginSuccess={() => {
          setAuthenticated(true);
        }}
      />
    );
  }

  const totals = stats?.totals || {};
  const charts = stats?.charts || {};

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <span className="text-xs font-mono uppercase tracking-widest text-cyan-400">
            TraceGuard Command Center
          </span>
          <h1 className="text-3xl font-bold text-white mt-1">Administrator Dashboard</h1>
          <p className="text-xs text-slate-400 mt-1 flex flex-wrap items-center gap-2">
            <span>
              Live Supabase PostgreSQL telemetry • Signed in as{' '}
              <span className="text-cyan-300 font-mono">{adminUser?.username || 'admin'}</span>
            </span>
            {dbHealth && (
              <span
                className={`px-2 py-0.5 rounded-full font-mono text-[11px] border ${
                  dbHealth.connected
                    ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/30'
                    : 'bg-rose-500/10 text-rose-300 border-rose-500/30'
                }`}
              >
                {dbHealth.connected ? 'Supabase Connected' : `Supabase Disconnected: ${dbHealth.error || 'Error'}`}
              </span>
            )}
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={fetchAllDashboardData}
            disabled={loading}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-slate-900 border border-slate-700 text-xs font-medium text-slate-200 hover:border-cyan-500/40 transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
          <button
            type="button"
            onClick={() => {
              clearAdminToken();
              setAuthenticated(false);
            }}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-rose-500/10 border border-rose-500/30 text-xs font-medium text-rose-300 hover:bg-rose-500/20 transition-colors"
          >
            <LogOut className="w-3.5 h-3.5" />
            Logout
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm">
          {error}
        </div>
      )}

      {/* 7 Real-Time Statistic Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
        {[
          { label: 'Total Sessions', val: totals.total_sessions ?? 0, icon: Database, color: 'text-white' },
          { label: 'Human Sessions', val: totals.human_sessions ?? 0, icon: Users, color: 'text-emerald-400' },
          { label: 'Bot Sessions', val: totals.bot_sessions ?? 0, icon: Bot, color: 'text-amber-400' },
          { label: 'Incomplete', val: totals.incomplete_sessions ?? 0, icon: AlertTriangle, color: 'text-rose-400' },
          { label: 'Mouse Events', val: totals.total_mouse_events ?? 0, icon: MousePointer2, color: 'text-cyan-400' },
          { label: 'Keyboard Events', val: totals.total_keyboard_events ?? 0, icon: Keyboard, color: 'text-blue-400' },
          { label: 'Browser Events', val: totals.total_browser_events ?? 0, icon: Globe, color: 'text-indigo-400' },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <div key={item.label} className="tg-card p-4">
              <div className="flex items-center justify-between">
                <span className="text-[11px] text-slate-400">{item.label}</span>
                <Icon className={`w-4 h-4 ${item.color}`} />
              </div>
              <div className={`text-2xl font-bold font-mono mt-2 ${item.color}`}>
                {Number(item.val).toLocaleString()}
              </div>
            </div>
          );
        })}
      </div>

      {/* 6 Interactive Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Chart 1: Human vs Bot Distribution */}
        <div className="tg-card p-5">
          <h2 className="text-sm font-semibold text-white mb-4">1. Human vs Bot Distribution</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.human_vs_bot || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="name" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} allowDecimals={false} />
                <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                <Bar dataKey="count" name="Sessions" radius={[6, 6, 0, 0]}>
                  {(charts.human_vs_bot || []).map((entry, idx) => (
                    <Cell key={idx} fill={entry.name === 'HUMAN' ? '#10b981' : '#f59e0b'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart 2: Mouse Movement Speed Distribution */}
        <div className="tg-card p-5">
          <h2 className="text-sm font-semibold text-white mb-4">
            2. Mouse Movement Speed Distribution (px/s)
          </h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.mouse_speed_distribution || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="label" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} />
                <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                <Legend />
                <Bar dataKey="average_speed" name="Avg Speed (px/s)" fill="#06b6d4" radius={[4, 4, 0, 0]} />
                <Bar dataKey="maximum_speed" name="Peak Speed (px/s)" fill="#3b82f6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart 3: Acceleration Distribution */}
        <div className="tg-card p-5">
          <h2 className="text-sm font-semibold text-white mb-4">
            3. Mean Pointer Acceleration Distribution (px/s²)
          </h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.acceleration_distribution || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="label" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} />
                <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                <Bar
                  dataKey="average_acceleration"
                  name="Mean |Acceleration| (px/s²)"
                  fill="#38bdf8"
                  radius={[6, 6, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart 4: Keyboard Timing Distribution */}
        <div className="tg-card p-5">
          <h2 className="text-sm font-semibold text-white mb-4">
            4. Keyboard Timing Distribution (ms)
          </h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.keyboard_timing_distribution || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="label" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} />
                <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                <Legend />
                <Bar dataKey="key_hold_ms" name="Avg Key Hold (ms)" fill="#22d3ee" radius={[4, 4, 0, 0]} />
                <Bar dataKey="typing_interval_ms" name="Avg Key Interval (ms)" fill="#6366f1" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart 5: Session Duration Comparison */}
        <div className="tg-card p-5">
          <h2 className="text-sm font-semibold text-white mb-4">
            5. Session Duration Comparison (seconds)
          </h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.session_duration_comparison || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="label" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} />
                <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                <Bar dataKey="average_duration_s" name="Avg Duration (s)" fill="#0ea5e9" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart 6: Bot Simulation Category Distribution */}
        <div className="tg-card p-5">
          <h2 className="text-sm font-semibold text-white mb-4">
            6. Bot Simulation Category Distribution
          </h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.bot_simulation_distribution || []} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis type="number" stroke="#94a3b8" fontSize={12} allowDecimals={false} />
                <YAxis
                  type="category"
                  dataKey="simulation_type"
                  stroke="#94a3b8"
                  fontSize={11}
                  width={135}
                />
                <Tooltip contentStyle={CHART_TOOLTIP_STYLE} />
                <Bar dataKey="count" name="Bot Sessions" fill="#f59e0b" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Controlled Automated Bot Simulation Runner */}
      <div className="tg-card p-6 border-amber-500/25">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-4">
          <div>
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <Bot className="w-5 h-5 text-amber-400" />
              Controlled Automated Bot Simulation Runner (
              {playwrightAvailable ? 'Playwright' : 'Live Web Browser Bot'})
            </h2>
            <p className="text-xs text-slate-400 mt-1">
              {playwrightAvailable
                ? 'Executes headless Chromium across the live collection tasks.'
                : 'Executes real automated DOM interactions across all 7 tasks directly in-browser.'}{' '}
              Sessions are tagged <code className="text-amber-300">BOT</code> /{' '}
              <code className="text-amber-300">SCRIPTED_BOT</code>.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <select
              data-testid="bot-type-select"
              value={selectedBotType}
              onChange={(e) => setSelectedBotType(e.target.value)}
              className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-xs text-white"
            >
              {BOT_TYPES.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>

            <input
              type="number"
              min={1}
              max={5}
              value={botCount}
              onChange={(e) => setBotCount(e.target.value)}
              className="w-16 px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-xs text-white text-center"
            />

            <button
              type="button"
              data-testid="run-bot-btn"
              onClick={handleRunBotSimulation}
              disabled={runningBot}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-xs disabled:opacity-50 transition-colors"
            >
              <Play className="w-3.5 h-3.5" />
              {runningBot ? 'Running Bot...' : 'Run Bot Simulation'}
            </button>
          </div>
        </div>

        {botNotice && (
          <div
            data-testid="bot-runner-notice"
            className="p-3 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-200 text-xs mb-4"
          >
            {botNotice}
          </div>
        )}

        {webBotIframeSrc && (
          <iframe
            title="TraceGuard Web Bot Runner"
            src={webBotIframeSrc}
            width={1280}
            height={800}
            className="fixed -left-[9999px] top-0 w-[1280px] h-[800px] opacity-0 pointer-events-none"
          />
        )}

        {botRuns.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2 pr-4">Run ID</th>
                  <th className="py-2 pr-4">Simulation Type</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 pr-4">Session ID</th>
                  <th className="py-2">Started</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {botRuns.slice(0, 8).map((r) => (
                  <tr key={r.run_id} className="text-slate-300">
                    <td className="py-2 pr-4 font-mono">{r.run_id}</td>
                    <td className="py-2 pr-4 font-mono text-amber-300">{r.simulation_type}</td>
                    <td className="py-2 pr-4">
                      <span
                        className={`px-2 py-0.5 rounded text-[11px] font-mono ${
                          r.status === 'COMPLETED'
                            ? 'bg-emerald-500/15 text-emerald-300'
                            : r.status === 'FAILED'
                            ? 'bg-rose-500/15 text-rose-300'
                            : 'bg-blue-500/15 text-blue-300'
                        }`}
                      >
                        {r.status}
                      </span>
                    </td>
                    <td className="py-2 pr-4 font-mono text-cyan-300">{r.session_id || '—'}</td>
                    <td className="py-2 text-slate-400">
                      {r.started_at ? new Date(r.started_at).toLocaleString() : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ML Dataset Export Center */}
      <div className="tg-card p-6 border-cyan-500/25">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-5">
          <div>
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <Download className="w-5 h-5 text-cyan-400" />
              ML Dataset Export Center (CSV, JSON & Metadata)
            </h2>
            <p className="text-xs text-slate-400 mt-1">
              Preserves session IDs and physical units (unnormalized) for leak-free BiLSTM & Random Forest splits.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <select
              data-testid="export-label-select"
              value={exportLabel}
              onChange={(e) => setExportLabel(e.target.value)}
              className="px-3 py-2 rounded-lg bg-slate-950 border border-slate-700 text-xs text-white"
            >
              <option value="ALL">All Labels (HUMAN + BOT)</option>
              <option value="HUMAN">HUMAN Only</option>
              <option value="BOT">BOT Only</option>
            </select>

            <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={exportCompletedOnly}
                onChange={(e) => setExportCompletedOnly(e.target.checked)}
                className="rounded border-slate-600 bg-slate-900 text-cyan-500"
              />
              Completed Only
            </label>

            <button
              type="button"
              onClick={handleSyncDisk}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-600 text-xs text-white"
            >
              <FolderSync className="w-3.5 h-3.5 text-cyan-400" />
              Sync to dataset/ Folder
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {[
            { kind: 'all_raw', label: 'All Raw Data (CSV)' },
            { kind: 'mouse_events', label: 'Mouse Events (CSV)' },
            { kind: 'keyboard_events', label: 'Keyboard Events (CSV)' },
            { kind: 'browser_events', label: 'Browser Events (CSV)' },
            { kind: 'sessions', label: 'Sessions Table (CSV)' },
            { kind: 'extracted_features', label: 'Processed Features (CSV)' },
            { kind: 'complete_json', label: 'Complete Dataset (JSON)' },
            { kind: 'metadata', label: 'Feature Metadata (JSON)' },
          ].map((btn) => (
            <button
              key={btn.kind}
              type="button"
              data-testid={`export-btn-${btn.kind}`}
              onClick={() => handleExport(btn.kind)}
              className="flex items-center justify-center gap-2 px-3 py-2.5 rounded-xl bg-slate-950 hover:bg-slate-900 border border-slate-700 hover:border-cyan-500/40 text-xs font-medium text-slate-200 transition-colors"
            >
              <Download className="w-3.5 h-3.5 text-cyan-400" />
              {btn.label}
            </button>
          ))}
        </div>

        {exportNotice && (
          <div className="mt-4 p-3 rounded-lg bg-cyan-500/10 border border-cyan-500/30 text-cyan-200 text-xs flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            {exportNotice}
          </div>
        )}
      </div>

      {/* Recent Sessions Table with Filters */}
      <div className="tg-card p-6">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 mb-5">
          <h2 className="text-lg font-bold text-white flex items-center gap-2">
            <Activity className="w-5 h-5 text-blue-400" />
            Collected Sessions ({sessions.length})
          </h2>

          <div className="flex flex-wrap items-center gap-2">
            {[
              { label: 'All', val: '' },
              { label: 'Human Sessions', val: 'HUMAN' },
              { label: 'Bot Sessions', val: 'BOT' },
            ].map((f) => (
              <button
                key={f.label}
                type="button"
                onClick={() => setLabelFilter(f.val)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${
                  labelFilter === f.val
                    ? 'bg-cyan-500/20 border-cyan-400 text-cyan-200'
                    : 'bg-slate-950 border-slate-800 text-slate-400 hover:text-white'
                }`}
              >
                {f.label}
              </button>
            ))}

            <select
              value={modalityFilter}
              onChange={(e) => setModalityFilter(e.target.value)}
              className="px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-800 text-xs text-slate-300"
            >
              <option value="">All Modalities</option>
              <option value="mouse">Has Mouse Data</option>
              <option value="keyboard">Has Keyboard Data</option>
              <option value="browser">Has Browser Data</option>
            </select>

            <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-950 border border-slate-800 text-xs text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={completedOnlyFilter}
                onChange={(e) => setCompletedOnlyFilter(e.target.checked)}
                className="rounded border-slate-600 bg-slate-900 text-cyan-500"
              />
              Completed Sessions
            </label>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-slate-400 border-b border-slate-800">
              <tr>
                <th className="py-3 pr-4">Session ID</th>
                <th className="py-3 pr-4">Session Type</th>
                <th className="py-3 pr-4">Label</th>
                <th className="py-3 pr-4">Simulation Type</th>
                <th className="py-3 pr-4">Duration</th>
                <th className="py-3 pr-4">Collection Date</th>
                <th className="py-3 pr-4">Status / Quality</th>
                <th className="py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {sessions.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-8 text-center text-slate-500">
                    No matching sessions found in Supabase yet.
                  </td>
                </tr>
              ) : (
                sessions.map((s) => (
                  <tr key={s.session_id} className="hover:bg-slate-900/40">
                    <td className="py-3 pr-4 font-mono text-cyan-300">{s.session_id}</td>
                    <td className="py-3 pr-4 text-slate-300">{s.session_type}</td>
                    <td className="py-3 pr-4">
                      <span
                        className={`px-2 py-0.5 rounded-full font-mono text-[11px] font-semibold ${
                          s.session_label === 'HUMAN'
                            ? 'bg-emerald-500/15 text-emerald-300'
                            : 'bg-amber-500/15 text-amber-300'
                        }`}
                      >
                        {s.session_label}
                      </span>
                    </td>
                    <td className="py-3 pr-4 font-mono text-slate-400">
                      {s.simulation_type || '—'}
                    </td>
                    <td className="py-3 pr-4 font-mono text-slate-200">
                      {Number(s.duration || 0).toFixed(2)}s
                    </td>
                    <td className="py-3 pr-4 text-slate-400">
                      {s.created_at ? new Date(s.created_at).toLocaleString() : '—'}
                    </td>
                    <td className="py-3 pr-4">
                      <div className="flex items-center gap-1.5">
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-mono ${
                            s.completion_status === 'COMPLETED'
                              ? 'bg-blue-500/15 text-blue-300'
                              : 'bg-rose-500/15 text-rose-300'
                          }`}
                        >
                          {s.completion_status}
                        </span>
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-mono ${
                            s.quality_status === 'VALID'
                              ? 'bg-emerald-500/15 text-emerald-300'
                              : 'bg-amber-500/15 text-amber-300'
                          }`}
                        >
                          {s.quality_status}
                        </span>
                      </div>
                    </td>
                    <td className="py-3 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => handleInspectSession(s.session_id)}
                          className="p-1.5 rounded bg-slate-900 border border-slate-700 text-cyan-300 hover:border-cyan-400"
                          title="Inspect Session Features & Quality"
                        >
                          <Eye className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteSession(s.session_id)}
                          className="p-1.5 rounded bg-slate-900 border border-slate-700 text-rose-400 hover:border-rose-400"
                          title="Delete Session"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Session Inspector Modal */}
      {selectedSessionDetail && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="tg-card max-w-3xl w-full max-h-[85vh] overflow-y-auto p-6 border-cyan-500/40">
            <div className="flex items-center justify-between mb-4">
              <div>
                <span className="text-xs font-mono text-cyan-400">SESSION INSPECTOR</span>
                <h3 className="text-xl font-bold text-white font-mono">
                  {selectedSessionDetail.session.session_id}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setSelectedSessionDetail(null)}
                className="p-2 rounded-lg bg-slate-900 text-slate-400 hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {selectedSessionDetail.session.quality_warnings?.length > 0 && (
              <div className="mb-4 p-4 rounded-xl bg-amber-500/10 border border-amber-500/30">
                <div className="text-xs font-semibold text-amber-300 mb-1">
                  Data Validation Warnings
                </div>
                <ul className="text-xs text-amber-200/80 space-y-1">
                  {selectedSessionDetail.session.quality_warnings.map((w, i) => (
                    <li key={i}>• [{w.code}] {w.message}</li>
                  ))}
                </ul>
              </div>
            )}

            <div className="mb-4">
              <div className="text-xs font-semibold text-slate-300 mb-2">
                Extracted ML Feature Vector
              </div>
              <pre className="p-4 rounded-xl bg-slate-950 border border-slate-800 text-[11px] font-mono text-cyan-200 overflow-x-auto">
                {JSON.stringify(selectedSessionDetail.extracted_features, null, 2)}
              </pre>
            </div>

            <div>
              <div className="text-xs font-semibold text-slate-300 mb-2">
                Raw Event Sample Counts
              </div>
              <div className="grid grid-cols-3 gap-3 text-xs font-mono">
                <div className="p-3 rounded-lg bg-slate-950 border border-slate-800">
                  Mouse sample rows: {selectedSessionDetail.samples?.mouse_events?.length || 0}
                </div>
                <div className="p-3 rounded-lg bg-slate-950 border border-slate-800">
                  Keyboard sample rows: {selectedSessionDetail.samples?.keyboard_events?.length || 0}
                </div>
                <div className="p-3 rounded-lg bg-slate-950 border border-slate-800">
                  Browser sample rows: {selectedSessionDetail.samples?.browser_events?.length || 0}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
