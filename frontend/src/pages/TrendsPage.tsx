import React, { useState, useEffect, useCallback } from 'react';
import {
  LineChart as LineChartIcon,
  RefreshCw,
  Thermometer,
  Droplets,
  Activity,
  Flame,
  Clock,
  BarChart3,
  AlertCircle,
} from 'lucide-react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
} from 'recharts';
import { api } from '../services/api';
import type { HistoryReading, HourlyAveragePoint } from '../types';

type ViewMode = 'readings' | 'hourly';
type HoursOption = 1 | 6 | 24 | 72 | 168;
type DaysOption = 7 | 30;

export const TrendsPage: React.FC = () => {
  const [viewMode, setViewMode] = useState<ViewMode>('readings');
  const [hours, setHours] = useState<HoursOption>(24);
  const [days, setDays] = useState<DaysOption>(30);
  const [readings, setReadings] = useState<HistoryReading[]>([]);
  const [hourly, setHourly] = useState<HourlyAveragePoint[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fetchTrends = useCallback(async () => {
    setIsLoading(true);
    setErrorMsg(null);
    try {
      const [readingsData, hourlyData] = await Promise.all([
        api.getHistoryReadings('pond01', hours),
        api.getHistoryHourly('pond01', days),
      ]);
      setReadings(readingsData);
      setHourly(hourlyData);
    } catch (err: any) {
      console.error('Failed to fetch persisted trends', err);
      setErrorMsg(err?.message || 'Unable to load historical trends from backend.');
    } finally {
      setIsLoading(false);
    }
  }, [hours, days]);

  useEffect(() => {
    fetchTrends();
  }, [fetchTrends]);

  const chartData =
    viewMode === 'readings'
      ? readings.map((r) => {
          const d = new Date(r.ts);
          return {
            time:
              hours <= 24
                ? d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
                : d.toLocaleDateString([], { month: 'short', day: 'numeric' }) +
                  ' ' +
                  d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
            temperature: r.temperature,
            dissolved_oxygen: r.do,
            ph: r.ph,
            ammonia: r.ammonia,
            turbidity: r.turbidity,
            water_level: r.water_level,
          };
        })
      : hourly.map((h) => {
          const d = new Date(h.hour);
          return {
            time:
              d.toLocaleDateString([], { month: 'short', day: 'numeric' }) +
              ' ' +
              d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
            temperature: h.temperature,
            dissolved_oxygen: h.do,
            ph: h.ph,
            ammonia: h.ammonia,
            turbidity: h.turbidity,
            water_level: h.water_level,
          };
        });

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="glass-panel rounded-2xl p-6 shadow-glass flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <div className="p-2 rounded-xl bg-cyan-50 text-cyan-700 border border-cyan-200">
              <LineChartIcon className="w-5 h-5" />
            </div>
            <h1 className="text-xl font-bold text-slate-900 tracking-tight">
              Pond Telemetry Trends &amp; Analytics
            </h1>
          </div>
          <p className="text-xs text-slate-500">
            Persisted PostgreSQL/SQLite water quality readings and hourly averages for freshwater prawn pond #1.
          </p>
        </div>

        {/* Mode & Range Controls */}
        <div className="flex flex-wrap items-center gap-2">
          {/* Mode Toggle: Raw Readings vs Hourly Averages */}
          <div className="bg-slate-100 p-1 rounded-xl flex items-center text-xs font-medium border border-slate-200">
            <button
              onClick={() => setViewMode('readings')}
              className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-lg transition-colors ${
                viewMode === 'readings'
                  ? 'bg-white text-cyan-800 shadow-xs font-bold'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Clock className="w-3.5 h-3.5" />
              <span>Readings</span>
            </button>
            <button
              onClick={() => setViewMode('hourly')}
              className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-lg transition-colors ${
                viewMode === 'hourly'
                  ? 'bg-white text-cyan-800 shadow-xs font-bold'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <BarChart3 className="w-3.5 h-3.5" />
              <span>Hourly Avg</span>
            </button>
          </div>

          {/* Range Selector */}
          {viewMode === 'readings' ? (
            <div className="bg-slate-100 p-1 rounded-xl flex items-center text-xs font-medium border border-slate-200">
              {([
                { label: '1H', value: 1 },
                { label: '6H', value: 6 },
                { label: '24H', value: 24 },
                { label: '72H', value: 72 },
                { label: '7D', value: 168 },
              ] as const).map((opt) => (
                <button
                  key={opt.value}
                  onClick={() => setHours(opt.value)}
                  className={`px-3 py-1.5 rounded-lg transition-colors ${
                    hours === opt.value
                      ? 'bg-white text-cyan-800 shadow-xs font-bold'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          ) : (
            <div className="bg-slate-100 p-1 rounded-xl flex items-center text-xs font-medium border border-slate-200">
              {([
                { label: '7 Days', value: 7 },
                { label: '30 Days', value: 30 },
              ] as const).map((opt) => (
                <button
                  key={opt.value}
                  onClick={() => setDays(opt.value)}
                  className={`px-3 py-1.5 rounded-lg transition-colors ${
                    days === opt.value
                      ? 'bg-white text-cyan-800 shadow-xs font-bold'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          )}

          <button
            onClick={fetchTrends}
            disabled={isLoading}
            className="p-2 rounded-xl border border-slate-200 hover:bg-slate-50 text-slate-600 transition-colors"
            title="Refresh trend data"
          >
            <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin text-cyan-600' : ''}`} />
          </button>
        </div>
      </div>

      {/* Error State */}
      {errorMsg && (
        <div className="glass-panel rounded-2xl p-4 border border-red-200 bg-red-50/70 flex items-center gap-3 text-xs text-red-800">
          <AlertCircle className="w-4 h-4 text-red-600 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Loading State */}
      {isLoading ? (
        <div className="glass-panel rounded-2xl p-12 text-center shadow-glass">
          <RefreshCw className="w-8 h-8 mx-auto text-cyan-600 animate-spin mb-3" />
          <h3 className="font-bold text-slate-800 text-sm">Loading Historical Telemetry...</h3>
          <p className="text-xs text-slate-500 mt-1">
            Fetching persisted pond readings and hourly aggregates from the database.
          </p>
        </div>
      ) : chartData.length === 0 ? (
        /* Empty State */
        <div className="glass-panel rounded-2xl p-12 text-center shadow-glass">
          <LineChartIcon className="w-10 h-10 mx-auto text-cyan-600 mb-3 opacity-70" />
          <h3 className="font-bold text-slate-800 text-base">No Persisted Readings Yet</h3>
          <p className="text-xs text-slate-500 mt-1 max-w-md mx-auto">
            No telemetry snapshots were found for the selected time window. Live ESP32 MQTT readings are automatically saved every 60 seconds or whenever pond risk changes.
          </p>
        </div>
      ) : (
        /* Charts Grid */
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Dissolved Oxygen Chart */}
          <div className="glass-panel rounded-2xl p-6 shadow-glass">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-3">
              <div className="flex items-center gap-2">
                <div className="p-1.5 rounded-lg bg-blue-50 text-blue-600 border border-blue-200">
                  <Droplets className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="font-bold text-slate-900 text-sm">Dissolved Oxygen (mg/L)</h3>
                  <span className="text-[11px] text-slate-500">Critical: &lt;3.0 mg/L | Safe: &gt;5.0 mg/L</span>
                </div>
              </div>
              <span className="text-[11px] font-mono text-slate-400">{chartData.length} pts</span>
            </div>

            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                  <XAxis dataKey="time" tick={{ fontSize: 10, fill: '#64748b' }} />
                  <YAxis domain={[0, 10]} tick={{ fontSize: 10, fill: '#64748b' }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#ffffff',
                      borderColor: '#e2e8f0',
                      borderRadius: '12px',
                      fontSize: '12px',
                    }}
                  />
                  <ReferenceLine y={5.0} stroke="#10b981" strokeDasharray="4 4" label={{ value: 'Safe 5.0', fill: '#10b981', fontSize: 10 }} />
                  <ReferenceLine y={3.0} stroke="#ef4444" strokeDasharray="4 4" label={{ value: 'Critical 3.0', fill: '#ef4444', fontSize: 10 }} />
                  <Line
                    type="monotone"
                    dataKey="dissolved_oxygen"
                    name="DO (mg/L)"
                    stroke="#0284c7"
                    strokeWidth={2.5}
                    dot={{ r: 2 }}
                    activeDot={{ r: 5 }}
                    connectNulls
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Temperature Chart */}
          <div className="glass-panel rounded-2xl p-6 shadow-glass">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-3">
              <div className="flex items-center gap-2">
                <div className="p-1.5 rounded-lg bg-rose-50 text-rose-600 border border-rose-200">
                  <Thermometer className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="font-bold text-slate-900 text-sm">Water Temperature (°C)</h3>
                  <span className="text-[11px] text-slate-500">Optimal Growth Band: 27.0 - 31.0 °C</span>
                </div>
              </div>
              <span className="text-[11px] font-mono text-slate-400">{chartData.length} pts</span>
            </div>

            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                  <XAxis dataKey="time" tick={{ fontSize: 10, fill: '#64748b' }} />
                  <YAxis domain={[20, 38]} tick={{ fontSize: 10, fill: '#64748b' }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#ffffff',
                      borderColor: '#e2e8f0',
                      borderRadius: '12px',
                      fontSize: '12px',
                    }}
                  />
                  <ReferenceLine y={31.0} stroke="#f59e0b" strokeDasharray="4 4" label={{ value: 'Max Safe 31°C', fill: '#f59e0b', fontSize: 10 }} />
                  <ReferenceLine y={27.0} stroke="#10b981" strokeDasharray="4 4" label={{ value: 'Min Safe 27°C', fill: '#10b981', fontSize: 10 }} />
                  <Line
                    type="monotone"
                    dataKey="temperature"
                    name="Temp (°C)"
                    stroke="#e11d48"
                    strokeWidth={2.5}
                    dot={{ r: 2 }}
                    activeDot={{ r: 5 }}
                    connectNulls
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Water pH Chart */}
          <div className="glass-panel rounded-2xl p-6 shadow-glass">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-3">
              <div className="flex items-center gap-2">
                <div className="p-1.5 rounded-lg bg-emerald-50 text-emerald-600 border border-emerald-200">
                  <Activity className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="font-bold text-slate-900 text-sm">Water pH Level</h3>
                  <span className="text-[11px] text-slate-500">Safe Carapace Range: 7.2 - 8.4</span>
                </div>
              </div>
              <span className="text-[11px] font-mono text-slate-400">{chartData.length} pts</span>
            </div>

            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                  <XAxis dataKey="time" tick={{ fontSize: 10, fill: '#64748b' }} />
                  <YAxis domain={[6.0, 9.5]} tick={{ fontSize: 10, fill: '#64748b' }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#ffffff',
                      borderColor: '#e2e8f0',
                      borderRadius: '12px',
                      fontSize: '12px',
                    }}
                  />
                  <ReferenceLine y={8.4} stroke="#f59e0b" strokeDasharray="4 4" label={{ value: 'Max 8.4', fill: '#f59e0b', fontSize: 10 }} />
                  <ReferenceLine y={7.2} stroke="#10b981" strokeDasharray="4 4" label={{ value: 'Min 7.2', fill: '#10b981', fontSize: 10 }} />
                  <Line
                    type="monotone"
                    dataKey="ph"
                    name="pH"
                    stroke="#059669"
                    strokeWidth={2.5}
                    dot={{ r: 2 }}
                    activeDot={{ r: 5 }}
                    connectNulls
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Ammonia TAN Chart */}
          <div className="glass-panel rounded-2xl p-6 shadow-glass">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-3">
              <div className="flex items-center gap-2">
                <div className="p-1.5 rounded-lg bg-amber-50 text-amber-600 border border-amber-200">
                  <Flame className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="font-bold text-slate-900 text-sm">Ammonia TAN (ppm)</h3>
                  <span className="text-[11px] text-slate-500">Critical Toxicity: &gt;1.0 ppm | Safe: &lt;0.1 ppm</span>
                </div>
              </div>
              <span className="text-[11px] font-mono text-slate-400">{chartData.length} pts</span>
            </div>

            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                  <XAxis dataKey="time" tick={{ fontSize: 10, fill: '#64748b' }} />
                  <YAxis domain={[0, 1.5]} tick={{ fontSize: 10, fill: '#64748b' }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#ffffff',
                      borderColor: '#e2e8f0',
                      borderRadius: '12px',
                      fontSize: '12px',
                    }}
                  />
                  <ReferenceLine y={0.1} stroke="#10b981" strokeDasharray="4 4" label={{ value: 'Safe 0.1', fill: '#10b981', fontSize: 10 }} />
                  <ReferenceLine y={0.8} stroke="#ef4444" strokeDasharray="4 4" label={{ value: 'High 0.8', fill: '#ef4444', fontSize: 10 }} />
                  <Line
                    type="monotone"
                    dataKey="ammonia"
                    name="TAN (ppm)"
                    stroke="#d97706"
                    strokeWidth={2.5}
                    dot={{ r: 2 }}
                    activeDot={{ r: 5 }}
                    connectNulls
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
