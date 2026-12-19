import React, { useState } from 'react';
import { StargazingRecommendation } from '../types';
import {
  CHART, WORTH_GOING_SCORE, byDate, formatNightDate, formatWindow, parseNightDate, qualityLabel,
} from '../format';

interface NightsChartProps {
  recommendations: StargazingRecommendation[];
  selectedDate: string | null;
  onSelect: (date: string) => void;
}

const PLOT_HEIGHT = 160; // px, the bars' area; the axis labels sit below it

/** One column per night, in date order. Height is the night score (0-100). */
export const NightsChart: React.FC<NightsChartProps> = ({ recommendations, selectedDate, onSelect }) => {
  const [hovered, setHovered] = useState<number | null>(null);
  const [showTable, setShowTable] = useState(false);
  const nights = byDate(recommendations);
  if (nights.length === 0) return null;

  const firstOutlook = nights.findIndex(n => !n.conditions.weather_available);
  const forecastCount = firstOutlook === -1 ? nights.length : firstOutlook;
  const tz = nights[0].conditions.timezone_abbreviation ?? '';

  // Label every night up to 10, every other night up to 16, then weekly.
  const labelEvery = nights.length <= 10 ? 1 : nights.length <= 16 ? 2 : 7;

  const tooltipNight = hovered != null ? nights[hovered] : null;

  return (
    <div>
      <div className="flex items-center justify-between mb-3 gap-2">
        <p className="text-sm text-gray-400">
          Night score, 0–100. Pick a night to see it hour by hour.
        </p>
        <button
          onClick={() => setShowTable(s => !s)}
          className="text-xs text-gray-300 hover:text-white underline decoration-white/30 underline-offset-4 shrink-0"
        >
          {showTable ? 'Show chart' : 'Show as table'}
        </button>
      </div>

      {showTable ? (
        <NightsTable nights={nights} tz={tz} selectedDate={selectedDate} onSelect={onSelect} />
      ) : (
        <div className="relative" onMouseLeave={() => setHovered(null)}>
          {/* Section labels: forecast vs moon-only outlook */}
          <div className="flex text-xs text-gray-400 mb-2">
            <div style={{ width: `${(forecastCount / nights.length) * 100}%` }} className="pr-2 truncate">
              {forecastCount > 0 && 'With weather forecast'}
            </div>
            {firstOutlook !== -1 && (
              <div className="pl-2 border-l border-white/20 truncate">Outlined: moon and darkness only, if skies are clear</div>
            )}
          </div>

          <div className="relative" style={{ height: PLOT_HEIGHT }}>
            {/* Recessive gridlines at 50 and 100 */}
            {[50, 100].map(v => (
              <div key={v} className="absolute left-0 right-0" style={{ bottom: `${v}%`, borderTop: `1px solid ${CHART.grid}` }} />
            ))}
            <div className="absolute left-0 right-0 bottom-0" style={{ borderTop: '1px solid rgba(255,255,255,0.25)' }} />

            {/* Bars */}
            <div className="absolute inset-0 flex items-end">
              {nights.map((night, i) => {
                const score = night.conditions.night_score;
                const selected = night.date === selectedDate;
                const outlook = !night.conditions.weather_available;
                const label = `${formatNightDate(night.date, 'long')}: ${qualityLabel(score)}, score ${Math.round(score)}${outlook ? ' if skies are clear (no weather forecast yet)' : ''}`;
                return (
                  <button
                    key={night.date}
                    type="button"
                    aria-label={label}
                    aria-pressed={selected}
                    onClick={() => onSelect(night.date)}
                    onMouseEnter={() => setHovered(i)}
                    onFocus={() => setHovered(i)}
                    onBlur={() => setHovered(null)}
                    className={`relative h-full flex-1 flex items-end justify-center focus:outline-none group ${
                      i === firstOutlook && i > 0 ? 'border-l border-white/20' : ''
                    }`}
                    style={{ minWidth: 0, minHeight: 0, padding: '0 1px' }}
                  >
                    {selected && (
                      <span
                        className="absolute text-xs font-semibold text-white"
                        style={{ bottom: `calc(${Math.max(score, 2)}% + 4px)` }}
                      >
                        {Math.round(score)}
                      </span>
                    )}
                    <span
                      className="block w-full transition-opacity group-hover:brightness-125 group-focus-visible:ring-2 group-focus-visible:ring-white"
                      style={{
                        maxWidth: 24,
                        height: `${Math.max(score, 1.5)}%`,
                        // Outlook nights are a best case (no clouds counted yet): outlined, not filled.
                        background: outlook ? 'transparent' : selected ? CHART.highlight : CHART.bar,
                        border: outlook ? `2px solid ${selected ? CHART.highlight : CHART.bar}` : undefined,
                        borderBottom: 'none',
                        boxSizing: 'border-box',
                        borderRadius: '4px 4px 0 0',
                      }}
                    />
                  </button>
                );
              })}
            </div>

            {/* Reference line: worth going */}
            <div
              className="absolute left-0 right-0 pointer-events-none"
              style={{ bottom: `${WORTH_GOING_SCORE}%`, borderTop: `1.5px dashed ${CHART.reference}` }}
            >
              <span className="absolute right-0 -top-5 text-[11px] text-gray-400 bg-[#242C3C]/80 px-1 rounded">
                Worth going · {WORTH_GOING_SCORE}
              </span>
            </div>
          </div>

          {/* X axis */}
          <div className="flex mt-1.5">
            {nights.map((night, i) => {
              const d = parseNightDate(night.date);
              const show = i % labelEvery === 0;
              return (
                <div key={night.date} className="flex-1 text-center text-[11px] text-gray-400 tabular-nums" style={{ minWidth: 0 }}>
                  {show && (
                    <span className="whitespace-nowrap">
                      {labelEvery === 1
                        ? d.toLocaleDateString('en-US', { weekday: 'short' }).slice(0, 2) + ' ' + d.getDate()
                        : d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })}
                    </span>
                  )}
                </div>
              );
            })}
          </div>

          {/* Tooltip */}
          {tooltipNight && hovered != null && (
            <NightTooltip night={tooltipNight} tz={tz} position={(hovered + 0.5) / nights.length} />
          )}
        </div>
      )}
    </div>
  );
};

