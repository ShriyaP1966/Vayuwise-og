"""Template wording tests: explanations describe the model, never physical causes."""

import json
import re
from pathlib import Path

import pytest

from vayuwise.explain import DRIVER_ORDER
from vayuwise.i18n import (
    ADVICE,
    ADVICE_PROFILES,
    CPCB_HEALTH,
    DRIVER_NAMES,
    EXPLAIN_TEMPLATES,
    Lang,
    advice,
    base_sentence,
    explain_sentence,
)

ROOT = Path(__file__).resolve().parents[2]
CAUSAL_EN = re.compile(r"\b(caused?|causing|due to|because( of)?|leads? to|results? in)\b", re.I)
# Hindi / Marathi causal connectives: "because of / due to".
CAUSAL_INDIC = ("के कारण", "की वजह से", "क्योंकि", "मुळे", "कारणाने", "कारणामुळे")


def test_explanation_templates_have_no_causal_wording() -> None:
    for lang, templates in EXPLAIN_TEMPLATES.items():
        for text in templates.values():
            assert not CAUSAL_EN.search(text), (lang, text)
            assert not any(w in text for w in CAUSAL_INDIC), (lang, text)


def test_frontend_locale_explanations_have_no_causal_wording() -> None:
    for path in (ROOT / "web" / "locales").glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        for key, text in data.items():
            if key.startswith(("why.", "explain.")):
                assert not CAUSAL_EN.search(text), (path.name, key)
                assert not any(w in text for w in CAUSAL_INDIC), (path.name, key)


def test_causal_detector_works() -> None:
    assert CAUSAL_EN.search("AQI rose due to low wind")
    assert CAUSAL_EN.search("Wind caused this")
    assert not CAUSAL_EN.search("Wind lowered the model's forecast")


@pytest.mark.parametrize("lang", list(Lang))
def test_every_language_has_every_key(lang: Lang) -> None:
    assert set(DRIVER_NAMES[lang]) == set(DRIVER_ORDER)
    assert set(EXPLAIN_TEMPLATES[lang]) == set(EXPLAIN_TEMPLATES[Lang.EN])
    assert set(CPCB_HEALTH[lang]) == set(CPCB_HEALTH[Lang.EN])
    for group in ("general", "sensitive"):
        assert set(ADVICE[lang][group]) == set(CPCB_HEALTH[Lang.EN])


def test_sentences() -> None:
    assert explain_sentence(Lang.EN, "wind", -23.4) == (
        "Wind lowered the model's forecast by about 23 AQI points."
    )
    assert "raised" in explain_sentence(Lang.EN, "current_level", 40)
    assert "little difference" in explain_sentence(Lang.EN, "wind", 0.5)
    assert "23" in explain_sentence(Lang.HI, "wind", -23.4)
    s = base_sentence(Lang.EN, "reading", 180.2, -3.4)
    assert "the current reading, 180 AQI" in s and "-3" in s
    assert "नेहमीची" in base_sentence(Lang.MR, "typical", 90, 2)


def test_advice_groups() -> None:
    assert advice(Lang.EN, "child", "poor") == ADVICE[Lang.EN]["sensitive"]["poor"]
    assert advice(Lang.EN, "runner", "poor") == ADVICE[Lang.EN]["general"]["poor"]
    assert set(ADVICE_PROFILES) == {"runner", "commuter", "child", "elder", "asthma"}


LOCALES = ROOT / "web" / "locales"
# Strings that are names or acronyms and may legitimately equal the English text.
SAME_AS_ENGLISH_OK = re.compile(
    r"^(AQI|Vayuwise|PromptWars x UDTech India 2026\.|track\.model|health\.range)$"
)


def _load(lang: str) -> dict[str, str]:
    data: dict[str, str] = json.loads((LOCALES / f"{lang}.json").read_text(encoding="utf-8"))
    return data


@pytest.mark.parametrize("lang", ["hi", "mr"])
def test_locale_has_every_key_and_is_translated(lang: str) -> None:
    en, other = _load("en"), _load(lang)
    assert set(other) == set(en), sorted(set(en) ^ set(other))
    untranslated = [
        k
        for k, v in other.items()
        if v == en[k] and not SAME_AS_ENGLISH_OK.match(v) and not SAME_AS_ENGLISH_OK.match(k)
    ]
    assert not untranslated, untranslated


@pytest.mark.parametrize("lang", ["en", "hi", "mr"])
def test_locale_placeholders_match_english(lang: str) -> None:
    en, other = _load("en"), _load(lang)
    for k, v in en.items():
        assert set(re.findall(r"\{(\w+)\}", v)) == set(re.findall(r"\{(\w+)\}", other[k])), (
            lang,
            k,
        )


def test_frontend_uses_only_defined_keys() -> None:
    en = _load("en")
    js = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "web" / "js").glob("*.js"))
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    used = set(re.findall(r'\bt\("([^"]+)"', js)) | set(re.findall(r'data-i18n="([^"]+)"', html))
    missing = sorted(k for k in used if not k.endswith(".") and k not in en)
    assert not missing, missing
