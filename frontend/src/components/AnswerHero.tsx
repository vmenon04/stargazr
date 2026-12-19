import React from 'react';
import { CalendarClock, CloudOff, MapPin, MoonStar, Sparkles } from 'lucide-react';
import { StargazingRecommendation } from '../types';
import {
  WORTH_GOING_SCORE, byDate, formatNightDate, formatWindow, qualityClasses, qualityLabel, zoneNameOf,
} from '../format';

interface AnswerHeroProps {
  recommendations: StargazingRecommendation[];
  distanceMiles?: number | null;
  onSelectNight: (date: string) => void;
  loading?: boolean;
}

const QualityBadge: React.FC<{ score: number }> = ({ score }) => (
  <span className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm font-semibold ${qualityClasses(score)}`}>
    {qualityLabel(score)} · {Math.round(score)}
  </span>
);

/** Consecutive outlook nights with the moon mostly out of the way: the next dark-sky stretch. */
const darkStretch = (outlook: StargazingRecommendation[]): StargazingRecommendation[] => {
  const nights = byDate(outlook);
  let best: StargazingRecommendation[] = [];
  let current: StargazingRecommendation[] = [];
  for (const night of nights) {
    // Judged by the moon alone: a light-polluted site still has its darker nights.
    const c = night.conditions;
    if (c.dark_hours > 0 && c.moon_free_dark_hours >= 0.7 * c.dark_hours) {
      current.push(night);
      if (current.length > best.length) best = [...current];
    } else {
      current = [];
    }
  }
  return best;
};

export const AnswerHero: React.FC<AnswerHeroProps> = ({ recommendations, distanceMiles, onSelectNight, loading }) => {
  if (recommendations.length === 0) return null;

  const forecast = recommendations.filter(r => r.conditions.weather_available);
  const outlook = recommendations.filter(r => !r.conditions.weather_available);
  const ranked = [...forecast].sort((a, b) => b.conditions.night_score - a.conditions.night_score);
  const best = ranked[0];
  const goodNights = ranked.filter(r => Math.round(r.conditions.night_score) >= WORTH_GOING_SCORE);
  const zoneName = best ? zoneNameOf(best) : zoneNameOf(recommendations[0]);
  const tz = recommendations[0].conditions.timezone_abbreviation ?? '';

  const place = zoneName && (
    <span className="inline-flex items-center gap-1.5">
      <MapPin size={16} className="text-cosmic-blue" />
      {zoneName}
      {distanceMiles != null && <span className="text-gray-400">· {Math.round(distanceMiles)} mi away</span>}
    </span>
  );

  const stretch = darkStretch(outlook);
  const stretchText = stretch.length > 0 && (
    stretch.length === 1
      ? formatNightDate(stretch[0].date)
      : `${formatNightDate(stretch[0].date)} – ${formatNightDate(stretch[stretch.length - 1].date)}`
  );

  return (
    <section
      aria-live="polite"
      className={`glass-card p-6 sm:p-8 mb-6 transition-opacity ${loading ? 'opacity-50' : ''}`}
    >
      {best && goodNights.length > 0 ? (
        <>
          <div className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-star-yellow">
            <Sparkles size={16} />
            Best night in the next {forecast.length} nights
          </div>
          <div className="mt-3 flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
            <div>
              <h2 className="text-3xl sm:text-5xl font-bold leading-tight">
                {formatNightDate(best.date, 'long')}
              </h2>
              <p className="mt-2 text-xl sm:text-2xl text-gray-200">
                {formatWindow(best.conditions.best_viewing_start, best.conditions.best_viewing_end)}{' '}
                <span className="text-gray-400 text-lg">{tz}</span>
              </p>
              <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-gray-300">
                {place}
                <QualityBadge score={best.conditions.night_score} />
              </div>
            </div>
            <button
              onClick={() => onSelectNight(best.date)}
              className="self-start lg:self-auto rounded-lg bg-cosmic-blue px-5 py-3 font-semibold text-white hover:bg-cosmic-blue/80 transition-colors"
            >
              See hour by hour
            </button>
          </div>
          <p className="mt-4 max-w-3xl text-gray-300">{best.conditions.conditions_description}</p>
          {goodNights.length > 1 && (
            <p className="mt-3 text-sm text-gray-400">
              Also worth it:{' '}
              {byDate(goodNights.slice(1, 4)).map((night, i) => (
                <React.Fragment key={night.date}>
                  {i > 0 && ', '}
                  <button
                    onClick={() => onSelectNight(night.date)}
                    className="text-gray-200 underline decoration-white/30 underline-offset-4 hover:text-white"
                  >
                    {formatNightDate(night.date)}
                  </button>
                </React.Fragment>
              ))}
            </p>
          )}
        </>
      ) : (
        <>
          <div className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-gray-300">
            <CloudOff size={16} />
            {forecast.length > 0 ? `The next ${forecast.length} nights` : 'No weather forecast'}
          </div>
          <h2 className="mt-3 text-3xl sm:text-4xl font-bold leading-tight">
            {forecast.length > 0 ? 'No good stargazing nights coming up' : "The weather forecast isn't available right now"}
          </h2>
          {forecast.length > 0 && (
            <p className="mt-3 max-w-3xl text-gray-300">
              {cloudsOrMoon(forecast)}
              {place && <> The forecast is for {zoneName}.</>}
              {best && (
                <>
                  {' '}The least bad is{' '}
                  <button
                    onClick={() => onSelectNight(best.date)}
                    className="text-white underline decoration-white/30 underline-offset-4"
                  >
                    {formatNightDate(best.date, 'long')}
                  </button>{' '}
                  ({qualityLabel(best.conditions.night_score).toLowerCase()}, {Math.round(best.conditions.night_score)}).
                </>
              )}
            </p>
          )}
          {stretchText ? (
            <div className="mt-5 flex items-start gap-3 rounded-lg border border-white/15 bg-white/5 p-4">
              <MoonStar className="mt-0.5 shrink-0 text-star-yellow" size={20} />
              <div>
                <div className="font-semibold text-white">Darkest skies ahead: {stretchText}</div>
                <p className="text-sm text-gray-300">
                  The moon is out of the way on these nights. They're past the weather forecast, so check back
                  closer to the date to see if the skies will be clear.
                </p>
                <button
                  onClick={() => onSelectNight(stretch[0].date)}
                  className="mt-2 inline-flex items-center gap-1.5 text-sm text-cosmic-blue hover:text-white"
                >
                  <CalendarClock size={14} /> Look at {formatNightDate(stretch[0].date)}
                </button>
              </div>
            </div>
          ) : outlook.length === 0 && (
            <p className="mt-4 text-sm text-gray-400">
              Look further ahead with the nights selector below to find the next dark-moon stretch.
            </p>
          )}
        </>
      )}
    </section>
  );
};

/** Why the forecast nights are poor, in one sentence. */
const cloudsOrMoon = (forecast: StargazingRecommendation[]): string => {
  const cloudy = forecast.filter(r => (r.conditions.weather?.weather_score ?? 100) < 40).length;
  const moonlit = forecast.filter(r => r.conditions.moon_free_dark_hours < 2).length;
  const half = forecast.length / 2;
  if (cloudy >= half && moonlit >= half) return 'Cloudy weather and a bright moon spoil most of these nights.';
  if (cloudy >= half) return 'Clouds are forecast for most of these nights.';
  if (moonlit >= half) return 'A bright moon washes out the sky on most of these nights.';
  return 'Clouds and moonlight leave no long stretch of good viewing.';
};
