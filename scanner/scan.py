"""Skaner: pobiera kanały z sources.json i zapisuje oferty w Supabase.

Uruchamiany przez GitHub Actions co kilkanaście minut.
Wymaga zmiennych środowiskowych (sekrety GitHuba):
  SUPABASE_URL, SUPABASE_SERVICE_KEY
Opcjonalnie: USER_AGENT, RESPECT_ROBOTS (domyślnie 1)
"""
import json
import os
import sys
import urllib.robotparser
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from parsing import parse_feed  # noqa: E402

USER_AGENT = os.environ.get("USER_AGENT") or "LowcaOkazji/1.0 (+kontakt: ustaw-swoj-adres@example.com)"
RESPECT_ROBOTS = os.environ.get("RESPECT_ROBOTS", "1") == "1"
SOURCES_FILE = Path(os.environ.get("SOURCES_FILE", Path(__file__).with_name("sources.json")))


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def robots_allows(url: str) -> bool:
    if not RESPECT_ROBOTS:
        return True
    parts = urlsplit(url)
    try:
        r = httpx.get(f"{parts.scheme}://{parts.netloc}/robots.txt",
                      headers={"User-Agent": USER_AGENT}, timeout=15, follow_redirects=True)
        if r.status_code >= 400:
            return True
        rp = urllib.robotparser.RobotFileParser()
        rp.parse(r.text.splitlines())
        return rp.can_fetch(USER_AGENT, url)
    except httpx.HTTPError:
        return True


def fetch(url: str) -> bytes:
    r = httpx.get(url, headers={"User-Agent": USER_AGENT,
                                "Accept": "application/rss+xml, application/xml, text/xml, */*"},
                  timeout=30, follow_redirects=True)
    r.raise_for_status()
    return r.content


class Supabase:
    def __init__(self, url: str, key: str):
        self.base = url.rstrip("/") + "/rest/v1"
        self.headers = {"apikey": key, "Content-Type": "application/json"}
        if not key.startswith("sb_"):  # nowe klucze sb_secret_ idą tylko w nagłówku apikey
            self.headers["Authorization"] = f"Bearer {key}"

    def upsert_deals(self, rows: list[dict]) -> None:
        if not rows:
            return
        r = httpx.post(f"{self.base}/deals?on_conflict=source,ext_id", json=rows, timeout=60,
                       headers={**self.headers, "Prefer": "resolution=merge-duplicates,return=minimal"})
        r.raise_for_status()

    def log_scan(self, source: str, ok: bool, items: int, error: str | None) -> None:
        r = httpx.post(f"{self.base}/scans", timeout=30,
                       json={"source": source, "ok": ok, "items": items, "error": error},
                       headers={**self.headers, "Prefer": "return=minimal"})
        r.raise_for_status()


def to_rows(deals: list[dict]) -> list[dict]:
    seen, rows = set(), []
    stamp = now_iso()
    for d in deals:
        key = (d["source"], d["ext_id"])
        if key in seen:
            continue
        seen.add(key)
        rows.append({**d, "last_seen": stamp})
    return rows


def main() -> int:
    url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SERVICE_KEY")
    if not url or not key:
        print("Brak SUPABASE_URL lub SUPABASE_SERVICE_KEY (sekrety GitHuba).")
        return 2
    db = Supabase(url, key)
    sources = [s for s in json.loads(SOURCES_FILE.read_text(encoding="utf-8")) if s.get("enabled", True)]
    failures = 0
    for src in sources:
        name = src["name"]
        try:
            if not robots_allows(src["url"]):
                raise RuntimeError("robots.txt zabrania pobierania tego adresu")
            rows = to_rows(parse_feed(fetch(src["url"]), name))
            db.upsert_deals(rows)
            db.log_scan(name, True, len(rows), None)
            with_disc = sum(1 for r in rows if r["discount"] is not None)
            print(f"{name}: {len(rows)} wpisów, z rabatem: {with_disc}")
        except Exception as e:  # noqa: BLE001 - błąd jednego źródła nie zatrzymuje reszty
            failures += 1
                        body = getattr(getattr(e, "response", None), "text", "")
            msg = f"{type(e).__name__}: {e} {body}"[:600]
            print(f"{name}: BŁĄD {msg}")
            try:
                db.log_scan(name, False, 0, msg)
            except Exception:  # noqa: BLE001
                pass
    return 1 if failures == len(sources) else 0


if __name__ == "__main__":
    sys.exit(main())
