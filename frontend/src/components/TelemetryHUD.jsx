import React from 'react';
import { Clock, MousePointer2, Keyboard, Globe, Trash2, Wifi } from 'lucide-react';

export default function TelemetryHUD({
  session,
  stats,
  wsStatus,
  onWithdraw,
  withdrawing,
}) {
  const isBot = session?.session_label === 'BOT';

  return (
    <div className="tg-card p-4 border-cyan-500/25 mb-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <div className="px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-700 font-mono text-xs">
            <span className="text-slate-400 mr-1.5">SESSION:</span>
            <span data-testid="active-session-id" className="text-cyan-300 font-semibold">
              {session?.session_id}
            </span>
          </div>

          <span
            className={`px-2.5 py-1 rounded-full text-xs font-mono font-semibold border ${
              isBot
                ? 'bg-amber-500/10 text-amber-300 border-amber-500/30'
                : 'bg-emerald-500/10 text-emerald-300 border-emerald-500/30'
            }`}
          >
            LABEL: {session?.session_label}
            {session?.simulation_type ? ` (${session.simulation_type})` : ''}
          </span>

          <span className="inline-flex items-center gap-1.5 text-xs font-mono text-slate-400">
            <Wifi className={`w-3.5 h-3.5 ${wsStatus === 'connected' ? 'text-cyan-400' : 'text-blue-400'}`} />
            {wsStatus === 'connected' ? 'WS Live Stream' : 'REST Batch Sync'}
          </span>
        </div>

        <button
          type="button"
          onClick={onWithdraw}
          disabled={withdrawing}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-rose-500/10 text-rose-300 border border-rose-500/30 hover:bg-rose-500/20 transition-colors disabled:opacity-50"
        >
          <Trash2 className="w-3.5 h-3.5" />
          {withdrawing ? 'Deleting...' : 'Withdraw & Delete Data'}
        </button>
      </div>

      {/* Module D Live Session Behaviour Counters */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 mt-4">
        <div className="bg-slate-950/70 border border-slate-800 rounded-lg px-3 py-2">
          <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
            <Clock className="w-3.5 h-3.5 text-cyan-400" />
            Duration
          </div>
          <div className="font-mono text-sm font-semibold text-white mt-0.5">
            {stats.elapsedSeconds}s
          </div>
        </div>
        <div className="bg-slate-950/70 border border-slate-800 rounded-lg px-3 py-2">
          <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
            <MousePointer2 className="w-3.5 h-3.5 text-blue-400" />
            Mouse Events
          </div>
          <div className="font-mono text-sm font-semibold text-white mt-0.5">
            {stats.mouseEvents}
          </div>
        </div>
        <div className="bg-slate-950/70 border border-slate-800 rounded-lg px-3 py-2">
          <div className="text-[11px] text-slate-400">Clicks</div>
          <div className="font-mono text-sm font-semibold text-white mt-0.5">{stats.clicks}</div>
        </div>
        <div className="bg-slate-950/70 border border-slate-800 rounded-lg px-3 py-2">
          <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
            <Keyboard className="w-3.5 h-3.5 text-cyan-400" />
            Keyboard Timing
          </div>
          <div className="font-mono text-sm font-semibold text-white mt-0.5">
            {stats.keyboardEvents}
          </div>
        </div>
        <div className="bg-slate-950/70 border border-slate-800 rounded-lg px-3 py-2">
          <div className="flex items-center gap-1.5 text-[11px] text-slate-400">
            <Globe className="w-3.5 h-3.5 text-blue-400" />
            Browser Events
          </div>
          <div className="font-mono text-sm font-semibold text-white mt-0.5">
            {stats.browserEvents}
          </div>
        </div>
        <div className="bg-slate-950/70 border border-slate-800 rounded-lg px-3 py-2">
          <div className="text-[11px] text-slate-400">Total Interactions</div>
          <div className="font-mono text-sm font-semibold text-cyan-300 mt-0.5">
            {stats.totalInteractions}
          </div>
        </div>
      </div>
    </div>
  );
}
