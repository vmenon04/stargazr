#!/usr/bin/env python3
"""
Unified Dark Sky Places Scraper
Discovers and extracts all Dark Sky Places data in a single run.
"""

import requests
from bs4 import BeautifulSoup
from lxml import html
import json
import re
import time
import os
from typing import List, Dict, Optional

# Configuration
SITEMAP_URL = "https://darksky.org/sitemap.xml"
OUTPUT_FILE = "dark_sky_places_full.json"
BACKUP_FILE = "dark_sky_places_backup.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36"
}

def discover_place_urls() -> List[str]:
    """Discover all Dark Sky Places URLs from the sitemap."""
    print("🔍 Discovering Dark Sky Places from sitemap...")
    
    try:
        response = requests.get(SITEMAP_URL, headers=HEADERS, timeout=30)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.content, "lxml-xml")
        loc_tags = soup.find_all("loc")
        all_urls = [tag.text.strip() for tag in loc_tags]
        
        place_urls = [url for url in all_urls if re.match(r"https://darksky\.org/places/.+", url)]
        
        print(f"✅ Found {len(place_urls)} Dark Sky Places URLs")
        return place_urls
        
    except Exception as e:
        print(f"❌ Failed to discover URLs: {e}")
        return []

def reverse_geocode(lat: float, lon: float) -> tuple[Optional[str], Optional[str]]:
    """Get country and state from coordinates using OpenStreetMap."""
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
        response.raise_for_status()
        
        data = response.json()
        address = data.get("address", {})
        country = address.get("country")
        state = address.get("state") or address.get("region") or address.get("county")
        return country, state
        
    except Exception as e:
        print(f"  ⚠️  Reverse geocoding failed for ({lat}, {lon}): {e}")
        return None, None

def get_light_pollution_data(lat: float, lon: float) -> tuple[Optional[int], Optional[float]]:
    """Get Bortle scale and sky quality from LightPollutionMap API."""
    try:
        url = f"https://lightpollutionmap.app/api/lightpollution?lat={lat}&lon={lon}"
        resp = requests.get(url, headers=HEADERS, timeout=10)
        resp.raise_for_status()
        
        data = resp.json()
        bortle_raw = data.get("bortleScale")
        sky_quality = data.get("brightness", {}).get("mpsas")

        if bortle_raw is not None:
            bortle_rounded = round(bortle_raw)
            return bortle_rounded, sky_quality
            
    except Exception as e:
        print(f"  ⚠️  LightPollutionMap API failed for ({lat}, {lon}): {e}")
    
    return None, None

def extract_lat_lon_from_gmaps(url: str) -> tuple[Optional[float], Optional[float]]:
    """Extract coordinates from Google Maps URL."""
    try:
        resp = requests.get(url, headers=HEADERS, allow_redirects=True, timeout=10)
        final_url = resp.url

        # Try different URL patterns
        patterns = [
            r"/@([-0-9.]+),([-0-9.]+)",
            r"[?&]q=([-0-9.]+),([-0-9.]+)"
        ]
        
        for pattern in patterns:
            match = re.search(pattern, final_url)
            if match:
                return float(match.group(1)), float(match.group(2))

    except Exception as e:
        print(f"  ⚠️  Failed to resolve Google Maps URL: {url} ({e})")

    return None, None

