import React from 'react';
import { Cloud, MapPin, Moon, Sunset } from 'lucide-react';
import { StargazingRecommendation } from '../types';
import { formatNightDate, formatTime, formatWindow, qualityClasses, qualityLabel, zoneNameOf } from '../format';
import { NightTimeline } from './NightTimeline';

const MOON_ICONS: Record<string, string> = {
  'new moon': '🌑',
  'waxing crescent': '🌒',
  'first quarter': '🌓',
  'waxing gibbous': '🌔',
  'full moon': '🌕',
  'waning gibbous': '🌖',
  'last quarter': '🌗',
  'waning crescent': '🌘',
};

const Fact: React.FC<{ icon: React.ReactNode; label: string; children: React.ReactNode }> = ({ icon, label, children }) => (
  <div className="rounded-lg border border-white/10 bg-white/5 p-3">
    <div className="flex items-center gap-1.5 text-xs text-gray-400">
      {icon}
      {label}
    </div>
    <div className="mt-1 text-sm text-gray-100 space-y-0.5">{children}</div>
  </div>
);

export const NightDetail: React.FC<{ night: StargazingRecommendation }> = ({ night }) => {
  const c = night.conditions;
  const tz = c.timezone_abbreviation ?? '';
  const zoneName = zoneNameOf(night);
  const notes = c.notes ?? [];
  const w = c.weather;

  return (
    <article className="glass-card p-5 sm:p-6">
      <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-3">
        <div>
          <h3 className="text-2xl font-bold text-white">{formatNightDate(night.date, 'long')}</h3>
          <p className="mt-1 text-gray-300">
            {c.best_viewing_start
              ? <>Best {formatWindow(c.best_viewing_start, c.best_viewing_end)} <span className="text-gray-400">{tz}</span></>
              : 'No good viewing window'}
          </p>
          {zoneName && (
            <p className="mt-1 flex items-center gap-1.5 text-sm text-gray-400">
              <MapPin size={14} className="text-cosmic-blue" /> {zoneName} · Bortle {c.bortle_scale}
            </p>
          )}
        </div>
        <span className={`self-start rounded-full border px-3 py-1 text-sm font-semibold ${qualityClasses(c.night_score)}`}>
          {qualityLabel(c.night_score)}{c.weather_available ? '' : ' if clear'} · {Math.round(c.night_score)}
        </span>
      </div>

      <p className="mt-4 text-gray-300">{c.conditions_description}</p>
      {notes.map(note => (
        <p key={note} className="mt-2 text-sm text-orange-200">
          ⚠️ {note}
        </p>
      ))}

      <div className="mt-5 grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Fact icon={<Sunset size={14} />} label="Darkness">
          {c.darkness_start && c.darkness_end ? (
            <div>Fully dark {formatTime(c.darkness_start)} – {formatTime(c.darkness_end)}</div>
          ) : (
            <div>Never fully dark</div>
          )}
          <div className="text-gray-400">Sunset {formatTime(c.sunset_time) || '—'}</div>
        </Fact>
        <Fact icon={<Moon size={14} />} label="Moon">
          <div>
            <span aria-hidden="true">{MOON_ICONS[c.moon_phase.toLowerCase()] ?? '🌙'}</span>{' '}
            {c.moon_phase}, {Math.round(c.moon_illumination)}% lit
          </div>
          <div className="text-gray-400">
            {[c.moon_rise_time && `Rises ${formatTime(c.moon_rise_time)}`, c.moon_set_time && `sets ${formatTime(c.moon_set_time)}`]
              .filter(Boolean).join(', ') || 'No rise or set tonight'}
          </div>
        </Fact>
        <Fact icon={<Moon size={14} />} label="Moon-free darkness">
          <div>{c.moon_free_dark_hours} of {c.dark_hours} hours</div>
          <div className="text-gray-400">{c.good_hours} hours of good viewing</div>
        </Fact>
        <Fact icon={<Cloud size={14} />} label="Weather overnight">
          {w ? (
            <>
              <div>{w.condition_description}, {w.cloud_cover}% cloud</div>
              <div className="text-gray-400">
                {Math.round(w.temperature_f)}°F · wind {w.wind_speed_mph} mph
                {w.precipitation_chance > 0 && ` · ${w.precipitation_chance}% rain`}
              </div>
            </>
          ) : (
            <div className="text-gray-400">No forecast yet</div>
          )}
        </Fact>
      </div>

      <div className="mt-6 border-t border-white/10 pt-5">
        <NightTimeline hourly={c.hourly ?? []} bestStart={c.best_viewing_start} bestEnd={c.best_viewing_end} tz={tz} />
      </div>
    </article>
  );
};
