import json
import math
import os
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

LEG_TYPE = os.getenv("LEG_TYPE", "ukpga").strip()
YEAR = os.getenv("LEG_YEAR", "").strip()
MAX_PAGES = int(os.getenv("MAX_PAGES", "0"))
NUM_SHARDS = int(os.getenv("NUM_SHARDS", "10"))
FORCE_REDISCOVER = (
    os.getenv("FORCE_REDISCOVER", "false").strip().lower() == "true"
)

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
        print(f"HTTP {e.code} on {url} — retrying in {wait}s...")
        time.sleep(wait)
      else:
        raise
    except Exception as e:
      if attempt < retries:
        wait = backoff * (2 ** (attempt - 1))
        print(f"Error ({e}) on {url} — retrying in {wait}s...")
        time.sleep(wait)
      else:
        raise


def discover_from_web():
  next_url = build_start_url()
  all_links = []
  seen_ids = set()
  page = 1

  while next_url:
    print(f"Fetching feed page {page}: {next_url}")
    try:
      root = fetch_xml_with_retry(next_url)
    except Exception as e:
      print(f"Stopping discovery at page {page} due to error: {e}")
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
      break

    page += 1
    time.sleep(0.35)

  with open("links.json", "w", encoding="utf-8") as f:
    json.dump(all_links, f, indent=2)

  return all_links


def main():
  if os.path.exists("links.json") and not FORCE_REDISCOVER:
    print("Found existing links.json in repository — skipping web discovery.")
    with open("links.json", "r", encoding="utf-8") as f:
      all_links = json.load(f)
  else:
    print("No local links.json found (or force rediscover enabled) — scraping feed...")
    all_links = discover_from_web()

  total = len(all_links)
  print(f"Loaded {total} total links.")

  os.makedirs("shards", exist_ok=True)
  actual_shards = min(NUM_SHARDS, total) if total > 0 else 0
  chunk_size = math.ceil(total / actual_shards) if actual_shards > 0 else 1

  shard_ids = []
  for i in range(actual_shards):
    chunk = all_links[i * chunk_size : (i + 1) * chunk_size]
    shard_path = f"shards/shard_{i}.json"
    with open(shard_path, "w", encoding="utf-8") as f:
      json.dump(chunk, f)
    shard_ids.append(i)
    print(f"Wrote {len(chunk)} links to {shard_path}")

  github_output = os.getenv("GITHUB_OUTPUT")
  if github_output:
    with open(github_output, "a", encoding="utf-8") as f:
      f.write(f"shards={json.dumps(shard_ids)}\n")


if __name__ == "__main__":
  main()
