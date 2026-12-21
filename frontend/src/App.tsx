import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Analytics } from '@vercel/analytics/react';
import { SpeedInsights } from '@vercel/speed-insights/react';
import { Header } from './components/Header';
import { Answer } from './components/Answer';
import { NightsStrip } from './components/NightsStrip';
import { Places } from './components/Places';
import { NightPage } from './components/NightPage';
import { getCurrentPosition, getOutlook, nameOfPlace, searchPlace } from './api';
import { Location, Outlook } from './types';
import { approximatePhase } from './moon';
import { TonightMoon } from './components/Moon';

const PLACE_KEY = 'stargazr.place';
const NIGHT_KEY = 'stargazr.night-mode';

/** The hour-by-hour page for one night at one place; kept in history so Back works. */
interface NightView {
  date: string;
  place: number;
}

const savedPlace = (): Location | null => {
  try {
    const saved = JSON.parse(localStorage.getItem(PLACE_KEY) || 'null');
    return saved && typeof saved.latitude === 'number' && typeof saved.longitude === 'number' ? saved : null;
  } catch {
    return null;
  }
};

function App() {
  const [place, setPlace] = useState<Location | null>(savedPlace);
  const [outlook, setOutlook] = useState<Outlook | null>(null);
  const [loading, setLoading] = useState(false);
  const [finding, setFinding] = useState(false);
  const [error, setError] = useState('');
  const [picked, setPicked] = useState<string | null>(null);
  const [view, setView] = useState<NightView | null>(null);
  const [nightMode, setNightMode] = useState(() => localStorage.getItem(NIGHT_KEY) === 'on');

  useEffect(() => {
    document.documentElement.classList.toggle('night-mode', nightMode);
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', '#000000');
    localStorage.setItem(NIGHT_KEY, nightMode ? 'on' : 'off');
  }, [nightMode]);

  useEffect(() => {
    if (!place) return;
    localStorage.setItem(PLACE_KEY, JSON.stringify(place));
    const controller = new AbortController();
    setLoading(true);
    setError('');
    setPicked(null);
    setView(null);
    getOutlook(place, controller.signal)
      .then(setOutlook)
      .catch((e: Error) => {
        if (e.name !== 'AbortError') { setOutlook(null); setError(e.message); }
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [place]);

  // Back and forward move between the nights list and an hour-by-hour page.
  useEffect(() => {
    const onPop = (e: PopStateEvent) => setView((e.state as { night?: NightView } | null)?.night ?? null);
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  const openNight = useCallback((night: NightView) => {
    window.history.pushState({ night }, '');
    setView(night);
    window.scrollTo(0, 0);
  }, []);

  const closeNight = useCallback(() => {
    if ((window.history.state as { night?: NightView } | null)?.night) window.history.back();
    else setView(null);
  }, []);

  const search = async (query: string) => {
    setFinding(true);
    setError('');
    try {
      const found = await searchPlace(query);
      if (found) setPlace(found);
      else setError(`Couldn’t find “${query}”.`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setFinding(false);
    }
  };

  const locate = async () => {
    setFinding(true);
    setError('');
    try {
      const { latitude, longitude } = await getCurrentPosition();
      const name = (await nameOfPlace(latitude, longitude)) || 'My location';
      setPlace({ latitude, longitude, name });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setFinding(false);
    }
  };

  // The best night is chosen among nights with a weather forecast: a night past the forecast
  // is scored as if clear, so it can't be compared fairly.
  const forecastNights = useMemo(() => outlook?.nights.filter((n) => n.weather_available) ?? [], [outlook]);
  const best = useMemo(() => {
    const pool = forecastNights.length ? forecastNights : outlook?.nights ?? [];
    const scoreOf = (n: Outlook['nights'][number]) => (n.best_place !== null ? n.places[n.best_place]?.night_score ?? 0 : 0);
    return pool.reduce<Outlook['nights'][number] | null>((top, n) => (!top || scoreOf(n) > scoreOf(top) ? n : top), null);
  }, [outlook, forecastNights]);
  const night = outlook?.nights.find((n) => n.date === picked) ?? best;
  const bestIndex = night?.best_place ?? null;

  // Tonight's moon from the forecast once it arrives, from the date until then.
  const tonight: TonightMoon = useMemo(() => {
    const guess = approximatePhase();
    const c = outlook?.nights[0]?.places.find((p) => p);
    if (!c) return guess;
    const waning = /Waning|Last/.test(c.moon_phase) || (/New|Full/.test(c.moon_phase) && guess.waning);
    return { name: c.moon_phase, lit: c.moon_illumination / 100, waning };
  }, [outlook]);

  const placeName = place?.name || 'My location';
  let body: React.ReactNode;

  if (!place) {
    body = (
      <section style={{ marginTop: 'clamp(64px, 16cqi, 120px)' }}>
        <h1 style={{ margin: 0, fontSize: 'clamp(32px, 8cqi, 48px)', fontWeight: 500, letterSpacing: '-0.03em', lineHeight: 1.1 }}>
          When and where to see the stars
        </h1>
        <p className="muted" style={{ margin: '16px 0 0', fontSize: 17, lineHeight: 1.6, maxWidth: 520 }}>
          Search a place above, or{' '}
          <button type="button" className="link" style={{ minHeight: 0, display: 'inline' }} onClick={locate} disabled={finding}>
            use your location
          </button>
          , to find the darkest clear night in the next month.
        </p>
      </section>
    );
  } else if (loading && !outlook) {
    body = <p className="muted loading" style={{ marginTop: 'clamp(64px, 16cqi, 120px)', fontSize: 17 }}>Reading the sky…</p>;
  } else if (!outlook || !night || bestIndex === null || !night.places[bestIndex]) {
    body = <p className="muted" style={{ marginTop: 'clamp(64px, 16cqi, 120px)', fontSize: 17 }}>{error || 'No forecast for this place.'}</p>;
  } else if (view && outlook.nights.some((n) => n.date === view.date) && outlook.places[view.place]) {
    const viewNight = outlook.nights.find((n) => n.date === view.date)!;
    const conditions = viewNight.places[view.place];
    body = conditions
      ? <NightPage date={view.date} place={outlook.places[view.place]} conditions={conditions} onBack={closeNight} />
      : null;
  } else {
    const lead = picked && picked !== best?.date
      ? 'You picked'
      : `The best night in the next ${forecastNights.length || outlook.nights.length} nights`;
    body = (
      <div className={loading ? 'loading' : undefined} style={{ marginTop: 'clamp(56px, 14cqi, 104px)' }}>
        <Answer
          lead={lead}
          date={night.date}
          place={outlook.places[bestIndex]}
          conditions={night.places[bestIndex]!}
          onHourByHour={() => openNight({ date: night.date, place: bestIndex })}
        />
        <NightsStrip outlook={outlook} selected={night.date} onPick={(d) => setPicked(d === best?.date ? null : d)} />
        <Places
          date={night.date}
          places={outlook.places}
          conditions={night.places}
          bestPlace={bestIndex}
          onHourByHour={(i) => openNight({ date: night.date, place: i })}
        />
      </div>
    );
  }

  return (
    <div className="page">
      <main className="column">
        <Header
          placeName={place ? placeName : ''}
          home={outlook?.home ?? null}
          moon={tonight}
          southern={(place?.latitude ?? 1) < 0}
          busy={finding}
          nightMode={nightMode}
          onSearch={search}
          onLocate={locate}
          onToggleNight={() => setNightMode(!nightMode)}
        />
        {error && outlook && <p role="alert" className="muted" style={{ margin: '16px 0 0', fontSize: 14 }}>{error}</p>}
        {error && !place && <p role="alert" className="muted" style={{ margin: '16px 0 0', fontSize: 14 }}>{error}</p>}
        {body}
      </main>
      <footer className="column muted" style={{ paddingTop: 0, paddingBottom: 48, display: 'flex', gap: 24, fontSize: 13 }}>
        <a className="link" style={{ color: 'inherit' }} href="https://github.com/vmenon04/stargazr" target="_blank" rel="noopener noreferrer">Source</a>
        <a className="link" style={{ color: 'inherit' }} href="https://buymeacoffee.com/vmenon" target="_blank" rel="noopener noreferrer">Buy me a coffee</a>
      </footer>
      <Analytics />
      <SpeedInsights />
    </div>
  );
}

export default App;
