import unicodedata
import requests
from bs4 import BeautifulSoup
from lxml import html
import json
import re
import time

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

def normalize_text(text):
    if not text:
        return text
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u00a0", " ")  # non-breaking space
    replacements = {
        "\u00a0": " ",   # non-breaking space
        "\u200b": "",    # zero-width space

        # Single quotes
        "\u2018": "'",   # left single quotation mark
        "\u2019": "'",   # right single quotation mark
        "\u02bc": "'",   # modifier letter apostrophe

        # Double quotes
        "\u201c": '"',   # left double quotation mark
        "\u201d": '"',   # right double quotation mark

        # Dashes
        "\u2013": "-",   # en dash
        "\u2014": "-",   # em dash
        "\u2212": "-",   # minus sign (looks like em dash)

        # Ellipsis
        "\u2026": "...", # horizontal ellipsis

        # Misc cleanup
        "\ufeff": "",    # zero-width no-break space (BOM)
    }

    for bad, good in replacements.items():
        text = text.replace(bad, good)
    text = re.sub(r"\s+([.,;!?’])", r"\1", text)  # space before punctuation
    text = re.sub(r"\s{2,}", " ", text)
    return text.strip()




headers = {
    "User-Agent": "Mozilla/5.0"
}

# --- Reverse geocode using OpenStreetMap (Nominatim) ---
def reverse_geocode(lat, lon):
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


# --- Extract lat/lon from Google Maps link ---
def extract_lat_lon_from_gmaps(url):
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
        print(f"  ⚠️  Failed to resolve or parse Google Maps URL: {url} ({e})")

    return None, None

# --- Main extractor ---
def extract_place_data(url):
    try:
        res = requests.get(url, headers=headers, timeout=10)
        res.raise_for_status()

        soup = BeautifulSoup(res.content, "html.parser")
        dom = html.fromstring(res.content)

        name = soup.find("h1").text.strip()

        # Get lat/lon from Google Maps link
        lat, lon = None, None

        # Try Google Maps Hyperlinked Address
        maps_links = dom.xpath('//*[@id="main"]//a[contains(@href, "maps")]')
        if maps_links:
            maps_url = maps_links[0].get("href")
            lat, lon = extract_lat_lon_from_gmaps(maps_url)

        # Fallback: Extract coordinates from short Google Maps links
        if not lat or not lon:
            print("  🔍 No direct Google Maps link found, checking for short links...")
            shortlinks = soup.find_all("a", href=re.compile(r"^https://goo\.gl/maps/"))
            for a in shortlinks:
                if "google maps" in a.text.lower():
                    print(f"  🔗 Found short link: {a['href']}")
                    short_url = a.get("href")
                    lat, lon = extract_lat_lon_from_gmaps(short_url)
                    if lat and lon:
                        break

        # Fallback: Extract coordinates from iframe src
        if not lat or not lon:
            iframe = dom.xpath('//*[@id="location"]/iframe')
            if iframe:
                src = iframe[0].get("src", "")
                match = re.search(r"!2d([-0-9.]+)!3d([-0-9.]+)", src)
                if match:
                    lon = float(match.group(1))
                    lat = float(match.group(2))
                    print(f"  🗺️  Extracted lat/lon from embedded map: ({lat}, {lon})")
        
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
        description = None
        column_divs = soup.select("div.column")
        for div in column_divs:
            p_tags = div.find_all("p")
            paragraphs = [p.get_text(" ", strip=True) for p in p_tags if p.get_text(strip=True)]
            if paragraphs:
                description = " ".join(paragraphs)
                break  # Use the first non-empty column block
        # Clean up spacing artifacts
        if description:
            # Remove space before punctuation
            description = re.sub(r"\s+([.,;!?’])", r"\1", description)
            # Optionally normalize multiple spaces to one
            description = re.sub(r"\s{2,}", " ", description).strip()
            # Remove trailing punctuation artifacts
            description = description.strip(" \n\r\t")
            description = normalize_text(description)



        # Designation type
        designation_type = None
        # Extract designation type from the "Category" paragraph
        designation_elem = dom.xpath('//*[@id="main"]/article/div/div/div/div[1]/p[2]')
        if designation_elem:
            designation_type = designation_elem[0].text_content().strip()
            print(f"  🏷️  Found designation: {designation_type}")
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
        if designation_type:
            designation_type = normalize_text(designation_type)
        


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

# --- Main script ---
with open("places.txt", "r") as f:
    urls = [line.strip() for line in f if line.strip()]

all_places = []
for url in urls:
    print(f"Processing: {url}")
    data = extract_place_data(url)
    if data:
        all_places.append(data)

# Save as JSON
with open("dark_sky_places_full.json", "w", encoding="utf-8") as f:
    json.dump(all_places, f, indent=2, ensure_ascii=False)

print(f"\n✅ Done. Extracted {len(all_places)} places.")
