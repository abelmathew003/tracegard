import React from 'react';
import { Link } from 'react-router-dom';
import {
  MousePointer2,
  Keyboard,
  Globe,
  Activity,
  ShieldCheck,
  ArrowRight,
  Lock,
  Cpu,
  Database,
} from 'lucide-react';

const FEATURE_CARDS = [
  {
    title: 'Mouse Dynamics',
    icon: MousePointer2,
    accent: 'from-cyan-500 to-blue-600',
    description:
      'Captures high-resolution pointer coordinates, velocity, acceleration, jerk, trajectory curvature, click intervals, and scroll behaviour across structured spatial tasks.',
    metrics: ['Velocity & Acceleration', 'Jerk & Curvature', 'Click Cadence'],
  },
  {
    title: 'Keystroke Dynamics',
    icon: Keyboard,
    accent: 'from-blue-500 to-indigo-600',
    description:
      'Measures anonymous key hold durations, inter-keystroke intervals, cognitive pauses, and typing rhythm without ever recording typed characters or key codes.',
    metrics: ['Key Hold Duration', 'Inter-Key Latency', 'Zero-Text Privacy'],
  },
  {
    title: 'Browser Behaviour',
    icon: Globe,
    accent: 'from-teal-500 to-cyan-600',
    description:
      'Analyses in-app navigation transitions, scroll velocity, button click intervals, form interaction timing, and task completion sequences.',
    metrics: ['Scroll Kinematics', 'UI Navigation Flow', 'Form Timing'],
  },
  {
    title: 'Session Analysis',
    icon: Activity,
    accent: 'from-sky-500 to-blue-700',
    description:
      'Aggregates session-level interaction density, completion integrity, quality diagnostics, and provenance labels for leak-free BiLSTM and Random Forest training.',
    metrics: ['Provenance Labels', 'Quality Validation', 'ML-Ready Export'],
  },
];

export default function HomePage() {
  return (
    <div className="cyber-grid">
      {/* Hero Section */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-16 pb-14">
        <div className="max-w-4xl mx-auto text-center">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-cyan-500/10 border border-cyan-500/30 text-cyan-300 text-xs font-mono mb-6">
            <ShieldCheck className="w-4 h-4" />
            ACADEMIC CYBERSECURITY RESEARCH PLATFORM
          </div>

          <h1 className="text-5xl sm:text-6xl font-extrabold tracking-tight text-white">
            TRACE<span className="text-transparent bg-clip-text bg-gradient-to-r from-cyan-400 to-blue-500">GUARD</span>
          </h1>

          <p className="mt-4 text-xl sm:text-2xl font-semibold text-cyan-200">
            Multimodal Behavioural Intelligence for Bot Detection.
          </p>

          <p className="mt-5 text-base sm:text-lg text-slate-300 leading-relaxed max-w-3xl mx-auto">
            TraceGuard is an AI-powered behavioural analysis platform that studies mouse movements,
            keyboard timing, browser interactions and session patterns to distinguish human users
            from automated bots.
          </p>

          <div className="mt-9 flex flex-col sm:flex-row items-center justify-center gap-4">
            <Link
              to="/consent"
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2.5 px-7 py-3.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-white font-semibold shadow-lg shadow-cyan-500/25 transition-all"
            >
              Participate in Data Collection
              <ArrowRight className="w-4 h-4" />
            </Link>

            <Link
              to="/admin"
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2.5 px-7 py-3.5 rounded-xl bg-[#0a1530] hover:bg-[#102046] border border-blue-500/40 text-slate-100 font-semibold transition-all"
            >
              <Lock className="w-4 h-4 text-cyan-400" />
              Administrator Dashboard
            </Link>
          </div>
        </div>
      </section>

      {/* Four Feature Cards */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pb-14">
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          {FEATURE_CARDS.map((card) => {
            const Icon = card.icon;
            return (
              <div key={card.title} className="tg-card-hover p-6 flex flex-col justify-between">
                <div>
                  <div
                    className={`w-11 h-11 rounded-xl bg-gradient-to-br ${card.accent} flex items-center justify-center shadow-md mb-4`}
                  >
                    <Icon className="w-5 h-5 text-white" />
                  </div>
                  <h2 className="text-lg font-bold text-white">{card.title}</h2>
                  <p className="mt-2.5 text-sm text-slate-400 leading-relaxed">
                    {card.description}
                  </p>
                </div>
                <div className="mt-5 pt-4 border-t border-slate-800/80 flex flex-wrap gap-1.5">
                  {card.metrics.map((m) => (
                    <span
                      key={m}
                      className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-900 border border-slate-700/80 text-cyan-300"
                    >
                      {m}
                    </span>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Research Pipeline Highlights */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pb-12">
        <div className="tg-card p-6 sm:p-8 grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="flex items-start gap-4">
            <div className="p-2.5 rounded-lg bg-blue-500/10 border border-blue-500/20 text-blue-400">
              <Database className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-sm font-semibold text-white">PostgreSQL Raw & Processed Separation</h3>
              <p className="mt-1 text-xs text-slate-400 leading-relaxed">
                Raw behavioural events remain untouched in Supabase PostgreSQL while NumPy/SciPy pipelines compute leak-free session features.
              </p>
            </div>
          </div>

          <div className="flex items-start gap-4">
            <div className="p-2.5 rounded-lg bg-cyan-500/10 border border-cyan-500/20 text-cyan-400">
              <Cpu className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-sm font-semibold text-white">Controlled Playwright Bot Suite</h3>
              <p className="mt-1 text-xs text-slate-400 leading-relaxed">
                Seven distinct automated bot paradigms (Bezier, Straight-line, Jitter, Constant-speed, Clicking, Replay, Keyboard) run on the same UI tasks.
              </p>
            </div>
          </div>

          <div className="flex items-start gap-4">
            <div className="p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-400">
              <ShieldCheck className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-sm font-semibold text-white">Ethics & Privacy by Design</h3>
              <p className="mt-1 text-xs text-slate-400 leading-relaxed">
                Informed 18+ consent, anonymous participant tokens, zero typed-content collection, and instant session withdrawal/deletion.
              </p>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
