import { StargazingRecommendation } from './types';

/** "21:00" -> "9 PM", "21:30" -> "9:30 PM", "00:00" -> "midnight". */
export const formatTime = (hhmm: string | null | undefined): string => {
  if (!hhmm) return '';
  const [h, m] = hhmm.split(':').map(Number);
  if (h === 0 && m === 0) return 'midnight';
  if (h === 12 && m === 0) return 'noon';
  const hour12 = h % 12 === 0 ? 12 : h % 12;
  const suffix = h < 12 ? 'AM' : 'PM';
  return m === 0 ? `${hour12} ${suffix}` : `${hour12}:${String(m).padStart(2, '0')} ${suffix}`;
};

/** The hour label for an ISO time like "2026-12-31T21:00:00-05:00", read in the site's own zone. */
export const formatIsoHour = (iso: string): string => formatTime(iso.slice(11, 16));

/** Parse "2026-12-31" as a local calendar date (new Date("2026-12-31") is UTC midnight). */
export const parseNightDate = (date: string): Date => {
  const [year, month, day] = date.split('-').map(Number);
  return new Date(year, month - 1, day);
};

export const formatNightDate = (date: string, style: 'short' | 'long' = 'short'): string =>
  parseNightDate(date).toLocaleDateString('en-US', style === 'long'
    ? { weekday: 'long', month: 'long', day: 'numeric' }
    : { weekday: 'short', month: 'short', day: 'numeric' });

export const formatWindow = (start: string | null | undefined, end: string | null | undefined): string =>
  start && end ? `${formatTime(start)} – ${formatTime(end)}` : '';

/** A night worth making a trip for scores at least this much. */
export const WORTH_GOING_SCORE = 40;

export type Quality = 'Excellent' | 'Good' | 'Fair' | 'Poor' | 'Very poor';

export const qualityLabel = (rawScore: number): Quality => {
  const score = Math.round(rawScore); // match the rounded number shown beside it
  if (score >= 80) return 'Excellent';
  if (score >= 60) return 'Good';
  if (score >= 40) return 'Fair';
  if (score >= 20) return 'Poor';
  return 'Very poor';
};

/** Status styling for a quality label; always shown with the label text, never color alone. */
export const qualityClasses = (rawScore: number): string => {
  const score = Math.round(rawScore);
  if (score >= 60) return 'bg-green-500/15 text-green-300 border-green-400/30';
  if (score >= 40) return 'bg-yellow-500/15 text-yellow-200 border-yellow-400/30';
  return 'bg-red-500/15 text-red-300 border-red-400/30';
};

export const byDate = (recs: StargazingRecommendation[]): StargazingRecommendation[] =>
  [...recs].sort((a, b) => a.date.localeCompare(b.date));

/** The dark sky zone a recommendation was calculated for, if any. */
export const zoneNameOf = (rec: StargazingRecommendation): string | null => {
  const source = rec.conditions.bortle_scale_source ?? '';
  return source.startsWith('Dark Sky Zone: ') ? source.slice('Dark Sky Zone: '.length) : null;
};

/** Chart colors, validated against the card surface (#242C3C). */
export const CHART = {
  bar: '#3498DB', // the site's cosmic blue
  highlight: '#C29416', // a deeper star gold that sits in the dark-mode lightness band
  grid: 'rgba(255,255,255,0.10)',
  reference: '#9ca3af',
};
