import React, { useState, useEffect, useCallback } from 'react';
import {
  BellRing,
  CheckCircle2,
  Filter,
  Clock,
  RefreshCw,
  AlertCircle,
  Timer,
} from 'lucide-react';
import { api } from '../services/api';
import { StatusPill } from '../components/StatusPill';
import type { HistoryAlertEvent, HistoryAlertsSummary } from '../types';

function formatDuration(seconds: number | null, startedAt: string, resolvedAt: string | null): string {
  let totalSec = seconds;
  if (totalSec === null || totalSec === undefined) {
    if (!resolvedAt) {
      totalSec = Math.max(0, Math.floor((Date.now() - new Date(startedAt).getTime()) / 1000));
    } else {
      totalSec = Math.max(0, Math.floor((new Date(resolvedAt).getTime() - new Date(startedAt).getTime()) / 1000));
    }
  }
  const s = Math.max(0, Math.round(totalSec));
  if (s < 60) return `${s}s`;
  const mins = Math.floor(s / 60);
  const remSec = s % 60;
  if (mins < 60) return remSec > 0 ? `${mins}m ${remSec}s` : `${mins}m`;
  const hrs = Math.floor(mins / 60);
  const remMin = mins % 60;
  return remMin > 0 ? `${hrs}h ${remMin}m` : `${hrs}h`;
}

function formatSnapshotSummary(snap: Record<string, any> | undefined): string {
  if (!snap || Object.keys(snap).length === 0) return 'No sensor snapshot';
  const parts: string[] = [];
  if (snap.temperature != null) parts.push(`Temp ${snap.temperature}°C`);
  if (snap.do != null) parts.push(`DO ${snap.do} mg/L`);
  if (snap.ammonia != null) parts.push(`NH3 ${snap.ammonia} ppm`);
  if (snap.ph != null) parts.push(`pH ${snap.ph}`);
  if (snap.turbidity != null) parts.push(`Turb ${snap.turbidity} NTU`);
  return parts.length > 0 ? parts.join(' • ') : JSON.stringify(snap);
}