def extract_place_data(url: str) -> Optional[Dict]:
    """Extract comprehensive data for a single Dark Sky Place."""
    try:
        print(f"  📍 Processing: {url.split('/')[-2].replace('-', ' ').title()}")
        
        res = requests.get(url, headers=HEADERS, timeout=15)
        res.raise_for_status()

        soup = BeautifulSoup(res.content, "html.parser")
        dom = html.fromstring(res.content)

        # Extract name
        name_tag = soup.find("h1")
        if not name_tag:
            print(f"    ⚠️  No name found, skipping")
            return None
        name = name_tag.text.strip()

        # Extract coordinates
        lat, lon = None, None

        # Try Google Maps hyperlinked address
        maps_links = dom.xpath('//*[@id="main"]//a[contains(@href, "maps")]')
        if maps_links:
            maps_url = maps_links[0].get("href")
            lat, lon = extract_lat_lon_from_gmaps(maps_url)

        # Fallback: Extract from iframe
        if not lat or not lon:
            iframe = dom.xpath('//*[@id="location"]/iframe')
            if iframe:
                src = iframe[0].get("src", "")
                match = re.search(r"!2d([-0-9.]+)!3d([-0-9.]+)", src)
                if match:
                    lon = float(match.group(1))
                    lat = float(match.group(2))

        if not lat or not lon:
            print(f"    ⚠️  No coordinates found for {name}")

        # Get location data
        country, state = None, None
        if lat and lon:
            time.sleep(0.5)  # Rate limiting
            country, state = reverse_geocode(lat, lon)

        # Get light pollution data
        bortle_scale, sky_quality = None, None
        if lat and lon:
            time.sleep(0.5)  # Rate limiting
            bortle_scale, sky_quality = get_light_pollution_data(lat, lon)

        # Extract description
        desc_tag = soup.find("meta", attrs={"name": "description"})
        description = desc_tag['content'].strip() if desc_tag else ""
        description = re.sub(r"[.…]+$", "", description).strip()

        # Extract designation type
        designation_type = None
        subtitle = soup.find("div", class_="subtitle")
        if subtitle:
            designation_type = subtitle.text.strip()
        else:
            # Fallback: search in page text
            designation_types = [
                "International Dark Sky Park",
                "Dark Sky Community",
                "Dark Sky Sanctuary", 
                "Dark Sky Reserve",
                "Urban Night Sky Place"
            ]
            page_text = soup.get_text(" ", strip=True)
            for dtype in designation_types:
                if dtype in page_text:
                    designation_type = dtype
                    break

        result = {
            "name": name,
            "url": url,
            "latitude": lat,
            "longitude": lon,
            "designation_type": designation_type,
            "description": description,
            "country": country,
            "state": state,
            "sky_quality": sky_quality,
            "bortle_scale": bortle_scale
        }
        
        print(f"    ✅ {name} - {country or 'Unknown'} - Bortle {bortle_scale or 'N/A'}")
        return result

    except Exception as e:
        print(f"    ❌ Error processing {url}: {e}")
        return None

def load_existing_data() -> tuple[List[Dict], set[str]]:
    """Load existing data to enable resumption."""
    if os.path.exists(OUTPUT_FILE):
        try:
            with open(OUTPUT_FILE, 'r', encoding='utf-8') as f:
                existing_data = json.load(f)
            processed_urls = {item.get('url', '') for item in existing_data}
            print(f"📂 Found {len(existing_data)} existing entries")
            return existing_data, processed_urls
        except Exception as e:
            print(f"⚠️  Error loading existing data: {e}")
    
    return [], set()

def save_data(data: List[Dict], backup: bool = False) -> None:
    """Save data to JSON file with optional backup."""
    filename = BACKUP_FILE if backup else OUTPUT_FILE
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"💾 Saved {len(data)} entries to {filename}")
    except Exception as e:
        print(f"❌ Error saving to {filename}: {e}")

def main():
    """Main scraping orchestrator."""
    print("🌌 Dark Sky Places Scraper Starting...")
    
    # Load existing data for resumption
    all_places, processed_urls = load_existing_data()
    
    # Discover URLs
    place_urls = discover_place_urls()
    if not place_urls:
        print("❌ No URLs discovered, exiting")
        return
    
    # Filter out already processed URLs
    new_urls = [url for url in place_urls if url not in processed_urls]
    if not new_urls:
        print("✅ All places already processed!")
        return
    
    print(f"🚀 Processing {len(new_urls)} new places...")
    
    # Process each place
    processed_count = 0
    for i, url in enumerate(new_urls, 1):
        print(f"\n[{i}/{len(new_urls)}] Processing...")
        
        data = extract_place_data(url)
        if data:
            all_places.append(data)
            processed_count += 1
            
            # Save progress every 10 items
            if processed_count % 10 == 0:
                save_data(all_places, backup=True)
        
        # Rate limiting between requests
        time.sleep(1)
    
    # Final save
    save_data(all_places)
    print(f"\n🎉 Scraping complete! Processed {processed_count} new places.")
    print(f"📊 Total places in database: {len(all_places)}")

if __name__ == "__main__":
    main()
