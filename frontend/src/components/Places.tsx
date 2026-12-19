import React, { useEffect, useState } from 'react';
import { AstronomicalConditions, DarkSkyZone } from '../types';
import { dateShort, directionsUrl, skyWords } from '../format';

interface PlacesProps {
  date: string;
  places: DarkSkyZone[];
  conditions: (AstronomicalConditions | null)[];
  bestPlace: number | null;
  onHourByHour: (place: number) => void;
}

/** The nearby places ranked for one night. Each opens to say what the place is. */
export const Places: React.FC<PlacesProps> = ({ date, places, conditions, bestPlace, onHourByHour }) => {
  const [open, setOpen] = useState<number | null>(bestPlace);
  const [full, setFull] = useState(false);
  useEffect(() => { setOpen(bestPlace); setFull(false); }, [date, bestPlace]);

  const rows = places
    .map((place, i) => ({ place, i, score: conditions[i] ? Math.round(conditions[i]!.night_score) : null }))
    .sort((a, b) => (b.score ?? -1) - (a.score ?? -1));

  return (
    <section aria-labelledby="places-title" style={{ marginTop: 88 }}>
      <p id="places-title" className="muted" style={{ margin: '0 0 16px', fontSize: 13 }}>Where to go {dateShort(date)}</p>
      {rows.map(({ place, i, score }) => {
        const isOpen = open === i;
        const color = i === bestPlace ? 'var(--fg)' : 'var(--muted)';
        const panelId = `place-${i}`;
        return (
          <div key={place.name} style={{ borderTop: '1px solid var(--line)' }}>
            <button
              type="button"
              aria-expanded={isOpen}
              aria-controls={panelId}
              onClick={() => { setOpen(isOpen ? null : i); setFull(false); }}
              style={{
                width: '100%', display: 'flex', alignItems: 'baseline', gap: 16, minHeight: 52, padding: '14px 0',
                background: 'none', border: 0, textAlign: 'left', cursor: 'pointer', fontSize: 16, color,
              }}
            >
              <span style={{ flex: 1, minWidth: 0 }}>{place.name}</span>
              <span className="muted" style={{ fontSize: 14 }}>{Math.round(place.distance_miles)} mi</span>
              <span style={{ width: 36, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>{score ?? '–'}</span>
            </button>
            {isOpen && (
              <div id={panelId} style={{ padding: '0 52px 24px 0' }}>
                <p style={{ margin: 0, fontSize: 14 }}>
                  {place.designation_type} · Bortle {place.bortle_scale}, {skyWords(place.bortle_scale)}
                </p>
                <p className={`muted${full ? '' : ' clamp-3'}`} style={{ margin: '10px 0 0', fontSize: 14, lineHeight: 1.6 }}>
                  {place.description}
                </p>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0 24px', marginTop: 4, fontSize: 14 }}>
                  {place.description.length > 260 && (
                    <button type="button" className="link" onClick={() => setFull(!full)}>{full ? 'Less' : 'More'}</button>
                  )}
                  {conditions[i] && (
                    <button type="button" className="link" onClick={() => onHourByHour(i)}>Hour by hour</button>
                  )}
                  <a className="link" href={directionsUrl(place)} target="_blank" rel="noopener noreferrer">Directions</a>
                </div>
              </div>
            )}
          </div>
        );
      })}
    </section>
  );
};