export const AlertsPage: React.FC = () => {
  const [events, setEvents] = useState<HistoryAlertEvent[]>([]);
  const [summary, setSummary] = useState<HistoryAlertsSummary | null>(null);
  const [days, setDays] = useState<number>(7);
  const [severityFilter, setSeverityFilter] = useState<string>('ALL');
  const [statusFilter, setStatusFilter] = useState<'ALL' | 'OPEN' | 'RESOLVED'>('ALL');
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fetchAlerts = useCallback(async () => {
    setIsLoading(true);
    setErrorMsg(null);
    try {
      const [alertsData, summaryData] = await Promise.all([
        api.getHistoryAlerts('pond01', days),
        api.getHistoryAlertsSummary(days, 'pond01'),
      ]);
      setEvents(alertsData);
      setSummary(summaryData);
    } catch (err: any) {
      console.error('Failed to fetch persisted alerts history', err);
      setErrorMsg(err?.message || 'Unable to load alert events from backend.');
    } finally {
      setIsLoading(false);
    }
  }, [days]);

  useEffect(() => {
    fetchAlerts();
  }, [fetchAlerts]);

  const filteredEvents = events.filter((ev) => {
    if (statusFilter === 'OPEN' && ev.resolved_at !== null) return false;
    if (statusFilter === 'RESOLVED' && ev.resolved_at === null) return false;
    if (severityFilter !== 'ALL') {
      const effectiveSev = (ev.peak_severity || ev.severity || '').toUpperCase();
      if (effectiveSev !== severityFilter) return false;
    }
    return true;
  });

  const openCount = events.filter((e) => e.resolved_at === null).length;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="glass-panel rounded-2xl p-6 shadow-glass flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 mb-1 flex-wrap">
            <div className="p-2 rounded-xl bg-red-50 text-red-600 border border-red-200">
              <BellRing className="w-5 h-5" />
            </div>
            <h1 className="text-xl font-bold text-slate-900 tracking-tight">Alerts &amp; Incident History</h1>
            {openCount > 0 && (
              <span className="text-xs font-bold px-2.5 py-0.5 rounded-full bg-red-100 text-red-700 border border-red-200">
                {openCount} Active Now
              </span>
            )}
          </div>
          <p className="text-xs text-slate-500">
            Persisted lifecycle log of hazard events showing start time, resolution time, duration, and parameter snapshots.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div className="bg-slate-100 p-1 rounded-xl flex items-center text-xs font-medium border border-slate-200">
            {[1, 7, 30, 90].map((d) => (
              <button
                key={d}
                onClick={() => setDays(d)}
                className={`px-2.5 py-1 rounded-lg transition-colors ${
                  days === d
                    ? 'bg-white text-cyan-800 shadow-xs font-bold'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {d}D
              </button>
            ))}
          </div>

          <button
            onClick={fetchAlerts}
            disabled={isLoading}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-600 text-xs font-medium transition-colors"
            title="Refresh persisted alerts"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin text-cyan-600' : ''}`} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Summary Strip */}
      {summary && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="glass-panel rounded-2xl p-4 shadow-glass">
            <span className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
              Events ({summary.days}d)
            </span>
            <p className="text-2xl font-black text-slate-900 mt-1">{summary.total_events}</p>
          </div>
          <div className="glass-panel rounded-2xl p-4 shadow-glass">
            <span className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
              Currently Open
            </span>
            <p className={`text-2xl font-black mt-1 ${summary.open_events > 0 ? 'text-red-600' : 'text-emerald-600'}`}>
              {summary.open_events}
            </p>
          </div>
          <div className="glass-panel rounded-2xl p-4 shadow-glass">
            <span className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
              Total Critical Duration
            </span>
            <p className="text-2xl font-black text-slate-900 mt-1">
              {formatDuration(summary.total_critical_seconds, new Date().toISOString(), new Date().toISOString())}
            </p>
          </div>
        </div>
      )}

      {/* Filter Bar */}
      <div className="glass-panel rounded-2xl p-4 shadow-glass flex flex-wrap items-center justify-between gap-3 text-xs">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="font-semibold text-slate-600 flex items-center gap-1">
            <Filter className="w-3.5 h-3.5 text-slate-400" />
            Severity:
          </span>
          {['ALL', 'CRITICAL', 'HIGH', 'MEDIUM'].map((sev) => (
            <button
              key={sev}
              onClick={() => setSeverityFilter(sev)}
              className={`px-3 py-1 rounded-lg border font-medium transition-colors ${
                severityFilter === sev
                  ? 'bg-slate-900 text-white border-slate-900'
                  : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
              }`}
            >
              {sev}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-1.5">
          {(['ALL', 'OPEN', 'RESOLVED'] as const).map((st) => (
            <button
              key={st}
              onClick={() => setStatusFilter(st)}
              className={`px-3 py-1 rounded-lg border font-medium transition-colors ${
                statusFilter === st
                  ? 'bg-cyan-700 text-white border-cyan-700'
                  : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
              }`}
            >
              {st}
            </button>
          ))}
        </div>
      </div>

      {/* Error State */}
      {errorMsg && (
        <div className="glass-panel rounded-2xl p-4 border border-red-200 bg-red-50/70 flex items-center gap-3 text-xs text-red-800">
          <AlertCircle className="w-4 h-4 text-red-600 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Alert Events Feed */}
      <div className="space-y-3">
        {isLoading ? (
          <div className="glass-panel rounded-2xl p-12 text-center shadow-glass">
            <RefreshCw className="w-8 h-8 mx-auto text-cyan-600 animate-spin mb-3" />
            <h3 className="font-bold text-slate-800 text-sm">Loading Alert History...</h3>
            <p className="text-xs text-slate-500 mt-1">
              Querying persisted pond alert events from database.
            </p>
          </div>
        ) : filteredEvents.length === 0 ? (
          <div className="glass-panel rounded-2xl p-12 text-center shadow-glass">
            <CheckCircle2 className="w-12 h-12 mx-auto text-emerald-500 mb-2 opacity-80" />
            <h3 className="font-bold text-slate-800 text-base">No Alert Events Found</h3>
            <p className="text-xs text-slate-500 mt-1 max-w-sm mx-auto">
              There are no persisted alert events matching your filters in the last {days} day(s).
            </p>
          </div>
        ) : (
          filteredEvents.map((ev) => {
            const isOpen = ev.resolved_at === null;
            const displaySeverity = ev.peak_severity || ev.severity;
            return (
              <div
                key={ev.id}
                className={`glass-panel rounded-2xl p-5 shadow-glass transition-all hover:shadow-glass-hover ${
                  isOpen
                    ? displaySeverity === 'CRITICAL'
                      ? 'border-l-4 border-l-red-500 border-red-200 bg-red-50/10'
                      : displaySeverity === 'HIGH'
                      ? 'border-l-4 border-l-orange-500 border-orange-200 bg-orange-50/10'
                      : 'border-l-4 border-l-amber-500 border-amber-200'
                    : 'border-slate-200/90'
                }`}
              >
                <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 mb-2">
                  <div className="space-y-1.5">
                    <div className="flex items-center gap-2 flex-wrap">
                      <StatusPill status={displaySeverity} size="sm" />
                      {ev.peak_severity && ev.peak_severity !== ev.severity && (
                        <span className="text-[10px] font-semibold px-2 py-0.5 rounded bg-slate-100 text-slate-600 border border-slate-200">
                          Initial: {ev.severity} &rarr; Peak: {ev.peak_severity}
                        </span>
                      )}
                      <span className="font-mono text-xs font-bold text-slate-900 bg-slate-100 px-2.5 py-0.5 rounded border border-slate-200">
                        {ev.rule_id}
                      </span>
                      {ev.parameters_involved.map((param) => (
                        <span
                          key={param}
                          className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-cyan-50 text-cyan-800 border border-cyan-200"
                        >
                          {param}
                        </span>
                      ))}
                    </div>
                    <p className="text-xs text-slate-700 leading-relaxed">{ev.message}</p>
                  </div>

                  <div className="shrink-0">
                    {isOpen ? (
                      <span className="inline-flex items-center gap-1.5 text-[11px] font-bold text-red-700 bg-red-50 px-2.5 py-1 rounded-lg border border-red-200">
                        <span className="w-2 h-2 rounded-full bg-red-500 animate-pulse" />
                        Ongoing
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded-lg border border-emerald-200">
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        Resolved
                      </span>
                    )}
                  </div>
                </div>

                {/* Parameter Snapshot & Recommended Actions */}
                <div className="mt-3 p-3 rounded-xl bg-slate-50 border border-slate-200/80 text-xs space-y-1.5">
                  <div>
                    <span className="font-semibold text-slate-700">Trigger Snapshot: </span>
                    <span className="font-mono text-slate-600">{formatSnapshotSummary(ev.snapshot)}</span>
                  </div>
                  {ev.peak_snapshot && JSON.stringify(ev.peak_snapshot) !== JSON.stringify(ev.snapshot) && (
                    <div>
                      <span className="font-semibold text-red-700">Peak Snapshot: </span>
                      <span className="font-mono text-red-700">{formatSnapshotSummary(ev.peak_snapshot)}</span>
                    </div>
                  )}
                  {ev.recommended_actions && ev.recommended_actions.length > 0 && (
                    <div className="pt-1 border-t border-slate-200/70">
                      <span className="font-semibold text-slate-700">Recommended Actions: </span>
                      <span className="text-slate-600">
                        {ev.recommended_actions
                          .map((a) => (typeof a === 'string' ? a : `${a.title}: ${a.description}`))
                          .join(' | ')}
                      </span>
                    </div>
                  )}
                </div>

                {/* Footer Timing & Duration */}
                <div className="mt-3 pt-3 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
                  <div className="flex flex-wrap items-center gap-4">
                    <span className="flex items-center gap-1">
                      <Clock className="w-3.5 h-3.5 text-slate-400" />
                      <strong>Start:</strong> {new Date(ev.started_at).toLocaleString()}
                    </span>
                    <span>
                      <strong>End:</strong>{' '}
                      {ev.resolved_at ? new Date(ev.resolved_at).toLocaleString() : 'Still active'}
                    </span>
                    <span className="flex items-center gap-1 text-slate-700 font-semibold">
                      <Timer className="w-3.5 h-3.5 text-cyan-600" />
                      Duration: {formatDuration(ev.duration_seconds, ev.started_at, ev.resolved_at)}
                    </span>
                  </div>
                  <span className="font-mono text-[10px] text-slate-400">Pond: {ev.pond_id}</span>
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* External Notification Dispatch Status */}
      <div className="glass-panel rounded-2xl p-6 shadow-glass">
        <h3 className="font-semibold text-slate-900 text-sm mb-1">External Notification Integrations</h3>
        <p className="text-xs text-slate-500 mb-3">
          Channel status per system configuration. Alerts are dispatched in-app; external delivery channels are marked below.
        </p>

        <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
            <span className="text-slate-500 block mb-0.5">In-App Notification Bell</span>
            <span className="font-bold text-emerald-700">Active (Real-time)</span>
          </div>

          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
            <span className="text-slate-500 block mb-0.5">Email Alerts (SMTP)</span>
            <span className="font-bold text-slate-500">Not configured</span>
          </div>

          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
            <span className="text-slate-500 block mb-0.5">SMS Gateway (Twilio)</span>
            <span className="font-bold text-slate-500">Not configured</span>
          </div>

          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
            <span className="text-slate-500 block mb-0.5">Telegram Bot Channel</span>
            <span className="font-bold text-slate-500">Not configured</span>
          </div>
        </div>
      </div>
    </div>
  );
};
