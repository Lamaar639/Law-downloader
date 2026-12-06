import json
import os
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

LEG_TYPE = os.getenv("LEG_TYPE", "ukpga").strip()
YEAR = os.getenv("LEG_YEAR", "").strip()
MAX_PAGES = int(os.getenv("MAX_PAGES", "0"))

HEADERS = {"User-Agent": "GitHubActions-UKLawArchiver/1.0"}
NS = {"atom": "http://www.w3.org/2005/Atom"}


def build_start_url():
  base = f"https://www.legislation.gov.uk/{LEG_TYPE}"
  if YEAR:
    base += f"/{YEAR}"
  return f"{base}/data.feed?results-count=100"


def fetch_xml_with_retry(url, retries=5, backoff=2):
  for attempt in range(1, retries + 1):
    try:
      req = urllib.request.Request(url, headers=HEADERS)
      with urllib.request.urlopen(req, timeout=45) as resp:
        return ET.fromstring(resp.read())
    except urllib.error.HTTPError as e:
      if e.code in (429, 500, 502, 503, 504) and attempt < retries:
        wait = backoff * (2 ** (attempt - 1))
        print(
            f"HTTP {e.code} on {url} — retrying in {wait}s (attempt"
            f" {attempt}/{retries})..."
        )
        time.sleep(wait)
      else:
        raise
    except Exception as e:
      if attempt < retries:
        wait = backoff * (2 ** (attempt - 1))
        print(
            f"Network error ({e}) on {url} — retrying in {wait}s (attempt"
            f" {attempt}/{retries})..."
        )
        time.sleep(wait)
      else:
        raise


def main():
  next_url = build_start_url()
  all_links = []
  seen_ids = set()
  page = 1

  while next_url:
    print(f"Fetching feed page {page}: {next_url}")
    try:
      root = fetch_xml_with_retry(next_url)
    except Exception as e:
      print(
          f"Failed to fetch feed page {page} after retries ({e}). Stopping"
          " discovery with links collected so far."
      )
      break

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

    next_url = None
    for link in root.findall("atom:link", NS):
      if link.attrib.get("rel") == "next":
        next_url = link.attrib.get("href", "").replace("http://", "https://")
        break

    if MAX_PAGES > 0 and page >= MAX_PAGES:
      print(f"Reached MAX_PAGES limit ({MAX_PAGES}). Stopping discovery.")
      break

    page += 1
    time.sleep(0.35)

  with open("links.json", "w", encoding="utf-8") as f:
    json.dump(all_links, f, indent=2)

  print(f"Saved {len(all_links)} legislation links to links.json")


if __name__ == "__main__":
  main()
