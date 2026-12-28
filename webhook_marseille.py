import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

# L'URL doit être configurée dans GitHub Secrets sous le nom DISCORD_WEBHOOK_URL
WEBHOOK_URL = os.environ["DISCORD_WEBHOOK_URL"]
JSON_FILE = Path("marseille_culture.json")

EMOJIS = {
    "concert": "🎵",
    "theatre": "🎭",
    "musee": "🏛️",
    "spectacle": "✨",
}


def charger_evenements(categorie: str | None = None) -> list[dict]:
    if not JSON_FILE.exists():
        return []
    with open(JSON_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    events = data.get("events", [])
    if categorie:
        cat = categorie.lower().strip()
        events = [e for e in events if e.get("categorie", "").lower() == cat]
    return events


def envoyer_webhook(events: list[dict], titre: str = "Agenda Culturel Marseille", taille_paquet: int = 10) -> None:
    if not events:
        payload = {
            "username": "Marseille Culture",
            "embeds": [
                {
                    "title": titre,
                    "description": "Aucun événement trouvé dans `marseille_culture.json`.",
                    "color": 0x95A5A6,
                }
            ],
        }
        resp = requests.post(WEBHOOK_URL, json=payload, timeout=15)
        resp.raise_for_status()
        print(f"Envoyé avec succès (HTTP {resp.status_code}).")
        return

    # Découpe en paquets pour contourner la limite Discord (25 fields max / embed)
    total = len(events)
    for i in range(0, total, taille_paquet):
        lot = events[i : i + taille_paquet]
        page = (i // taille_paquet) + 1
        nb_pages = (total + taille_paquet - 1) // taille_paquet

        fields = []
        for ev in lot:
            emoji = EMOJIS.get(ev.get("categorie", ""), "📌")
            url = ev.get("url", "")
            lien = f"[Voir la fiche]({url})" if url.startswith("http") else "Lien indisponible"
            fields.append(
                {
                    "name": f"{emoji} {ev.get('titre', 'Sans titre')}"[:256],
                    "value": (
                        f"**Lieu :** {ev.get('lieu', 'Marseille')}\n"
                        f"**Dates :** {ev.get('dates', 'Voir lien')}\n"
                        f"{lien}"
                    )[:1024],
                    "inline": False,
                }
            )

        payload = {
            "username": "Marseille Culture",
            "embeds": [
                {
                    "title": f"{titre} ({page}/{nb_pages})" if nb_pages > 1 else titre,
                    "description": f"{total} événement(s) au total." if page == 1 else "",
                    "color": 0x0E7C7B,
                    "fields": fields,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "footer": {"text": "Agenda Culturel Marseille"},
                }
            ],
        }

        resp = requests.post(WEBHOOK_URL, json=payload, timeout=15)
        resp.raise_for_status()
        print(f"Lot {page}/{nb_pages} envoyé avec succès (HTTP {resp.status_code}).")
        time.sleep(1)  # Petite pause pour éviter le rate-limit Discord


if __name__ == "__main__":
    evenements = charger_evenements()
    envoyer_webhook(evenements, taille_paquet=10)
