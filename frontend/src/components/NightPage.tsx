import React, { useEffect, useRef } from 'react';
import { AstronomicalConditions, DarkSkyZone } from '../types';
import { dateLong, directionsUrl, formatIsoHour, formatTime, qualityWord, skyWords, windowText } from '../format';

interface NightPageProps {
  date: string;
  place: DarkSkyZone;
  conditions: AstronomicalConditions;
  onBack: () => void;
}

/** Minutes after local noon, so a night from evening to morning sorts in order. */
const sinceNoon = (hhmm: string) => {
  const [h, m] = hhmm.split(':').map(Number);
  return (h * 60 + m - 720 + 1440) % 1440;
};

const Fact: React.FC<{ term: string; children: React.ReactNode }> = ({ term, children }) => (
  <>
    <dt className="muted">{term}</dt>
    <dd style={{ margin: 0 }}>{children}</dd>
  </>
);

export const NightPage: React.FC<NightPageProps> = ({ date, place, conditions: c, onBack }) => {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => { heading.current?.focus(); }, []);

  const start = c.best_viewing_start ? sinceNoon(c.best_viewing_start) : null;
  const end = c.best_viewing_end ? sinceNoon(c.best_viewing_end) : null;
  const hours = c.hourly.map((h, i) => {
    const t = sinceNoon(h.time.slice(11, 16));
    const inWindow = start !== null && end !== null && t >= start && t <= end;
    const moonUp = h.moon_altitude > 0;
    const rises = moonUp && i > 0 && c.hourly[i - 1].moon_altitude <= 0;
    return { ...h, label: formatIsoHour(h.time), inWindow, moonUp, rises };
  });
  const score = Math.round(c.night_score);
  const w = c.weather;
  const darkLine = c.darkness_start && c.darkness_end
    ? `${formatTime(c.darkness_start)} to ${formatTime(c.darkness_end)}, ${c.dark_hours} hours, ${c.moon_free_dark_hours} of them without the moon`
    : 'It never gets fully dark';
  const moonEvents = [
    c.moon_rise_time ? `rises ${formatTime(c.moon_rise_time)}` : '',
    c.moon_set_time ? `sets ${formatTime(c.moon_set_time)}` : '',
  ].filter(Boolean).join(', ');

  return (
    <div>
      <button type="button" className="quiet-button" onClick={onBack} style={{ fontSize: 15 }}>← All nights</button>

      <h1 ref={heading} tabIndex={-1} style={{
        margin: 'clamp(40px, 9cqi, 80px) 0 0', fontSize: 'clamp(32px, 7cqi, 44px)', fontWeight: 500,
        letterSpacing: '-0.03em', lineHeight: 1.1, outline: 'none',
      }}>
        {dateLong(date)}
      </h1>
      <p className="muted" style={{ margin: '10px 0 0', fontSize: 18 }}>
        {place.name}, {Math.round(place.distance_miles)} mi away
      </p>

      <section aria-labelledby="hours-title" style={{ marginTop: 72 }}>
        <div className="muted" style={{ display: 'flex', justifyContent: 'space-between', gap: 16, fontSize: 13, marginBottom: 20 }}>
          <span id="hours-title">Viewing score, sunset to sunrise</span>
          <span>White: best window</span>
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: '32px minmax(0, 1fr)', columnGap: 8 }}>
          <div className="muted" aria-hidden="true" style={{ position: 'relative', height: 100, fontSize: 11, fontVariantNumeric: 'tabular-nums' }}>
            <span style={{ position: 'absolute', right: 0, top: -7 }}>100</span>
            <span style={{ position: 'absolute', right: 0, top: 43 }}>50</span>
            <span style={{ position: 'absolute', right: 0, bottom: -7 }}>0</span>
          </div>
          <div role="img" aria-label={`Viewing score by hour. Best from ${windowText(c)}.`}
            style={{ position: 'relative', height: 100, display: 'flex', alignItems: 'flex-end', borderBottom: '1px solid var(--rule)' }}>
            <div style={{ position: 'absolute', left: 0, right: 0, top: 0, borderTop: '1px dotted var(--rule)' }} />
            <div style={{ position: 'absolute', left: 0, right: 0, top: 50, borderTop: '1px dotted var(--rule)' }} />
            {hours.map((h) => (
              <div key={h.time} title={`${h.label}: ${Math.round(h.score)}`}
                style={{ flex: 1, minWidth: 0, height: '100%', display: 'flex', alignItems: 'flex-end', justifyContent: 'center' }}>
                <span style={{
                  display: 'block', width: 0, height: Math.max(4, h.score),
                  borderLeft: `3px solid ${h.inWindow ? 'var(--fg)' : 'var(--dim)'}`,
                }} />
              </div>
            ))}
          </div>

          <div />
          <div aria-hidden="true" style={{ display: 'flex', alignItems: 'center', height: 14, marginTop: 16 }}>
            {hours.map((h) => (
              <div key={h.time} style={{ flex: 1, minWidth: 0, display: 'flex', alignItems: 'center', height: 14 }}>
                {h.rises && (
                  <svg width="12" height="12" viewBox="0 0 24 24" style={{ flex: 'none', marginLeft: 'calc(50% - 10px)', marginRight: 6 }}>
                    <path d="M20 14.5A8.5 8.5 0 019.5 4a8.5 8.5 0 1010.5 10.5z" fill="var(--muted)" />
                  </svg>
                )}
                <div style={{ flex: 1, height: 1, background: h.moonUp ? 'var(--muted)' : 'transparent' }} />
              </div>
            ))}
          </div>

          <div />
          <div className="muted" aria-hidden="true" style={{ display: 'flex', marginTop: 10, fontSize: 12 }}>
            {hours.map((h, i) => (
              <span key={h.time} style={{ flex: 1, minWidth: 0, whiteSpace: 'nowrap', textAlign: 'center' }}>
                {i % 3 === 0 ? h.label : ''}
              </span>
            ))}
          </div>
        </div>
      </section>

      <dl style={{
        margin: '72px 0 0', display: 'grid', gridTemplateColumns: 'max-content minmax(0, 1fr)',
        columnGap: 32, rowGap: 16, fontSize: 16, lineHeight: 1.5,
      }}>
        <Fact term="Best">
          {c.best_viewing_start ? `${windowText(c)} ${c.timezone_abbreviation}, ` : ''}a {qualityWord(score)} night, {score} out of 100
        </Fact>
        <Fact term="Sun">Sets {formatTime(c.sunset_time)}, rises {formatTime(c.sunrise_time)}</Fact>
        <Fact term="Dark">{darkLine}</Fact>
        <Fact term="Moon">{c.moon_phase}, {Math.round(c.moon_illumination)}% lit{moonEvents ? `, ${moonEvents}` : ''}</Fact>
        {w ? (
          <>
            <Fact term="Sky">{w.condition_description}, {w.cloud_cover}% cloud, {w.visibility_miles} mi visibility</Fact>
            <Fact term="Air">
              {Math.round(w.temperature_f)}°F, {w.humidity}% humidity, wind {Math.round(w.wind_speed_mph)} mph {w.wind_direction}, {w.precipitation_chance}% chance of rain
            </Fact>
          </>
        ) : (
          <Fact term="Sky">Weather not forecast yet</Fact>
        )}
      </dl>

      <section aria-labelledby="about-title" style={{ marginTop: 72, paddingTop: 32, borderTop: '1px solid var(--line)' }}>
        <p className="muted" style={{ margin: 0, fontSize: 13 }}>About the place</p>
        <h2 id="about-title" style={{ margin: '12px 0 0', fontSize: 24, fontWeight: 500, letterSpacing: '-0.01em' }}>{place.name}</h2>
        <p style={{ margin: '6px 0 0', fontSize: 15 }}>
          {place.designation_type} · Bortle {place.bortle_scale}, {skyWords(place.bortle_scale)}
        </p>
        <p className="muted" style={{ margin: '16px 0 0', maxWidth: 600, fontSize: 15, lineHeight: 1.65 }}>{place.description}</p>
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '8px 24px', marginTop: 8, fontSize: 15 }}>
          <a className="link" href={directionsUrl(place)} target="_blank" rel="noopener noreferrer">Directions</a>
          <span className="muted" style={{ fontVariantNumeric: 'tabular-nums' }}>
            {Math.abs(place.latitude).toFixed(4)}° {place.latitude >= 0 ? 'N' : 'S'}, {Math.abs(place.longitude).toFixed(4)}° {place.longitude >= 0 ? 'E' : 'W'}
          </span>
        </div>
      </section>
    </div>
  );
};