const NightTooltip: React.FC<{ night: StargazingRecommendation; tz: string; position: number }> = ({ night, tz, position }) => {
  const c = night.conditions;
  const left = `clamp(0px, calc(${position * 100}% - 110px), calc(100% - 220px))`;
  return (
    <div
      role="tooltip"
      className="absolute z-20 w-[220px] rounded-lg border border-white/15 bg-[#11182a] p-3 text-sm shadow-xl pointer-events-none"
      style={{ left, top: -8, transform: 'translateY(-100%)' }}
    >
      <div className="text-lg font-semibold text-white">
        {Math.round(c.night_score)}{' '}
        <span className="text-sm font-normal text-gray-300">
          {qualityLabel(c.night_score)}{c.weather_available ? '' : ' if clear'}
        </span>
      </div>
      <div className="text-gray-300">{formatNightDate(night.date, 'long')}</div>
      <div className="mt-2 space-y-0.5 text-gray-400">
        <div>
          {c.best_viewing_start ? `Best ${formatWindow(c.best_viewing_start, c.best_viewing_end)} ${tz}` : 'No good viewing window'}
        </div>
        <div>Moon {Math.round(c.moon_illumination)}% lit, {c.moon_free_dark_hours} of {c.dark_hours} dark hrs moon-free</div>
        <div>{c.weather ? `Clouds ${c.weather.cloud_cover}% overnight` : 'No weather forecast yet'}</div>
      </div>
    </div>
  );
};

const NightsTable: React.FC<{
  nights: StargazingRecommendation[]; tz: string; selectedDate: string | null; onSelect: (date: string) => void;
}> = ({ nights, tz, selectedDate, onSelect }) => (
  <div className="overflow-x-auto">
    <table className="w-full text-sm">
      <thead>
        <tr className="text-left text-gray-400 border-b border-white/10">
          <th className="py-2 pr-3 font-medium">Night</th>
          <th className="py-2 pr-3 font-medium text-right">Score</th>
          <th className="py-2 pr-3 font-medium">Best window ({tz})</th>
          <th className="py-2 pr-3 font-medium text-right">Moon</th>
          <th className="py-2 font-medium text-right">Clouds</th>
        </tr>
      </thead>
      <tbody>
        {nights.map(night => {
          const c = night.conditions;
          return (
            <tr
              key={night.date}
              className={`border-b border-white/5 ${night.date === selectedDate ? 'bg-white/10' : ''}`}
            >
              <td className="py-2 pr-3">
                <button onClick={() => onSelect(night.date)} className="text-left hover:text-cosmic-blue">
                  {formatNightDate(night.date)}
                </button>
              </td>
              <td className="py-2 pr-3 text-right tabular-nums">
                {Math.round(c.night_score)}{' '}
                <span className="text-gray-400">{qualityLabel(c.night_score)}{c.weather_available ? '' : ' if clear'}</span>
              </td>
              <td className="py-2 pr-3 text-gray-300">{formatWindow(c.best_viewing_start, c.best_viewing_end) || '—'}</td>
              <td className="py-2 pr-3 text-right tabular-nums text-gray-300">{Math.round(c.moon_illumination)}%</td>
              <td className="py-2 text-right tabular-nums text-gray-300">
                {c.weather ? `${c.weather.cloud_cover}%` : 'no forecast'}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  </div>
);
