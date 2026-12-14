from datetime import datetime, timedelta, timezone
import re
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup
import requests

SOURCE_URL = "http://stb.topmso.com.tw:8080/sys_dtv_epg-war/epgAction.do?method=getProgram&sdserviceId=92"
TARGET_CHANNEL_ID = "3c71776c71f61d96"
TARGET_CHANNEL_NAME = "龍祥電影台"

TAIPEI_TZ = timezone(timedelta(hours=8))
TARGET_TZ = timezone(timedelta(hours=-7))  # Fixed UTC-7 (BC year-round)
OUTPUT_FILE = "lstime_epg.xml"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}

DATE_RE = re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,2})$")
TIME_RE = re.compile(r"^(\d{2}):(\d{2})$")


def main():
    resp = requests.get(SOURCE_URL, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    resp.encoding = resp.apparent_encoding or "utf-8"

    soup = BeautifulSoup(resp.text, "html.parser")

    entries = []
    current_date = None

    # Parse table rows first (each date block or time/title row is in <tr><td>)
    for tr in soup.find_all("tr"):
        cells = [td.get_text(" ", strip=True) for td in tr.find_all(["th", "td"])]
        cells = [c for c in cells if c]
        if not cells:
            continue

        # Check if any cell in the row is a YYYY/MM/DD date header
        date_found = False
        for c in cells:
            m = DATE_RE.match(c)
            if m:
                current_date = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
                date_found = True
                break
        if date_found and len(cells) == 1:
            continue

        # Check for [HH:MM, Title] row
        if current_date and len(cells) >= 2:
            tm = TIME_RE.match(cells[0])
            if tm:
                hour, minute = int(tm.group(1)), int(tm.group(2))
                title = cells[1].strip()
                if title:
                    start_taipei = datetime(
                        current_date[0],
                        current_date[1],
                        current_date[2],
                        hour,
                        minute,
                        tzinfo=TAIPEI_TZ,
                    )
                    entries.append((start_taipei, title))

    # Fallback line-by-line scan if the page layout uses non-standard nested blocks
    if not entries:
        lines = [line.strip() for line in soup.get_text("\n").splitlines() if line.strip()]
        current_date = None
        i = 0
        while i < len(lines):
            dm = DATE_RE.match(lines[i])
            if dm:
                current_date = (int(dm.group(1)), int(dm.group(2)), int(dm.group(3)))
                i += 1
                continue

            tm = TIME_RE.match(lines[i])
            if tm and current_date and i + 1 < len(lines):
                hour, minute = int(tm.group(1)), int(tm.group(2))
                title = lines[i + 1].strip()
                if not DATE_RE.match(title) and not TIME_RE.match(title):
                    start_taipei = datetime(
                        current_date[0],
                        current_date[1],
                        current_date[2],
                        hour,
                        minute,
                        tzinfo=TAIPEI_TZ,
                    )
                    entries.append((start_taipei, title))
                    i += 2
                    continue
            i += 1

    # Deduplicate and sort chronologically
    seen = set()
    unique_entries = []
    for start_dt, title in sorted(entries, key=lambda x: x[0]):
        key = (start_dt, title)
        if key not in seen:
            seen.add(key)
            unique_entries.append((start_dt, title))

    if not unique_entries:
        raise RuntimeError(f"No schedule entries parsed from {SOURCE_URL}")

    tv = ET.Element(
        "tv",
        {
            "generator-info-name": "LSTime-TopMSO-Scraper",
            "source-info-url": SOURCE_URL,
        },
    )

    channel_el = ET.SubElement(tv, "channel", {"id": TARGET_CHANNEL_ID})
    dn_el = ET.SubElement(channel_el, "display-name")
    dn_el.text = TARGET_CHANNEL_NAME

    for idx, (start_taipei, title) in enumerate(unique_entries):
        if idx + 1 < len(unique_entries):
            stop_taipei = unique_entries[idx + 1][0]
            if stop_taipei <= start_taipei or (stop_taipei - start_taipei) > timedelta(hours=6):
                stop_taipei = start_taipei + timedelta(hours=2)
        else:
            stop_taipei = start_taipei + timedelta(hours=2)

        start_str = start_taipei.astimezone(TARGET_TZ).strftime("%Y%m%d%H%M%S")
        stop_str = stop_taipei.astimezone(TARGET_TZ).strftime("%Y%m%d%H%M%S")

        prog_el = ET.SubElement(
            tv,
            "programme",
            {
                "start": start_str,
                "stop": stop_str,
                "channel": TARGET_CHANNEL_ID,
            },
        )
        title_el = ET.SubElement(prog_el, "title", {"lang": "zh"})
        title_el.text = title

    tree = ET.ElementTree(tv)
    ET.indent(tree, space="  ")
    tree.write(OUTPUT_FILE, encoding="utf-8", xml_declaration=True)
    print(f"Wrote {len(unique_entries)} programmes to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
