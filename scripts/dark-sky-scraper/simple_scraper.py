#!/usr/bin/env python3
"""
Simple unified Dark Sky Places scraper.
Combines get_places.py and extract_info.py into a single script.
"""

import requests
from bs4 import BeautifulSoup
from lxml import html
import json
import re
import time

# Headers for requests
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36"
}

def get_place_urls():
    """Get all Dark Sky Places URLs from sitemap."""
    print("🔍 Fetching Dark Sky Places URLs from sitemap...")
    
    sitemap_url = "https://darksky.org/sitemap.xml"
    response = requests.get(sitemap_url, headers=headers)
    
    if response.status_code != 200:
        raise Exception(f"Failed to fetch sitemap: {response.status_code}")

    soup = BeautifulSoup(response.content, "lxml-xml")
    loc_tags = soup.find_all("loc")
    all_urls = [tag.text.strip() for tag in loc_tags]
    
    place_urls = [url for url in all_urls if re.match(r"https://darksky\.org/places/.+", url)]
    print(f"✅ Found {len(place_urls)} Dark Sky Places URLs")
    
    return place_urls

def reverse_geocode(lat, lon):
    """Get country and state from coordinates."""
    try:
        url = "https://nominatim.openstreetmap.org/reverse"
        params = {
            "format": "json",
            "lat": lat,
            "lon": lon,
            "zoom": 5,
            "addressdetails": 1
        }
        local_headers = {
            "User-Agent": "DarkSkyScraper/1.0"
        }
        response = requests.get(url, params=params, headers=local_headers, timeout=10)
        data = response.json()
        address = data.get("address", {})
        country = address.get("country")
        state = address.get("state") or address.get("region") or address.get("county")
        return country, state
    except Exception as e:
        print(f"  ⚠️  Reverse geocoding failed for ({lat}, {lon}): {e}")
        return None, None

def get_light_pollution_data(lat, lon):
    """Get Bortle scale and sky quality data."""
    try:
        url = f"https://lightpollutionmap.app/api/lightpollution?lat={lat}&lon={lon}"
        resp = requests.get(url, headers=headers, timeout=10)
        data = resp.json()

        bortle_raw = data.get("bortleScale")
        sky_quality = data.get("brightness", {}).get("mpsas")

        if bortle_raw is not None:
            bortle_rounded = round(bortle_raw)
            return bortle_rounded, sky_quality
    except Exception as e:
        print(f"⚠️ LightPollutionMap API failed for ({lat}, {lon}): {e}")
    return None, None

def extract_lat_lon_from_gmaps(url):
    """Extract coordinates from Google Maps URL."""
    try:
        resp = requests.get(url, headers=headers, allow_redirects=True, timeout=10)
        final_url = resp.url

        match = re.search(r"/@([-0-9.]+),([-0-9.]+)", final_url)
        if match:
            return float(match.group(1)), float(match.group(2))

        match = re.search(r"[?&]q=([-0-9.]+),([-0-9.]+)", final_url)
        if match:
            return float(match.group(1)), float(match.group(2))

    except Exception as e:
        print(f"  ⚠️  Failed to resolve Google Maps URL: {url} ({e})")

    return None, None

def extract_place_data(url):
    """Extract data for a single Dark Sky Place."""
    try:
        res = requests.get(url, headers=headers, timeout=10)
        res.raise_for_status()

        soup = BeautifulSoup(res.content, "html.parser")
        dom = html.fromstring(res.content)

        name = soup.find("h1").text.strip()

        # Get lat/lon from Google Maps link
        lat, lon = None, None
        maps_links = dom.xpath('//*[@id="main"]//a[contains(@href, "maps")]')
        if maps_links:
            maps_url = maps_links[0].get("href")
            lat, lon = extract_lat_lon_from_gmaps(maps_url)

        # Fallback: Extract coordinates from iframe src
        if not lat or not lon:
            iframe = dom.xpath('//*[@id="location"]/iframe')
            if iframe:
                src = iframe[0].get("src", "")
                match = re.search(r"!2d([-0-9.]+)!3d([-0-9.]+)", src)
                if match:
                    lon = float(match.group(1))
                    lat = float(match.group(2))
        
        print(f"  📍 {name} - Coordinates: ({lat}, {lon})")

        # Reverse geocode to get country/state
        country, state = None, None
        if lat and lon:
            time.sleep(1)
            country, state = reverse_geocode(lat, lon)

        # Get Bortle scale
        bortle_scale, sky_quality = None, None
        if lat and lon:
            time.sleep(1)
            bortle_scale, sky_quality = get_light_pollution_data(lat, lon)

        # Description
        desc_tag = soup.find("meta", attrs={"name": "description"})
        description = desc_tag['content'].strip() if desc_tag else ""
        description = re.sub(r"[.…]+$", "", description).strip()

        # Designation type
        designation_type = None
        subtitle = soup.find("div", class_="subtitle")
        if subtitle:
            designation_type = subtitle.text.strip()
        else:
            for label in [
                "International Dark Sky Park",
                "Dark Sky Community",
                "Dark Sky Sanctuary",
                "Dark Sky Reserve",
                "Urban Night Sky Place"
            ]:
                if label in soup.get_text(" ", strip=True):
                    designation_type = label
                    break

        return {
            "name": name,
            "latitude": lat,
            "longitude": lon,
            "designation_type": designation_type,
            "description": description,
            "country": country,
            "state": state,
            "sky_quality": sky_quality,
            "bortle_scale": bortle_scale
        }

    except Exception as e:
        print(f"❌ Error processing {url}: {e}")
        return None

def main():
    """Main function to orchestrate the scraping."""
    print("🌌 Starting Dark Sky Places scraper...")
    
    # Step 1: Get all URLs
    place_urls = get_place_urls()
    
    # Step 2: Process each URL
    all_places = []
    for i, url in enumerate(place_urls, 1):
        print(f"\n[{i}/{len(place_urls)}] Processing: {url}")
        data = extract_place_data(url)
        if data:
            all_places.append(data)

    # Step 3: Save results
    with open("dark_sky_places_full.json", "w", encoding="utf-8") as f:
        json.dump(all_places, f, indent=2, ensure_ascii=False)

    print(f"\n✅ Done! Extracted {len(all_places)} places.")

if __name__ == "__main__":
    main()
