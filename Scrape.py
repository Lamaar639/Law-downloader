import json
import os
import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

HEADERS = {"User-Agent": "GitHubActions-UKLawArchiver/1.0"}
WORD_LIMIT_PER_FILE = 450_000  # Safe buffer under NotebookLM's 500k word limit
OUTPUT_DIR = "notebooklm_files"


def fetch_act_text(xml_url):
  req = urllib.request.Request(xml_url, headers=HEADERS)
  with urllib.request.urlopen(req, timeout=45) as resp:
    root = ET.fromstring(resp.read())
  # Extract all text nodes and normalize whitespace
  raw_text = " ".join(root.itertext())
  return re.sub(r"\s+", " ", raw_text).strip()


def main():
  os.makedirs(OUTPUT_DIR, exist_ok=True)

  with open("links.json", "r", encoding="utf-8") as f:
    links = json.load(f)

  total = len(links)
  print(f"Loaded {total} links from links.json")

  file_index = 1
  current_words = 0
  current_path = os.path.join(OUTPUT_DIR, f"uk_legislation_part_{file_index:03d}.txt")
  out_file = open(current_path, "w", encoding="utf-8")

  for idx, item in enumerate(links, start=1):
    title = item["title"]
    url = item["xml_url"]

    try:
      text = fetch_act_text(url)
      block = f"=== {title} ===\nSource: {url}\n\n{text}\n\n{'='*50}\n\n"
      word_count = len(block.split())

      # Roll over to a new file if adding this law exceeds 450,000 words
      if current_words > 0 and (current_words + word_count) > WORD_LIMIT_PER_FILE:
        out_file.close()
        file_index += 1
        current_words = 0
        current_path = os.path.join(
            OUTPUT_DIR, f"uk_legislation_part_{file_index:03d}.txt"
        )
        out_file = open(current_path, "w", encoding="utf-8")

      out_file.write(block)
      current_words += word_count

      if idx % 50 == 0 or idx == total:
        print(f"[{idx}/{total}] Processed: {title} (Current file words: {current_words})")

    except urllib.error.HTTPError as e:
      print(f"[{idx}/{total}] HTTP {e.code} skipping {url}")
    except Exception as e:
      print(f"[{idx}/{total}] Error skipping {url}: {e}")

    # Rate-limit compliance (max ~4 requests/sec -> 1,200 per 5 mins)
    time.sleep(0.25)

  out_file.close()
  print(f"Finished. Created {file_index} combined text file(s) in '{OUTPUT_DIR}/'.")


if __name__ == "__main__":
  main()
