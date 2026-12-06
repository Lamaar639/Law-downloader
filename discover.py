import json
import os
import time
import urllib.request
import xml.etree.ElementTree as ET

# Defaults: 'all' (or 'ukpga' for Public General Acts, 'uksi' for Statutory Instruments)
LEG_TYPE = os.getenv("LEG_TYPE", "ukpga").strip()
YEAR = os.getenv("LEG_YEAR", "").strip()
MAX_PAGES = int(os.getenv("MAX_PAGES", "0"))  # 0 = no limit (fetch all pages)

HEADERS = {"User-Agent": "GitHubActions-UKLawArchiver/1.0"}
NS = {"atom": "http://www.w3.org/2005/Atom"}


def build_start_url():
  base = f"https://www.legislation.gov.uk/{LEG_TYPE}"
  if YEAR:
    base += f"/{YEAR}"
  return f"{base}/data.feed?results-count=100"


def fetch_xml(url):
  req = urllib.request.Request(url, headers=HEADERS)
  with urllib.request.urlopen(req, timeout=30) as resp:
    return ET.fromstring(resp.read())


def main():
  next_url = build_start_url()
  all_links = []
  seen_ids = set()
  page = 1

  while next_url:
    print(f"Fetching feed page {page}: {next_url}")
    root = fetch_xml(next_url)

    for entry in root.findall("atom:entry", NS):
      id_el = entry.find("atom:id", NS)
      title_el = entry.find("atom:title", NS)
      if id_el is None or not id_el.text:
        continue

      raw_id = id_el.text.strip().replace("http://", "https://")
      if raw_id in seen_ids:
        continue
      seen_ids.add(raw_id)

      all_links.append({
          "title": (
              title_el.text.strip()
              if title_el is not None and title_el.text
              else raw_id
          ),
          "xml_url": f"{raw_id}/data.xml",
      })

    # Find the next page link in the Atom feed
    next_url = None
    for link in root.findall("atom:link", NS):
      if link.attrib.get("rel") == "next":
        next_url = link.attrib.get("href", "").replace("http://", "https://")
        break

    if MAX_PAGES > 0 and page >= MAX_PAGES:
      print(f"Reached MAX_PAGES limit ({MAX_PAGES}). Stopping discovery.")
      break

    page += 1
    time.sleep(0.25)  # Stay well below 3,000 requests per 5 mins

  with open("links.json", "w", encoding="utf-8") as f:
    json.dump(all_links, f, indent=2)

  print(f"Saved {len(all_links)} legislation links to links.json")


if __name__ == "__main__":
  main()
