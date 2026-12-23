import requests
from bs4 import BeautifulSoup
import re

sitemap_url = "https://darksky.org/sitemap.xml"

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36"
}

response = requests.get(sitemap_url, headers=headers)
if response.status_code != 200:
    raise Exception(f"Failed to fetch sitemap: {response.status_code}")

soup = BeautifulSoup(response.content, "lxml-xml")
loc_tags = soup.find_all("loc")
all_urls = [tag.text.strip() for tag in loc_tags]

place_urls = [url for url in all_urls if re.match(r"https://darksky\.org/places/.+", url)]

# Print results
for url in place_urls:
    print(url)

# print(f"\n✅ Found {len(place_urls)} Dark Sky Places URLs.")
