import { AstronomicalConditions, DarkSkyZone } from './types';

/** "21:00" -> "9 pm", "21:30" -> "9:30 pm", "00:00" -> "midnight". Times are the site's local time. */
export const formatTime = (hhmm: string | null | undefined): string => {
  if (!hhmm) return '';
  const [h, m] = hhmm.split(':').map(Number);
  if (h === 0 && m === 0) return 'midnight';
  if (h === 12 && m === 0) return 'noon';
  const hour12 = h % 12 === 0 ? 12 : h % 12;
  const suffix = h < 12 ? 'am' : 'pm';
  return m === 0 ? `${hour12} ${suffix}` : `${hour12}:${String(m).padStart(2, '0')} ${suffix}`;
};

/** The hour label for an ISO time like "2026-12-31T21:00:00-05:00", read in the site's own zone. */
export const formatIsoHour = (iso: string): string => formatTime(iso.slice(11, 16));

/** Parse "2026-12-31" as a calendar date (new Date("2026-12-31") is UTC midnight). */
export const parseNightDate = (date: string): Date => {
  const [year, month, day] = date.split('-').map(Number);
  return new Date(year, month - 1, day);
};

const fmt = (date: string, options: Intl.DateTimeFormatOptions) =>
  parseNightDate(date).toLocaleDateString('en-US', options);

/** "Wednesday, December 30" */
export const dateLong = (date: string) => fmt(date, { weekday: 'long', month: 'long', day: 'numeric' });
/** "Wed, Dec 30" */
export const dateShort = (date: string) => fmt(date, { weekday: 'short', month: 'short', day: 'numeric' });
/** "Dec 30" */
export const dateTick = (date: string) => fmt(date, { month: 'short', day: 'numeric' });

export const windowText = (c: AstronomicalConditions): string =>
  c.best_viewing_start && c.best_viewing_end
    ? `${formatTime(c.best_viewing_start)} to ${formatTime(c.best_viewing_end)}`
    : 'No good stretch of dark sky';

/** A night worth making a trip for scores at least this much. */
export const WORTH_GOING_SCORE = 40;

export const qualityWord = (rawScore: number): string => {
  const score = Math.round(rawScore); // match the rounded number shown beside it
  if (score >= 80) return 'excellent';
  if (score >= 60) return 'good';
  if (score >= 40) return 'fair';
  if (score >= 20) return 'poor';
  return 'very poor';
};

const SKY_WORDS: Record<number, string> = {
  1: 'a truly dark sky',
  2: 'a truly dark sky',
  3: 'a rural sky',
  4: 'a rural to suburban sky',
  5: 'a suburban sky',
  6: 'a bright suburban sky',
  7: 'a suburban to city sky',
  8: 'a city sky',
  9: 'an inner-city sky',
};
export const skyWords = (bortle: number) => SKY_WORDS[bortle] ?? `Bortle ${bortle}`;

export const directionsUrl = (place: DarkSkyZone) =>
  `https://www.google.com/maps/dir/?api=1&destination=${place.latitude},${place.longitude}`;

const pad = (n: number) => String(n).padStart(2, '0');

/** "20261230T183000": the night's date, rolled to the next day for times after midnight. */
const calendarStamp = (night: string, hhmm: string, nextDay: boolean) => {
  const d = parseNightDate(night);
  if (nextDay) d.setDate(d.getDate() + 1);
  return `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}T${hhmm.replace(':', '')}00`;
};

/** Rough driving time at an average 55 mph, in minutes, rounded to a quarter hour. */
export const roughDriveMinutes = (miles: number) => Math.round((miles / 55) * 4) * 15;

/** A Google Calendar event for the best window, with a rough leave-by time and directions. */
export const calendarUrl = (night: string, c: AstronomicalConditions, place: DarkSkyZone): string | null => {
  const start = c.best_viewing_start, end = c.best_viewing_end;
  if (!start || !end) return null;
  // Times before noon belong to the next morning.
  const startsNext = start < '12:00';
  const endsNext = startsNext || end <= start;
  const [h, m] = start.split(':').map(Number);
  const leaveMin = (((h * 60 + m - roughDriveMinutes(place.distance_miles)) % 1440) + 1440) % 1440;
  const leave = formatTime(`${pad(Math.floor(leaveMin / 60))}:${pad(leaveMin % 60)}`);
  const details = [
    `Leave by about ${leave} (${Math.round(place.distance_miles)} mi).`,
    c.conditions_description,
    `Directions: ${directionsUrl(place)}`,
  ].join('\n');
  const params = new URLSearchParams({
    action: 'TEMPLATE',
    text: `Stargazing at ${place.name}`,
    dates: `${calendarStamp(night, start, startsNext)}/${calendarStamp(night, end, endsNext)}`,
    ctz: c.timezone,
    location: `${place.latitude},${place.longitude}`,
    details,
  });
  return `https://calendar.google.com/calendar/render?${params.toString()}`;
};
