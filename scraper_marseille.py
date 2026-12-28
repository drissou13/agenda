import csv
import json
import re
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import List
from urllib.parse import urljoin
import xml.etree.ElementTree as ET

import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; MarseilleCultureAggregator/1.0)"
}

SOURCES = {
    "musees_expos": "https://musees.marseille.fr/liste-des-expositions",
    "sortir_spectacles": "https://sortiramarseille.fr/spectacles/",
    "theatres_saison": "https://www.lestheatres.net/fr/saison/",
    # Ajoutez ici vos flux RSS / pages de salles (Cepac Silo, Espace Julien, Mucem, etc.)
    "rss_exemples": [],
}


@dataclass
class CultureEvent:
    categorie: str       # concert | theatre | musee | spectacle
    titre: str
    lieu: str
    dates: str
    url: str
    source: str


def fetch_html(url: str, timeout: int = 15) -> BeautifulSoup:
    resp = requests.get(url, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    return BeautifulSoup(resp.text, "html.parser")


def scrape_musees_marseille() -> List[CultureEvent]:
    events: List[CultureEvent] = []
    url = SOURCES["musees_expos"]
    soup = fetch_html(url)

    for item in soup.select("article, .views-row, .node--type-exposition, li"):
        title_el = item.find(["h2", "h3", "a"])
        if not title_el:
            continue
        titre = " ".join(title_el.get_text(" ", strip=True).split())
        href = title_el.get("href") if title_el.name == "a" else None
        if not href:
            link = item.find("a", href=True)
            href = link["href"] if link else url
        full_url = urljoin(url, href)

        text = " ".join(item.get_text(" ", strip=True).split())
        if len(titre) < 4 or ("/exposition" not in full_url and "musée" not in text.lower()):
            continue

        date_match = re.search(
            r"(Du\s+\d+\s+\w+\s+\d{4}\s+au\s+\d+\s+\w+\s+\d{4}|Jusqu'au\s+\d+\s+\w+\s+\d{4})",
            text,
            flags=re.IGNORECASE,
        )
        events.append(
            CultureEvent(
                categorie="musee",
                titre=titre[:180],
                lieu="Musées de Marseille",
                dates=date_match.group(0) if date_match else "Voir fiche",
                url=full_url,
                source="musees.marseille.fr",
            )
        )
    return deduplicate(events)


def scrape_rss_feeds(feeds: List[str], default_category: str = "concert") -> List[CultureEvent]:
    events: List[CultureEvent] = []
    for feed_url in feeds:
        resp = requests.get(feed_url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)

        for item in root.findall(".//item"):
            titre = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or feed_url).strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            if titre:
                events.append(
                    CultureEvent(
                        categorie=default_category,
                        titre=titre,
                        lieu="Marseille",
                        dates=pub_date,
                        url=link,
                        source=feed_url,
                    )
                )
    return events


def deduplicate(events: List[CultureEvent]) -> List[CultureEvent]:
    seen = set()
    unique: List[CultureEvent] = []
    for ev in events:
        key = (ev.categorie, ev.titre.lower(), ev.url)
        if key not in seen:
            seen.add(key)
            unique.append(ev)
    return unique


def export_json(events: List[CultureEvent], path: str = "marseille_culture.json") -> None:
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "city": "Marseille",
        "count": len(events),
        "events": [asdict(e) for e in events],
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def export_csv(events: List[CultureEvent], path: str = "marseille_culture.csv") -> None:
    if not events:
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(asdict(events[0]).keys()))
        writer.writeheader()
        for e in events:
            writer.writerow(asdict(e))


def main() -> None:
    all_events: List[CultureEvent] = []

    for name, fn in [
        ("musées", scrape_musees_marseille),
    ]:
        try:
            items = fn()
            print(f"[OK] {name}: {len(items)} éléments")
            all_events.extend(items)
        except Exception as exc:
            print(f"[WARN] {name} en échec: {exc}")

    if SOURCES["rss_exemples"]:
        try:
            rss_items = scrape_rss_feeds(SOURCES["rss_exemples"], default_category="concert")
            print(f"[OK] RSS: {len(rss_items)} éléments")
            all_events.extend(rss_items)
        except Exception as exc:
            print(f"[WARN] RSS en échec: {exc}")

    all_events = deduplicate(all_events)
    export_json(all_events)
    export_csv(all_events)
    print(f"Total exporté: {len(all_events)} événements.")


if __name__ == "__main__":
    main()
