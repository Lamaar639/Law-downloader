import json
import os
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

SHARD_ID = os.getenv("SHARD_ID", "0")
NUM_SHARDS = int(os.getenv("NUM_SHARDS", "10"))
HEADERS = {"User-Agent": "GitHubActions-UKLawArchiver/1.0"}
WORD_LIMIT_PER_FILE = 450_000
OUTPUT_DIR = "notebooklm_files"

SLEEP_DELAY = max(0.35, NUM_SHARDS * 0.13)


def fetch_act_text_with_retry(xml_url, retries=4, backoff=2):
  for attempt in range(1, retries + 1):
    try:
      req = urllib.request.Request(xml_url, headers=HEADERS)
      with urllib.request.urlopen(req, timeout=45) as resp:
        root = ET.fromstring(resp.read())
      raw_text = " ".join(root.itertext())
      return re.sub(r"\s+", " ", raw_text).strip()
    except urllib.error.HTTPError as e:
      if e.code in (429, 500, 502, 503, 504) and attempt < retries:
        wait = backoff * (2 ** (attempt - 1))
        print(f"HTTP {e.code} on {xml_url} — retrying in {wait}s...")
        time.sleep(wait)
      else:
        raise
    except Exception as e:
      if attempt < retries:
        wait = backoff * (2 ** (attempt - 1))
        print(f"Error ({e}) on {xml_url} — retrying in {wait}s...")
        time.sleep(wait)
      else:
        raise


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
  current_path = os.path.join(
      OUTPUT_DIR, f"uk_laws_shard{SHARD_ID}_part_{file_index:03d}.md"
  )
  out_file = open(current_path, "w", encoding="utf-8")

  for idx, item in enumerate(links, start=1):
    title = item["title"]
    url = item["xml_url"]

    try:
      text = fetch_act_text_with_retry(url)
      # Format with Markdown heading for better NotebookLM indexing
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

      if idx % 50 == 0 or idx == total:
        print(
            f"[Shard {SHARD_ID}] [{idx}/{total}] Processed: {title} (Words:"
            f" {current_words})"
        )

    except Exception as e:
      skipped += 1
      print(f"[Shard {SHARD_ID}] [{idx}/{total}] Failed {url}: {e}")

    time.sleep(SLEEP_DELAY)

  out_file.close()
  print(
      f"[Shard {SHARD_ID}] Done. Created {file_index} Markdown file(s), skipped"
      f" {skipped}."
  )


if __name__ == "__main__":
  main()
