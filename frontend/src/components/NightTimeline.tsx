import React, { useState } from 'react';
import { HourlyCondition } from '../types';
import { CHART, formatIsoHour, formatWindow } from '../format';

interface NightTimelineProps {
  hourly: HourlyCondition[];
  bestStart: string | null;
  bestEnd: string | null;
  tz: string;
}

const PLOT_HEIGHT = 120;

/** Minutes after local noon, so a night's hours sort and compare across midnight. */
const minutesAfterNoon = (hhmm: string): number => {
  const [h, m] = hhmm.split(':').map(Number);
  return (h * 60 + m - 720 + 1440) % 1440;
};

const skyLabel = (sunAltitude: number): string => {
  if (sunAltitude <= -18) return 'Fully dark';
  if (sunAltitude <= -12) return 'Late twilight';
  return 'Twilight';
};

const moonLabel = (moonAltitude: number): string =>
  moonAltitude > 0 ? `Moon up, ${Math.round(moonAltitude)}° high` : 'Moon below the horizon';

/**
 * Three rows sharing one time axis: the hour's score (columns), whether the
 * moon is up, and cloud cover. Separate rows rather than a second y-axis.
 */
export const NightTimeline: React.FC<NightTimelineProps> = ({ hourly, bestStart, bestEnd, tz }) => {
  const [hovered, setHovered] = useState<number | null>(null);
  const [showTable, setShowTable] = useState(false);
  if (hourly.length === 0) return null;

  const hasClouds = hourly.some(h => h.cloud_cover != null);
  const windowStart = bestStart ? minutesAfterNoon(bestStart) : null;
  const windowEnd = bestEnd ? minutesAfterNoon(bestEnd) || 1440 : null;
  const inWindow = (h: HourlyCondition) => {
    if (windowStart == null || windowEnd == null) return false;
    const start = minutesAfterNoon(h.time.slice(11, 16));
    return start < windowEnd && start + 60 > windowStart;
  };
  const windowCols = hourly.map(inWindow);
  const firstWindow = windowCols.indexOf(true);
  const lastWindow = windowCols.lastIndexOf(true);
  const columns = hourly.length;
  const hoveredHour = hovered != null ? hourly[hovered] : null;

  return (
    <div>
      <div className="flex items-center justify-between mb-3 gap-2">
        <h4 className="text-sm font-semibold text-white">Hour by hour</h4>
        <button
          onClick={() => setShowTable(s => !s)}
          className="text-xs text-gray-300 hover:text-white underline decoration-white/30 underline-offset-4"
        >
          {showTable ? 'Show chart' : 'Show as table'}
        </button>
      </div>

      {showTable ? (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-gray-400 border-b border-white/10">
                <th className="py-2 pr-3 font-medium">Hour ({tz})</th>
                <th className="py-2 pr-3 font-medium text-right">Score</th>
                <th className="py-2 pr-3 font-medium">Sky</th>
                <th className="py-2 pr-3 font-medium">Moon</th>
                <th className="py-2 font-medium text-right">Clouds</th>
              </tr>
            </thead>
            <tbody>
              {hourly.map(h => (
                <tr key={h.time} className={`border-b border-white/5 ${inWindow(h) ? 'bg-white/5' : ''}`}>
                  <td className="py-1.5 pr-3">{formatIsoHour(h.time)}</td>
                  <td className="py-1.5 pr-3 text-right tabular-nums">{Math.round(h.score)}</td>
                  <td className="py-1.5 pr-3 text-gray-300">{h.sun_altitude < 0 ? skyLabel(h.sun_altitude) : 'Daylight'}</td>
                  <td className="py-1.5 pr-3 text-gray-300">{moonLabel(h.moon_altitude)}</td>
                  <td className="py-1.5 text-right tabular-nums text-gray-300">
                    {h.cloud_cover != null ? `${h.cloud_cover}%` : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="relative" onMouseLeave={() => setHovered(null)}>
          <div className="grid gap-x-3" style={{ gridTemplateColumns: '64px 1fr' }}>
            {/* Score row */}
            <div className="text-xs text-gray-400 self-end pb-1">Score</div>
            <div className="relative" style={{ height: PLOT_HEIGHT }}>
              {firstWindow !== -1 && (
                <div
                  className="absolute top-0 bottom-0 rounded-md bg-white/[0.06] border border-white/10"
                  style={{
                    left: `${(firstWindow / columns) * 100}%`,
                    width: `${((lastWindow - firstWindow + 1) / columns) * 100}%`,
                  }}
                >
                  <span className="absolute left-1.5 top-1 text-[11px] text-gray-300 whitespace-nowrap">
                    Best {formatWindow(bestStart, bestEnd)}
                  </span>
                </div>
              )}
              <div className="absolute left-0 right-0" style={{ bottom: '50%', borderTop: `1px solid ${CHART.grid}` }} />
              <div className="absolute left-0 right-0 bottom-0" style={{ borderTop: '1px solid rgba(255,255,255,0.25)' }} />
              <div className="absolute inset-0 flex items-end">
                {hourly.map((h, i) => (
                  <button
                    key={h.time}
                    type="button"
                    aria-label={`${formatIsoHour(h.time)}: score ${Math.round(h.score)}, ${skyLabel(h.sun_altitude).toLowerCase()}, ${moonLabel(h.moon_altitude).toLowerCase()}${h.cloud_cover != null ? `, ${h.cloud_cover}% cloud` : ''}`}
                    onMouseEnter={() => setHovered(i)}
                    onFocus={() => setHovered(i)}
                    onBlur={() => setHovered(null)}
                    className="relative h-full flex-1 flex items-end justify-center focus:outline-none group"
                    style={{ minWidth: 0, minHeight: 0, padding: '0 1px' }}
                  >
                    <span
                      className="block w-full group-hover:brightness-125 group-focus-visible:ring-2 group-focus-visible:ring-white"
                      style={{
                        maxWidth: 24,
                        height: `${Math.max(h.score, 1.5)}%`,
                        background: windowCols[i] ? CHART.highlight : CHART.bar,
                        borderRadius: '4px 4px 0 0',
                      }}
                    />
                  </button>
                ))}
              </div>
            </div>

            {/* Moon row */}
            <div className="text-xs text-gray-400 self-center mt-2">Moon up</div>
            <div className="flex mt-2 h-3">
              {hourly.map(h => (
                <div key={h.time} className="flex-1" style={{ padding: '0 1px' }}>
                  <div
                    className="h-full rounded-sm"
                    style={{
                      background: h.moon_altitude > 0 ? '#d1d5db' : 'transparent',
                      opacity: h.moon_altitude > 0 ? 0.35 + 0.65 * Math.min(1, h.moon_altitude / 40) : 1,
                    }}
                  />
                </div>
              ))}
            </div>

            {/* Cloud row */}
            <div className="text-xs text-gray-400 self-center mt-1.5">Clouds</div>
            <div className="flex mt-1.5 h-3">
              {hourly.map(h => (
                <div key={h.time} className="flex-1" style={{ padding: '0 1px' }}>
                  <div
                    className="h-full rounded-sm"
                    style={{
                      background: h.cloud_cover != null ? '#e5e7eb' : 'transparent',
                      opacity: h.cloud_cover != null ? Math.max(0.06, (h.cloud_cover / 100) * 0.85) : 1,
                    }}
                  />
                </div>
              ))}
            </div>

            {/* X axis */}
            <div />
            <div className="flex mt-1.5">
              {hourly.map((h, i) => (
                <div key={h.time} className="flex-1 text-center text-[11px] text-gray-400" style={{ minWidth: 0 }}>
                  {i % 2 === 0 && <span className="whitespace-nowrap">{formatIsoHour(h.time).replace(' ', '\u00a0')}</span>}
                </div>
              ))}
            </div>
          </div>

          <p className="mt-3 text-xs text-gray-400">
            Brighter moon cells mean the moon is higher. Brighter cloud cells mean more cloud
            {hasClouds ? '' : ' (no forecast for this night yet)'}. Times are {tz}.
          </p>

          {hoveredHour && hovered != null && (
            <div
              role="tooltip"
              className="absolute z-20 w-[200px] rounded-lg border border-white/15 bg-[#11182a] p-3 text-sm shadow-xl pointer-events-none"
              style={{
                left: `clamp(0px, calc(64px + 0.75rem + (100% - 64px - 0.75rem) * ${(hovered + 0.5) / columns} - 100px), calc(100% - 200px))`,
                top: -8,
                transform: 'translateY(-100%)',
              }}
            >
              <div className="text-lg font-semibold text-white">
                {Math.round(hoveredHour.score)} <span className="text-sm font-normal text-gray-300">at {formatIsoHour(hoveredHour.time)}</span>
              </div>
              <div className="mt-1 space-y-0.5 text-gray-400">
                <div>{skyLabel(hoveredHour.sun_altitude)}</div>
                <div>{moonLabel(hoveredHour.moon_altitude)}</div>
                <div>{hoveredHour.cloud_cover != null ? `${hoveredHour.cloud_cover}% cloud` : 'No cloud forecast yet'}</div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
