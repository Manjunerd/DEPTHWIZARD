"""News provider abstraction. Default: local demo json. Replace `ExternalApiProvider` to go live."""
from __future__ import annotations

import json
import math
from typing import Protocol

from ..config import settings


class NewsProvider(Protocol):
    name: str
    def fetch(self, category: str | None = None, lat: float | None = None, lon: float | None = None, limit: int = 50) -> dict: ...


class LocalJsonProvider:
    name = "local-json (demo)"

    def fetch(self, category=None, lat=None, lon=None, limit=50):
        data = json.loads((settings.demo_dir / "news.json").read_text())
        arts = data["articles"]
        if category and category.lower() != "all":
            arts = [a for a in arts if a["category"].lower() == category.lower()]
        if lat is not None and lon is not None:
            for a in arts:
                a["distance_km"] = round(math.hypot((a["coordinates"]["lat"] - lat) * 111.32, (a["coordinates"]["lon"] - lon) * 105.9), 2)
        arts = sorted(arts, key=lambda a: a["date"], reverse=True)[:limit]
        return {"feed": data["feed"], "demo": True, "note": data["note"], "provider": self.name, "categories": data["categories"], "articles": arts}


class ExternalApiProvider:
    """Skeleton for a real news API (configure NEWS_API_URL / NEWS_API_KEY). Map the response to the article schema
    used by the UI: id, headline, source, date, location, coordinates{lat,lon}, category, summary."""
    name = "external-api"

    def fetch(self, category=None, lat=None, lon=None, limit=50):
        if not (settings.news_api_url and settings.news_api_key):
            raise NotImplementedError("Set NEWS_API_URL and NEWS_API_KEY and implement the response mapping in ExternalApiProvider.fetch")
        raise NotImplementedError("ExternalApiProvider response mapping is not implemented in this prototype")


def get_news(category=None, lat=None, lon=None, limit=50) -> dict:
    prov: NewsProvider = ExternalApiProvider() if settings.news_provider == "api" else LocalJsonProvider()
    try:
        return prov.fetch(category, lat, lon, limit)
    except NotImplementedError as e:
        out = LocalJsonProvider().fetch(category, lat, lon, limit); out["warning"] = f"{e} - showing the demo feed instead."; return out
