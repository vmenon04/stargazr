export interface Location {
  latitude: number;
  longitude: number;
  name?: string;
}

export interface WeatherConditions {
  temperature_f: number;
  temperature_c: number;
  humidity: number;
  cloud_cover: number;
  visibility_miles: number;
  wind_speed_mph: number;
  wind_direction: string;
  condition: string;
  condition_description: string;
  weather_score: number;
  precipitation_chance: number;
}

export interface DarkSkyZone {
  name: string;
  latitude: number;
  longitude: number;
  bortle_scale: number;
  designation_type: string;
  distance_miles: number;
  description: string;
}

export interface AstronomicalConditions {
  moon_phase: string;
  moon_illumination: number;
  moon_rise_time?: string | null;
  moon_set_time?: string | null;
  // Times are HH:MM in the observing site's local time zone.
  best_viewing_start: string | null; // null when no stretch of the night is good
  best_viewing_end: string | null;
  visibility_score: number; // darkness and moon only
  night_score: number; // darkness, moon, weather and light pollution combined
  conditions_description: string;
  bortle_scale?: number;
  bortle_scale_estimated?: boolean;
  bortle_scale_source?: string;
  timezone: string;
  timezone_abbreviation: string;
  sunset_time: string | null;
  sunrise_time: string | null;
  darkness_start: string | null;
  darkness_end: string | null;
  dark_hours: number;
  moon_free_dark_hours: number;
  good_hours: number;
  weather_available: boolean;
  notes: string[];
  hourly: HourlyCondition[];
  weather?: WeatherConditions | null;
}

export interface HourlyCondition {
  time: string; // local ISO 8601 with offset
  sun_altitude: number;
  moon_altitude: number;
  cloud_cover: number | null;
  score: number;
}

/** How light-polluted the sky is where the person is. */
export interface HomeSky {
  bortle_scale: number;
  estimated: boolean;
  description: string;
}

export interface OutlookNight {
  date: string; // the night's local date (the evening it starts)
  weather_available: boolean;
  best_place: number | null; // index into Outlook.places
  places: (AstronomicalConditions | null)[]; // one per place, same order as Outlook.places
}

/** Every night at the nearest dark sky places, ranked together. */
export interface Outlook {
  home: HomeSky;
  places: DarkSkyZone[];
  nights: OutlookNight[];
}

export interface StargazingRecommendation {
  date: string; // the night's local date (the evening it starts)
  conditions: AstronomicalConditions;
  dark_sky_zones: DarkSkyZone[];
}
