import React from 'react';
import { Shield } from 'lucide-react';

export default function Footer() {
  return (
    <footer className="border-t border-slate-800/80 bg-[#020611] py-8 mt-16">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col sm:flex-row items-center justify-between gap-4 text-xs text-slate-400">
        <div className="flex items-center gap-2">
          <Shield className="w-4 h-4 text-cyan-500" />
          <span>
            <strong className="text-slate-200">TRACEGUARD</strong> — Academic Cybersecurity Research Platform
          </span>
        </div>
        <p className="text-center sm:text-right text-slate-500">
          Zero-content keystroke timing • Anonymous session IDs • Controlled bot simulation strictly separated from human sessions
        </p>
      </div>
    </footer>
  );
}
