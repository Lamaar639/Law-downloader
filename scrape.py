from html.parser import HTMLParser
import json
import os
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

SHARD_ID = os.getenv("SHARD_ID", "0")
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; UKLawResearchBot/1.0;"
        " +https://github.com)"
    )
}
WORD_LIMIT_PER_FILE = 450_000
OUTPUT_DIR = "notebooklm_files"
SLEEP_DELAY = 1.0  # 1 second pause per worker to prevent 429/500 blocks


class HTMLTextExtractor(HTMLParser):

  def __init__(self):
    super().__init__()
    self.text_parts = []
    self.ignore = False

  def handle_starttag(self, tag, attrs):
    if tag in ("script", "style", "nav", "header", "footer"):
      self.ignore = True

  def handle_endtag(self, tag):
    if tag in ("script", "style", "nav", "header", "footer"):
      self.ignore = False

  def handle_data(self, data):
    if not self.ignore:
      self.text_parts.append(data)


def fetch_url_with_retry(url, retries=3, backoff=3):
  for attempt in range(1, retries + 1):
    try:
      req = urllib.request.Request(url, headers=HEADERS)
      with urllib.request.urlopen(req, timeout=45) as resp:
        return resp.read()
    except urllib.error.HTTPError as e:
      if e.code == 404:
        raise  # Don't retry 404s; fall back immediately
      if e.code in (429, 500, 502, 503, 504) and attempt < retries:
        wait = backoff * (2 ** (attempt - 1))
        print(f"HTTP {e.code} on {url} — waiting {wait}s...")
        time.sleep(wait)
      else:
        raise
    except Exception as e:
      if attempt < retries:
        wait = backoff * (2 ** (attempt - 1))
        time.sleep(wait)
      else:
        raise


def fetch_act_text(xml_url):
  # Try XML first
  try:
    raw_xml = fetch_url_with_retry(xml_url)
    root = ET.fromstring(raw_xml)
    raw_text = " ".join(root.itertext())
    cleaned = re.sub(r"\s+", " ", raw_text).strip()
    if len(cleaned) > 100:
      return cleaned
  except Exception:
    pass  # Fall through to HTML endpoint

  # Fallback to /data.htm for older Acts that lack valid XML
  htm_url = xml_url.replace("/data.xml", "/data.htm")
  raw_htm = fetch_url_with_retry(htm_url).decode("utf-8", errors="ignore")
  parser = HTMLTextExtractor()
  parser.feed(raw_htm)
  raw_text = " ".join(parser.text_parts)
  return re.sub(r"\s+", " ", raw_text).strip()


def main():
  os.makedirs(OUTPUT_DIR, exist_ok=True)
  shard_file = f"shards/shard_{SHARD_ID}.json"

  with open(shard_file, "r", encoding="utf-8") as f:
    links = json.load(f)

  total = len(links)
  print(f"[Shard {SHARD_ID}] Loaded {total} links.")

  file_index = 1
  current_words = 0
  skipped = 0
  written = 0
  current_path = os.path.join(
      OUTPUT_DIR, f"uk_laws_shard{SHARD_ID}_part_{file_index:03d}.md"
  )
  out_file = open(current_path, "w", encoding="utf-8")

  for idx, item in enumerate(links, start=1):
    title = item["title"]
    url = item["xml_url"]

    try:
      text = fetch_act_text(url)
      if not text:
        raise ValueError("Empty text returned")

      block = f"# {title}\n\n**Source:** {url}\n\n{text}\n\n---\n\n"
      word_count = len(block.split())

      if current_words > 0 and (current_words + word_count) > WORD_LIMIT_PER_FILE:
        out_file.close()
        file_index += 1
        current_words = 0
        current_path = os.path.join(
            OUTPUT_DIR, f"uk_laws_shard{SHARD_ID}_part_{file_index:03d}.md"
        )
        out_file = open(current_path, "w", encoding="utf-8")

      out_file.write(block)
      current_words += word_count
      written += 1

      if idx % 50 == 0 or idx == total:
        print(
            f"[Shard {SHARD_ID}] [{idx}/{total}] Written: {written} | Skipped:"
            f" {skipped} | Current words: {current_words}"
        )

    except Exception as e:
      skipped += 1
      print(f"[Shard {SHARD_ID}] [{idx}/{total}] Failed {url}: {e}")

    time.sleep(SLEEP_DELAY)

  out_file.close()
  # Delete the file if nothing was written to it
  if written == 0 and os.path.exists(current_path):
    os.remove(current_path)

  print(
      f"[Shard {SHARD_ID}] Done. Written: {written}, Skipped: {skipped}, Files:"
      f" {file_index}"
  )


if __name__ == "__main__":
  main()
