import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { ShieldCheck, Activity, Lock } from 'lucide-react';

export default function Navbar() {
  const { pathname } = useLocation();

  const navLinkClass = (active) =>
    `px-3.5 py-2 rounded-lg text-sm font-medium transition-colors ${
      active
        ? 'bg-cyan-500/15 text-cyan-300 border border-cyan-500/30'
        : 'text-slate-300 hover:text-white hover:bg-slate-800/60'
    }`;

  return (
    <header className="sticky top-0 z-40 border-b border-slate-800/80 bg-[#030816]/90 backdrop-blur-xl">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
        <Link to="/" className="flex items-center gap-3 group">
          <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-blue-600 to-cyan-500 p-0.5 shadow-lg shadow-cyan-500/20">
            <div className="w-full h-full bg-[#040b1d] rounded-[6px] flex items-center justify-center">
              <ShieldCheck className="w-5 h-5 text-cyan-400 group-hover:scale-110 transition-transform" />
            </div>
          </div>
          <div>
            <span className="font-bold tracking-wider text-white text-base">TRACEGUARD</span>
            <span className="hidden sm:block text-[10px] font-mono uppercase tracking-widest text-cyan-400/80">
              Behavioural Intelligence
            </span>
          </div>
        </Link>

        <nav className="flex items-center gap-2">
          <Link to="/" className={navLinkClass(pathname === '/')}>
            Home
          </Link>
          <Link to="/consent" className={navLinkClass(pathname === '/consent' || pathname === '/collect')}>
            <span className="inline-flex items-center gap-1.5">
              <Activity className="w-3.5 h-3.5" />
              Participate
            </span>
          </Link>
          <Link to="/admin" className={navLinkClass(pathname.startsWith('/admin'))}>
            <span className="inline-flex items-center gap-1.5">
              <Lock className="w-3.5 h-3.5" />
              Admin Dashboard
            </span>
          </Link>
        </nav>
      </div>
    </header>
  );
}
