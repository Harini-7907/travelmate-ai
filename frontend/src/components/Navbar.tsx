import React, { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Compass, Layers, LogIn, LogOut, ShieldCheck, Sparkles, UserPlus } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { AuthModal } from './AuthModal';

export const Navbar: React.FC = () => {
  const location = useLocation();
  const { user, isAuthenticated, logout } = useAuth();
  const [isAuthModalOpen, setIsAuthModalOpen] = useState(false);
  const [authModalMode, setAuthModalMode] = useState<'login' | 'register'>('login');

  const openAuthModal = (mode: 'login' | 'register') => {
    setAuthModalMode(mode);
    setIsAuthModalOpen(true);
  };

  const getRoleBadgeClasses = (role: string) => {
    switch (role.toLowerCase()) {
      case 'admin':
        return 'border-purple-500/40 bg-purple-500/15 text-purple-300';
      case 'leader':
        return 'border-brand-500/40 bg-brand-500/15 text-brand-300';
      case 'planner':
        return 'border-sky-500/40 bg-sky-500/15 text-sky-300';
      default:
        return 'border-slate-700 bg-slate-800 text-slate-300';
    }
  };

  return (
    <>
      <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-slate-950/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6 lg:px-8">
          <Link to="/" className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-brand-700 shadow-lg shadow-brand-500/20">
              <Compass className="h-5 w-5 text-white" />
            </div>
            <div>
              <span className="text-lg font-bold tracking-tight text-white">TravelMate AI</span>
              <span className="ml-2 rounded-full border border-brand-500/30 bg-brand-500/10 px-2.5 py-0.5 text-xs font-medium text-brand-500">
                Trip War Room
              </span>
            </div>
          </Link>

          <nav className="flex items-center gap-2 sm:gap-4">
            <Link
              to="/"
              className={`flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                location.pathname === '/'
                  ? 'bg-slate-800 text-white'
                  : 'text-slate-400 hover:bg-slate-900 hover:text-slate-200'
              }`}
            >
              <Layers className="h-4 w-4" />
              <span>Dashboard</span>
            </Link>
            <Link
              to="/war-room"
              className={`flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                location.pathname.startsWith('/war-room')
                  ? 'bg-slate-800 text-white'
                  : 'text-slate-400 hover:bg-slate-900 hover:text-slate-200'
              }`}
            >
              <Sparkles className="h-4 w-4 text-brand-500" />
              <span>War Room Canvas</span>
            </Link>

            {/* Authentication & User Status */}
            {isAuthenticated && user ? (
              <div className="flex items-center gap-2 sm:gap-3 pl-2 sm:border-l sm:border-slate-800">
                <div className="hidden sm:flex flex-col text-right">
                  <span className="text-xs font-semibold text-white leading-tight">
                    {user.displayName}
                  </span>
                  <span className="text-[10px] text-slate-400 leading-tight">
                    {user.email}
                  </span>
                </div>
                <div
                  className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium ${getRoleBadgeClasses(
                    user.role
                  )}`}
                >
                  <ShieldCheck className="h-3 w-3" />
                  <span>{user.role.toUpperCase()}</span>
                </div>
                <button
                  type="button"
                  onClick={logout}
                  className="flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900/80 px-2.5 py-1.5 text-xs font-medium text-slate-300 hover:border-slate-700 hover:bg-slate-800 hover:text-white transition"
                  title="Sign Out"
                >
                  <LogOut className="h-3.5 w-3.5 text-slate-400" />
                  <span className="hidden sm:inline">Sign Out</span>
                </button>
              </div>
            ) : (
              <div className="flex items-center gap-2 pl-2 sm:border-l sm:border-slate-800">
                <div className="hidden items-center gap-1.5 rounded-full border border-slate-800 bg-slate-900/60 px-2.5 py-1 text-xs text-slate-400 md:flex">
                  <ShieldCheck className="h-3.5 w-3.5 text-slate-500" />
                  <span>GUEST</span>
                </div>
                <button
                  type="button"
                  onClick={() => openAuthModal('login')}
                  className="flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:border-slate-700 hover:bg-slate-800 hover:text-white transition"
                >
                  <LogIn className="h-3.5 w-3.5 text-brand-400" />
                  <span>Sign In</span>
                </button>
                <button
                  type="button"
                  onClick={() => openAuthModal('register')}
                  className="hidden sm:flex items-center gap-1.5 rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white shadow-sm hover:bg-brand-500 transition"
                >
                  <UserPlus className="h-3.5 w-3.5" />
                  <span>Register</span>
                </button>
              </div>
            )}
          </nav>
        </div>
      </header>

      {/* Controlled Auth Modal */}
      <AuthModal
        isOpen={isAuthModalOpen}
        onClose={() => setIsAuthModalOpen(false)}
        initialMode={authModalMode}
      />
    </>
  );
};
