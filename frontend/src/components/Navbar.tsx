import React, { useState, useEffect } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  Compass,
  Layers,
  LogIn,
  LogOut,
  Menu,
  ShieldCheck,
  Sparkles,
  UserPlus,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { AuthModal } from './AuthModal';

export const Navbar: React.FC = () => {
  const location = useLocation();
  const { user, isAuthenticated, logout } = useAuth();
  const [isAuthModalOpen, setIsAuthModalOpen] = useState(false);
  const [authModalMode, setAuthModalMode] = useState<'login' | 'register'>('login');
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);

  // Close mobile navigation menu on route change
  useEffect(() => {
    setIsMobileMenuOpen(false);
  }, [location.pathname]);

  // Handle escape key to dismiss mobile navigation menu
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && isMobileMenuOpen) {
        setIsMobileMenuOpen(false);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isMobileMenuOpen]);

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
          {/* Brand Logo & Platform Title */}
          <Link
            to="/"
            onClick={() => setIsMobileMenuOpen(false)}
            className="flex items-center gap-2.5 sm:gap-3 shrink-0"
          >
            <div className="flex h-9 w-9 sm:h-10 sm:w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-brand-700 shadow-lg shadow-brand-500/20">
              <Compass className="h-5 w-5 text-white" />
            </div>
            <div className="flex items-center">
              <span className="text-base sm:text-lg font-bold tracking-tight text-white whitespace-nowrap">
                TravelMate AI
              </span>
              <span className="hidden min-[420px]:inline ml-2 rounded-full border border-brand-500/30 bg-brand-500/10 px-2 py-0.5 text-[11px] sm:text-xs font-medium text-brand-500 whitespace-nowrap">
                Trip War Room
              </span>
            </div>
          </Link>

          {/* Desktop Navigation (>= md, visually unchanged) */}
          <nav className="hidden md:flex items-center gap-2 sm:gap-4">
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

            {/* Authentication & User Status on Desktop */}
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
                <div className="hidden items-center gap-1.5 rounded-full border border-slate-800 bg-slate-900/60 px-2.5 py-1 text-xs text-slate-400 lg:flex">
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

          {/* Mobile Hamburger Controls (< md) */}
          <div className="flex md:hidden items-center gap-2">
            {isAuthenticated && user && (
              <div
                className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-medium ${getRoleBadgeClasses(
                  user.role
                )}`}
              >
                <ShieldCheck className="h-2.5 w-2.5" />
                <span>{user.role.toUpperCase()}</span>
              </div>
            )}
            <button
              type="button"
              data-testid="mobile-menu-toggle"
              aria-label={isMobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
              aria-expanded={isMobileMenuOpen}
              aria-controls="mobile-navigation-menu"
              onClick={() => setIsMobileMenuOpen((prev) => !prev)}
              className="inline-flex items-center justify-center rounded-xl border border-slate-800 bg-slate-900/80 p-2 text-slate-400 hover:border-slate-700 hover:bg-slate-800 hover:text-white focus:outline-none focus:ring-2 focus:ring-brand-500 transition"
            >
              {isMobileMenuOpen ? (
                <X className="h-5 w-5 text-slate-200" />
              ) : (
                <Menu className="h-5 w-5 text-slate-200" />
              )}
            </button>
          </div>
        </div>

        {/* Mobile Navigation Dropdown Drawer (< md) */}
        {isMobileMenuOpen && (
          <div
            id="mobile-navigation-menu"
            data-testid="mobile-navigation-menu"
            className="md:hidden border-t border-slate-800/90 bg-slate-950/95 px-4 pt-3 pb-5 space-y-3 backdrop-blur-xl shadow-2xl animate-in fade-in slide-in-from-top-2 duration-150"
          >
            {/* User Profile Card (Authenticated) */}
            {isAuthenticated && user ? (
              <div className="flex items-center justify-between p-3 rounded-xl bg-slate-900/70 border border-slate-800">
                <div className="flex flex-col min-w-0 pr-2">
                  <span className="text-xs font-semibold text-white truncate">
                    {user.displayName}
                  </span>
                  <span className="text-[11px] text-slate-400 truncate">
                    {user.email}
                  </span>
                </div>
                <div
                  data-testid="mobile-user-role-badge"
                  className={`shrink-0 inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-medium ${getRoleBadgeClasses(
                    user.role
                  )}`}
                >
                  <ShieldCheck className="h-3 w-3" />
                  <span>{user.role.toUpperCase()}</span>
                </div>
              </div>
            ) : (
              <div className="flex items-center gap-2 p-2.5 rounded-xl bg-slate-900/50 border border-slate-800/80 text-xs text-slate-400">
                <ShieldCheck className="h-4 w-4 text-slate-500 shrink-0" />
                <span>Browsing as Guest</span>
              </div>
            )}

            {/* Navigation Links */}
            <div className="space-y-1">
              <Link
                to="/"
                data-testid="mobile-nav-dashboard"
                onClick={() => setIsMobileMenuOpen(false)}
                className={`flex items-center gap-2.5 rounded-xl px-3.5 py-2.5 text-sm font-medium transition focus:outline-none focus:ring-2 focus:ring-brand-500 ${
                  location.pathname === '/'
                    ? 'bg-slate-800 text-white font-semibold shadow-inner'
                    : 'text-slate-300 hover:bg-slate-900 hover:text-white'
                }`}
              >
                <Layers className="h-4 w-4 text-brand-400" />
                <span>Dashboard</span>
              </Link>
              <Link
                to="/war-room"
                data-testid="mobile-nav-warroom"
                onClick={() => setIsMobileMenuOpen(false)}
                className={`flex items-center gap-2.5 rounded-xl px-3.5 py-2.5 text-sm font-medium transition focus:outline-none focus:ring-2 focus:ring-brand-500 ${
                  location.pathname.startsWith('/war-room')
                    ? 'bg-slate-800 text-white font-semibold shadow-inner'
                    : 'text-slate-300 hover:bg-slate-900 hover:text-white'
                }`}
              >
                <Sparkles className="h-4 w-4 text-brand-500" />
                <span>War Room Canvas</span>
              </Link>
            </div>

            {/* Authentication Action Controls */}
            <div className="pt-2 border-t border-slate-800/80">
              {isAuthenticated && user ? (
                <button
                  type="button"
                  data-testid="mobile-sign-out-btn"
                  onClick={() => {
                    setIsMobileMenuOpen(false);
                    logout();
                  }}
                  className="w-full flex items-center justify-center gap-2 rounded-xl border border-slate-800 bg-slate-900 px-4 py-2.5 text-xs font-semibold text-rose-300 hover:border-rose-500/40 hover:bg-rose-500/10 hover:text-rose-200 transition focus:outline-none focus:ring-2 focus:ring-brand-500"
                >
                  <LogOut className="h-4 w-4 text-rose-400" />
                  <span>Sign Out</span>
                </button>
              ) : (
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    data-testid="mobile-sign-in-btn"
                    onClick={() => {
                      setIsMobileMenuOpen(false);
                      openAuthModal('login');
                    }}
                    className="flex items-center justify-center gap-1.5 rounded-xl border border-slate-800 bg-slate-900 px-3 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800 hover:text-white transition focus:outline-none focus:ring-2 focus:ring-brand-500"
                  >
                    <LogIn className="h-3.5 w-3.5 text-brand-400" />
                    <span>Sign In</span>
                  </button>
                  <button
                    type="button"
                    data-testid="mobile-register-btn"
                    onClick={() => {
                      setIsMobileMenuOpen(false);
                      openAuthModal('register');
                    }}
                    className="flex items-center justify-center gap-1.5 rounded-xl bg-brand-600 px-3 py-2 text-xs font-semibold text-white shadow-sm hover:bg-brand-500 transition focus:outline-none focus:ring-2 focus:ring-brand-500"
                  >
                    <UserPlus className="h-3.5 w-3.5" />
                    <span>Register</span>
                  </button>
                </div>
              )}
            </div>
          </div>
        )}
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
