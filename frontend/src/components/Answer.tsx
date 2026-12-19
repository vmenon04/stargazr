import React from 'react';
import { AstronomicalConditions, DarkSkyZone } from '../types';
import { calendarUrl, dateLong, qualityWord, windowText } from '../format';

interface AnswerProps {
  lead: string;
  date: string;
  place: DarkSkyZone;
  conditions: AstronomicalConditions;
  onHourByHour: () => void;
}

const browserZone = Intl.DateTimeFormat().resolvedOptions().timeZone;

/** Short versions of the backend's notes; the long sentences don't fit this page. */
const shortNote = (note: string): string | null => {
  if (note.startsWith('Beyond the')) return 'Weather not forecast yet';
  if (note.startsWith('Weather forecast unavailable')) return 'Weather forecast unavailable right now';
  if (note.startsWith('Part of this night')) return 'Part of tonight has already passed';
  return null;
};

export const Answer: React.FC<AnswerProps> = ({ lead, date, place, conditions: c, onHourByHour }) => {
  const score = Math.round(c.night_score);
  const detail = [
    `A ${qualityWord(score)} night, ${score} out of 100.`,
    c.weather_available && c.weather ? `${c.weather.cloud_cover}% cloud overnight.` : '',
    `The moon is ${Math.round(c.moon_illumination)}% lit.`,
  ].filter(Boolean).join(' ');
  const notes = c.notes.map(shortNote).filter((n): n is string => !!n);
  const calendar = calendarUrl(date, c, place);
  // Only name the time zone when it isn't the reader's own.
  const zone = c.timezone !== browserZone && c.timezone_abbreviation ? ` ${c.timezone_abbreviation}` : '';

  return (
    <section aria-labelledby="answer-date">
      <p className="muted" style={{ margin: 0, fontSize: 15 }}>{lead}</p>
      <h1 id="answer-date" style={{
        margin: '16px 0 0', fontSize: 'clamp(36px, 9cqi, 56px)', fontWeight: 500, letterSpacing: '-0.03em', lineHeight: 1.05,
      }}>
        {dateLong(date)}
      </h1>
      <p style={{ margin: '12px 0 0', fontSize: 'clamp(21px, 5cqi, 28px)', letterSpacing: '-0.01em', lineHeight: 1.3 }}>
        {windowText(c)}{c.best_viewing_start ? zone : ''}
        <br />
        at {place.name}, {Math.round(place.distance_miles)} mi away
      </p>
      <p className="muted" style={{ margin: '28px 0 0', maxWidth: 560, fontSize: 16, lineHeight: 1.6 }}>{detail}</p>
      {notes.map((note) => (
        <p key={note} className="muted" style={{ margin: '12px 0 0', fontSize: 14 }}>{note}</p>
      ))}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0 28px', marginTop: 12, fontSize: 16 }}>
        <button type="button" className="link" onClick={onHourByHour}>Hour by hour</button>
        {calendar && <a className="link" href={calendar} target="_blank" rel="noopener noreferrer">Add to calendar</a>}
      </div>
    </section>
  );
};
