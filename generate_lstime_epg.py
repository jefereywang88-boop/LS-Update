from datetime import datetime, timezone
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

import requests

SOURCE_XML_URL = "https://epg.pw/api/epg.xml?channel_id=456566"
TARGET_CHANNEL_ID = "3c71776c71f61d96"
TARGET_CHANNEL_NAME = "龍祥電影台"
TZ = ZoneInfo("America/Denver")
OUTPUT_FILE = "lstime_epg.xml"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}


def convert_xmltv_dt_to_denver_no_offset(dt_str: str) -> str:
    cleaned = dt_str.strip()
    try:
        dt = datetime.strptime(cleaned, "%Y%m%d%H%M%S %z")
    except ValueError:
        dt = datetime.strptime(cleaned[:14], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    return dt.astimezone(TZ).strftime("%Y%m%d%H%M%S")


def main():
    resp = requests.get(SOURCE_XML_URL, headers=HEADERS, timeout=30)
    resp.raise_for_status()

    src_root = ET.fromstring(resp.content)

    tv = ET.Element(
        "tv",
        {
            "generator-info-name": "LSTime-Standalone-EPG",
            "source-info-url": SOURCE_XML_URL,
        },
    )

    channel_el = ET.SubElement(tv, "channel", {"id": TARGET_CHANNEL_ID})
    dn_el = ET.SubElement(channel_el, "display-name")
    dn_el.text = TARGET_CHANNEL_NAME

    count = 0
    for prog in src_root.findall("programme"):
        start_raw = prog.attrib.get("start", "")
        stop_raw = prog.attrib.get("stop", "")
        if not start_raw or not stop_raw:
            continue

        new_prog = ET.SubElement(
            tv,
            "programme",
            {
                "start": convert_xmltv_dt_to_denver_no_offset(start_raw),
                "stop": convert_xmltv_dt_to_denver_no_offset(stop_raw),
                "channel": TARGET_CHANNEL_ID,
            },
        )

        for child in prog:
            new_child = ET.SubElement(new_prog, child.tag, child.attrib)
            new_child.text = child.text

        count += 1

    if count == 0:
        raise RuntimeError("No programme entries found in upstream epg.pw XML.")

    tree = ET.ElementTree(tv)
    ET.indent(tree, space="  ")
    tree.write(OUTPUT_FILE, encoding="utf-8", xml_declaration=True)
    print(f"Wrote {count} programmes to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
