import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ShieldAlert,
  CheckCircle2,
  UserCheck,
  Trash2,
  ArrowRight,
  EyeOff,
  FileText,
} from 'lucide-react';
import { apiRequest } from '../api';

function generateParticipantId() {
  const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  let out = 'P-';
  for (let i = 0; i < 8; i += 1) {
    out += chars[Math.floor(Math.random() * chars.length)];
  }
  return out;
}

export default function ConsentPage() {
  const navigate = useNavigate();
  const [participantId, setParticipantId] = useState('P-PENDING');

  useEffect(() => {
    setParticipantId(generateParticipantId());
  }, []);
  const [ageConfirmed, setAgeConfirmed] = useState(false);
  const [consentGiven, setConsentGiven] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  // Withdrawal / data deletion state
  const [withdrawId, setWithdrawId] = useState('');
  const [withdrawMsg, setWithdrawMsg] = useState('');
  const [withdrawErr, setWithdrawErr] = useState('');
  const [withdrawing, setWithdrawing] = useState(false);

  const canStart = ageConfirmed && consentGiven && !loading;

  async function handleStartCollection(e) {
    e.preventDefault();
    if (!canStart) return;
    setLoading(true);
    setError('');
    try {
      const data = await apiRequest('/api/sessions', {
        method: 'POST',
        body: JSON.stringify({
          participant_id: participantId,
          session_type: 'HUMAN_COLLECTION',
          consent_given: true,
          age_confirmed: true,
          metadata: {
            user_agent_category: 'browser',
            screen_width: window.screen?.width || null,
            screen_height: window.screen?.height || null,
          },
        }),
      });
      sessionStorage.setItem('traceguard_active_session', JSON.stringify(data.session));
      navigate('/collect', { state: { session: data.session } });
    } catch (err) {
      setError(err.message || 'Unable to initialize consented session.');
    } finally {
      setLoading(false);
    }
  }

  async function handleWithdrawDelete(e) {
    e.preventDefault();
    const target = withdrawId.trim();
    if (!target) return;
    setWithdrawing(true);
    setWithdrawMsg('');
    setWithdrawErr('');
    try {
      if (target.toUpperCase().startsWith('P-')) {
        const res = await apiRequest(`/api/participants/${encodeURIComponent(target)}/sessions`, {
          method: 'DELETE',
        });
        setWithdrawMsg(
          `Permanently deleted ${res.deleted_count} session(s) for Participant ID ${target}.`
        );
      } else {
        await apiRequest(`/api/sessions/${encodeURIComponent(target)}`, {
          method: 'DELETE',
        });
        setWithdrawMsg(`Session ${target} and all associated telemetry events were permanently deleted.`);
      }
      setWithdrawId('');
    } catch (err) {
      setWithdrawErr(err.message || 'Could not locate or delete that ID.');
    } finally {
      setWithdrawing(false);
    }
  }

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-12">
      <div className="mb-8">
        <span className="text-xs font-mono uppercase tracking-widest text-cyan-400">
          Page 2 • Research Ethics & Consent
        </span>
        <h1 className="text-3xl font-bold text-white mt-1">
          Participant Information & Informed Consent
        </h1>
        <p className="text-slate-400 mt-2 text-sm">
          Please review how TraceGuard collects and protects behavioural research data. No mouse,
          keyboard, or browser tracking begins until you confirm your age and provide consent below.
        </p>
      </div>

      {/* Research Explanation */}
      <div className="tg-card p-6 sm:p-8 space-y-6 mb-8">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div className="bg-slate-950/60 border border-slate-800 rounded-xl p-5">
            <div className="flex items-center gap-2 text-cyan-300 font-semibold text-sm mb-2">
              <FileText className="w-4 h-4" />
              What Data Is Collected & Why
            </div>
            <ul className="text-xs text-slate-300 space-y-2 leading-relaxed">
              <li>• <strong>Mouse Dynamics:</strong> Pointer coordinates, speed, acceleration, jerk, curvature, clicks, and scrolling during tasks.</li>
              <li>• <strong>Keyboard Timing:</strong> Key press/release timestamps, hold durations, and inter-keystroke intervals only.</li>
              <li>• <strong>Browser Interactions:</strong> In-app button clicks, scroll speed, tab switches, and task durations.</li>
              <li>• <strong>Purpose:</strong> Training academic machine learning models (BiLSTM & Random Forest) to distinguish human interaction from automated bots.</li>
            </ul>
          </div>

          <div className="bg-slate-950/60 border border-slate-800 rounded-xl p-5">
            <div className="flex items-center gap-2 text-emerald-300 font-semibold text-sm mb-2">
              <EyeOff className="w-4 h-4" />
              Strict Privacy Guarantees
            </div>
            <ul className="text-xs text-slate-300 space-y-2 leading-relaxed">
              <li>• <strong>Zero Personal Info:</strong> We never ask for or store your name, email address, passwords, or IP identity.</li>
              <li>• <strong>Zero Typed Text Recorded:</strong> Practice typing tasks discard actual characters/key codes in browser memory—only timing intervals are transmitted.</li>
              <li>• <strong>No External History:</strong> We never inspect browser history or tabs outside this research app.</li>
              <li>• <strong>Right to Withdraw:</strong> You may cancel and permanently delete your session data at any moment.</li>
            </ul>
          </div>
        </div>

        {/* Consent Form */}
        <form onSubmit={handleStartCollection} className="space-y-5 pt-4 border-t border-slate-800">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-slate-900/80 border border-slate-700/80 rounded-xl px-4 py-3">
            <div>
              <span className="text-xs text-slate-400 block">
                Auto-Generated Anonymous Participant ID
              </span>
              <span className="font-mono text-base font-bold text-cyan-300" data-testid="participant-id">
                {participantId}
              </span>
            </div>
            <span className="text-[11px] font-mono text-slate-400 bg-slate-950 px-2.5 py-1 rounded border border-slate-800">
              Tracking Status: IDLE (Awaiting Consent)
            </span>
          </div>

          <label className="flex items-start gap-3 p-4 rounded-xl bg-slate-950/50 border border-slate-800 cursor-pointer hover:border-cyan-500/40 transition-colors">
            <input
              type="checkbox"
              data-testid="age-checkbox"
              checked={ageConfirmed}
              onChange={(e) => setAgeConfirmed(e.target.checked)}
              className="mt-1 h-4 w-4 rounded border-slate-600 bg-slate-900 text-cyan-500 focus:ring-cyan-500"
            />
            <span className="text-sm text-slate-200">
              <strong className="text-white">Age Confirmation:</strong> I confirm that I am{' '}
              <strong>18 years of age or older</strong>.
            </span>
          </label>

          <label className="flex items-start gap-3 p-4 rounded-xl bg-slate-950/50 border border-slate-800 cursor-pointer hover:border-cyan-500/40 transition-colors">
            <input
              type="checkbox"
              data-testid="consent-checkbox"
              checked={consentGiven}
              onChange={(e) => setConsentGiven(e.target.checked)}
              className="mt-1 h-4 w-4 rounded border-slate-600 bg-slate-900 text-cyan-500 focus:ring-cyan-500"
            />
            <span className="text-sm text-slate-200">
              <strong className="text-white">Informed Consent:</strong> I have read the research
              overview above and voluntarily consent to anonymous behavioural interaction tracking
              for the TraceGuard academic cybersecurity study.
            </span>
          </label>

          {error && (
            <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 shrink-0" />
              {error}
            </div>
          )}

          <div className="flex items-center justify-between pt-2">
            <div className="flex items-center gap-2 text-xs text-slate-400">
              <UserCheck className="w-4 h-4 text-cyan-400" />
              Estimated time: 2–3 minutes across 7 interactive tasks
            </div>

            <button
              type="submit"
              data-testid="start-collection-btn"
              disabled={!canStart}
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl font-semibold text-sm bg-gradient-to-r from-cyan-500 to-blue-600 text-white shadow-lg shadow-cyan-500/20 hover:from-cyan-400 hover:to-blue-500 disabled:opacity-40 disabled:cursor-not-allowed transition-all"
            >
              {loading ? 'Initializing Session...' : 'Start Data Collection'}
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </form>
      </div>

      {/* Withdraw & Delete Panel */}
      <div className="tg-card p-6 border-rose-500/20">
        <div className="flex items-center gap-2 text-rose-300 font-semibold text-sm mb-2">
          <Trash2 className="w-4 h-4" />
          Withdraw Consent & Delete Session Data
        </div>
        <p className="text-xs text-slate-400 mb-4">
          Already participated? Enter your Session ID (e.g. <code className="text-slate-300">TG-...</code>) or
          Participant ID (e.g. <code className="text-slate-300">P-...</code>) to permanently delete all stored telemetry from Supabase.
        </p>

        <form onSubmit={handleWithdrawDelete} className="flex flex-col sm:flex-row gap-3">
          <input
            type="text"
            value={withdrawId}
            onChange={(e) => setWithdrawId(e.target.value)}
            placeholder="Enter Session ID (TG-...) or Participant ID (P-...)"
            className="flex-1 px-4 py-2.5 rounded-lg bg-slate-950 border border-slate-700 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-rose-400 font-mono"
          />
          <button
            type="submit"
            disabled={withdrawing || !withdrawId.trim()}
            className="px-5 py-2.5 rounded-lg bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/35 text-rose-200 text-sm font-medium disabled:opacity-40 transition-colors"
          >
            {withdrawing ? 'Deleting...' : 'Delete My Data'}
          </button>
        </form>

        {withdrawMsg && (
          <div className="mt-3 p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            {withdrawMsg}
          </div>
        )}
        {withdrawErr && (
          <div className="mt-3 p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs">
            {withdrawErr}
          </div>
        )}
      </div>
    </div>
  );
}
