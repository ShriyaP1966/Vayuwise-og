#!/usr/bin/env python3
"""Check every link in web/index.html.

    python scripts/check_links.py

Internal links (#/route) must match a page section; external links must answer with a 2xx/3xx
status (some sites refuse automated HEAD requests, so GET with a browser-like agent is used) and
open safely with rel="noopener noreferrer".
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
UA = {"User-Agent": "Mozilla/5.0 (Vayuwise link check)"}
# Sites that block automated clients outright; checked only for safe markup.
BOT_WALLS = ("linkedin.com", "instagram.com")


def main() -> int:
    pages = set(re.findall(r'data-page="([a-z]+)"', HTML))
    failures = []
    for tag in re.findall(r"<a\b[^>]*>", HTML):
        href = re.search(r'href="([^"]+)"', tag)
        if not href:
            continue
        url = href.group(1)
        if url.startswith("#"):
            route = url.removeprefix("#/").split("?")[0] or "home"
            ok = url == "#main" or route in pages
            print(("ok  " if ok else "FAIL"), url)
            if not ok:
                failures.append(url)
            continue
        if url.startswith("mailto:"):
            print("ok  ", url)
            continue
        if 'rel="noopener noreferrer"' not in tag or 'target="_blank"' not in tag:
            failures.append(f"{url} (unsafe rel/target)")
        if any(b in url for b in BOT_WALLS):
            print("skip", url, "(blocks automated requests; markup checked)")
            continue
        try:
            r = httpx.get(url, headers=UA, timeout=30, follow_redirects=True)
            ok = r.status_code < 400
            print(("ok  " if ok else "FAIL"), r.status_code, url)
        except httpx.HTTPError as exc:
            ok = False
            print("FAIL", type(exc).__name__, url)
        if not ok:
            failures.append(url)
    print(f"\n{len(failures)} problem(s)", *failures, sep="\n")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
