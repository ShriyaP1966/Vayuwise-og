#!/usr/bin/env python3
"""Export Hindi and Marathi strings for native-speaker review, and apply a corrected sheet.

    python scripts/i18n_review.py export   # writes docs/translation-review.csv
    python scripts/i18n_review.py apply    # reads it back into web/locales/{hi,mr}.json

The reviewer edits only the "hindi" and "marathi" columns (UTF-8 CSV, opens in Excel or Google
Sheets). Placeholders such as {city} must stay exactly as they are; `apply` refuses a row whose
placeholders differ from the English, then runs the locale tests.
"""

from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCALES = ROOT / "web" / "locales"
SHEET = ROOT / "docs" / "translation-review.csv"
FIELDS = ["key", "context", "english", "hindi", "marathi"]
CONTEXT = {
    "about": "About page",
    "activity": "Activity name",
    "adv": "Health advice",
    "advice": "Advice card",
    "anchor": "Current-reading note",
    "assume": "Shwaas Budget assumptions",
    "budget": "Shwaas Budget",
    "cat": "AQI category",
    "catmean": "AQI category meaning",
    "cityname": "City name",
    "clear": "Clear Hour",
    "compare": "Compare page",
    "cpcb": "CPCB health statement",
    "err": "Error message",
    "faq": "FAQ",
    "footer": "Footer",
    "forecast": "Forecast page",
    "health": "Health Guide",
    "help": "Help and Contact",
    "home": "Home page",
    "how": "How we know",
    "ics": "Calendar export",
    "insight": "Track Record insight",
    "legend": "Chart legend",
    "nav": "Navigation tab",
    "needs": "Needs-a-reading panel",
    "nf": "Page not found",
    "privacy": "Privacy page",
    "profile": "Profile name",
    "reading": "Reading input",
    "rel": "Reliability note",
    "scenario": "Track Record situation",
    "share": "Share card",
    "speak": "Read aloud",
    "stats": "Forecast stats",
    "status": "Status message",
    "table": "Data table",
    "terms": "Terms page",
    "theme": "Theme switch",
    "tier": "Data source chip",
    "track": "Track Record",
    "why": "Why page",
}
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def load(lang: str) -> dict[str, str]:
    data: dict[str, str] = json.loads((LOCALES / f"{lang}.json").read_text(encoding="utf-8"))
    return data


def export() -> None:
    en, hi, mr = load("en"), load("hi"), load("mr")
    with SHEET.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        for key in sorted(en):
            writer.writerow(
                {
                    "key": key,
                    "context": CONTEXT.get(key.split(".")[0], "Other"),
                    "english": en[key],
                    "hindi": hi[key],
                    "marathi": mr[key],
                }
            )
    print(f"wrote {SHEET.relative_to(ROOT)} ({len(en)} strings)")


def apply() -> int:
    en = load("en")
    out = {"hindi": load("hi"), "marathi": load("mr")}
    problems = []
    with SHEET.open(encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            key = row["key"]
            if key not in en:
                problems.append(f"unknown key {key}")
                continue
            want = set(PLACEHOLDER.findall(en[key]))
            for col in ("hindi", "marathi"):
                text = (row.get(col) or "").strip()
                if not text:
                    problems.append(f"{key}: empty {col}")
                elif set(PLACEHOLDER.findall(text)) != want:
                    problems.append(f"{key}: {col} placeholders must be {sorted(want)}")
                else:
                    out[col][key] = text
    if problems:
        print("Not applied:", *problems, sep="\n  ")
        return 1
    for col, lang in (("hindi", "hi"), ("marathi", "mr")):
        path = LOCALES / f"{lang}.json"
        path.write_text(
            json.dumps(dict(sorted(out[col].items())), ensure_ascii=False, indent=1) + "\n",
            encoding="utf-8",
        )
    print("applied; running locale tests")
    return subprocess.call(  # noqa: S603 - fixed arguments: run our own locale tests
        [sys.executable, "-m", "pytest", "-q", str(ROOT / "tests" / "unit" / "test_i18n.py")]
    )


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in {"export", "apply"}:
        sys.exit(__doc__)
    sys.exit(export() if sys.argv[1] == "export" else apply())
