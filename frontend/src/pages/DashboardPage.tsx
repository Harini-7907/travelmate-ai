import React, { useEffect, useState } from 'react';
import { Activity, Database, Globe, Lock, Sparkles, Users } from 'lucide-react';
import { apiClient } from '../services/api';
import { HealthResponse } from '../types';

export const DashboardPage: React.FC = () => {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  useEffect(() => {
    apiClient
      .getHealth()
      .then((res) => {
        setHealth(res);
        setHealthError(null);
      })
      .catch((err: Error) => {
        setHealthError(err.message);
      });
  }, []);

  return (
    <div className="space-y-8">
      <section className="rounded-2xl border border-slate-800 bg-gradient-to-br from-slate-900 via-slate-900 to-slate-950 p-8 shadow-xl">
        <div className="max-w-3xl space-y-4">
          <span className="inline-flex items-center gap-2 rounded-full border border-brand-500/30 bg-brand-500/10 px-3 py-1 text-xs font-semibold uppercase tracking-wider text-brand-500">
            <Sparkles className="h-3.5 w-3.5" />
            Architecture Foundation Ready
          </span>
          <h1 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
            Collaborative Group Itinerary Canvas &amp; Real-Time Logistics Engine
          </h1>
          <p className="text-base leading-relaxed text-slate-400">
            Synchronized multiplayer trip-planning canvas with deterministic budget balancing,
            PostGIS geospatial proximity filtering, and pgvector RAG-grounded AI Concierge
            recommendations.
          </p>
        </div>
      </section>

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
              API &amp; Sync Gateway
            </span>
            <Activity className="h-4 w-4 text-emerald-400" />
          </div>
          <p className="mt-3 text-lg font-semibold text-white">
            {health ? health.status.toUpperCase() : healthError ? 'OFFLINE' : 'CHECKING...'}
          </p>
          <p className="mt-1 text-xs text-slate-400">
            Target Sync Drift: &lt; 100ms
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Spatial &amp; Vector Store
            </span>
            <Database className="h-4 w-4 text-sky-400" />
          </div>
          <p className="mt-3 text-lg font-semibold text-white">PostgreSQL + PostGIS</p>
          <p className="mt-1 text-xs text-slate-400">pgvector RAG + Redis Cache</p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Constraint Engine
            </span>
            <Globe className="h-4 w-4 text-brand-500" />
          </div>
          <p className="mt-3 text-lg font-semibold text-white">100% Rule Compliance</p>
          <p className="mt-1 text-xs text-slate-400">Budget • Dietary • Hours • 2km Radius</p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Security &amp; RBAC
            </span>
            <Lock className="h-4 w-4 text-amber-400" />
          </div>
          <p className="mt-3 text-lg font-semibold text-white">4-Tier JWT Access</p>
          <p className="mt-1 text-xs text-slate-400">Viewer • Planner • Leader • Admin</p>
        </div>
      </section>

      <section className="rounded-xl border border-slate-800 bg-slate-900/40 p-6">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-200">
          <Users className="h-4 w-4 text-brand-500" />
          <span>Core Epics Scaffolded</span>
        </div>
        <div className="mt-4 grid gap-4 md:grid-cols-3 text-sm text-slate-400">
          <div className="rounded-lg border border-slate-800/80 bg-slate-950/60 p-4">
            <h3 className="font-semibold text-white">Epic 1: Real-Time Trip Board</h3>
            <p className="mt-1 text-xs leading-relaxed">
              Authoritative board state machine (Drafting → Voting → Locked) with optimistic
              concurrency position versioning and WebSocket room broadcasts.
            </p>
          </div>
          <div className="rounded-lg border border-slate-800/80 bg-slate-950/60 p-4">
            <h3 className="font-semibold text-white">Epic 2: AI Concierge &amp; Logistics</h3>
            <p className="mt-1 text-xs leading-relaxed">
              Hard constraint filtering (budget, dietary tags, hours, proximity), 40/30/30 weighted
              ranking, grounded RAG Q&amp;A citations, and &lt; 1s conflict detection.
            </p>
          </div>
          <div className="rounded-lg border border-slate-800/80 bg-slate-950/60 p-4">
            <h3 className="font-semibold text-white">Epic 3: Dashboard &amp; Analytics</h3>
            <p className="mt-1 text-xs leading-relaxed">
              Hybrid content + collaborative filtering recommendation rail, 100% accurate Decimal
              budget reconciliation, and validated admin dataset ingestion.
            </p>
          </div>
        </div>
      </section>
    </div>
  );
};
