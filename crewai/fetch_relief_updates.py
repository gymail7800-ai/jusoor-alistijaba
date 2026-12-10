from datetime import datetime, timezone
import json
import os
import urllib.request
import xml.etree.ElementTree as ET

RSS_URL = "https://reliefweb.int/updates/rss.xml?advanced-search=%28PC255%29"
OUT_PATH = "docs/relief_updates.json"


def main() -> None:
    req = urllib.request.Request(RSS_URL, headers={"User-Agent": "JusoorReliefMonitor/1.0"})
    items = []
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            xml_data = resp.read()
        root = ET.fromstring(xml_data)
        for item in root.findall("./channel/item")[:6]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            if title and link.startswith("https://"):
                items.append({"title": title, "url": link, "published": pub_date})
    except Exception as exc:
        print(f"Warning: could not fetch ReliefWeb RSS: {exc}")
        return

    if not items:
        print("No items parsed; keeping existing file.")
        return

    os.makedirs("docs", exist_ok=True)
    payload = {
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "source": "ReliefWeb (Yemen)",
        "items": items,
    }
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"Saved {len(items)} relief updates to {OUT_PATH}.")


if __name__ == "__main__":
    main()
