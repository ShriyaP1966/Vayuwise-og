"""Fixed text templates (English, Hindi, Marathi). No free-text generation.

Explanation sentences describe what the model did ("raised the model's forecast"), never
physical causes; tests/unit/test_i18n.py rejects causal wording.
"""

from __future__ import annotations

from enum import StrEnum


class Lang(StrEnum):
    """Supported languages: English, Hindi and Marathi."""

    EN = "en"
    HI = "hi"
    MR = "mr"


DRIVER_NAMES: dict[Lang, dict[str, str]] = {
    Lang.EN: {
        "current_level": "The current AQI reading",
        "typical": "What is typical for this city, season and hour",
        "wind": "Wind",
        "humidity_rain": "Humidity and rain",
        "temperature_sun": "Temperature and sunlight",
        "time_of_day": "Time of day",
        "festival_season": "Festival and crop-burning season",
    },
    Lang.HI: {
        "current_level": "मौजूदा AQI रीडिंग",
        "typical": "इस शहर, मौसम और समय का सामान्य स्तर",
        "wind": "हवा",
        "humidity_rain": "नमी और बारिश",
        "temperature_sun": "तापमान और धूप",
        "time_of_day": "दिन का समय",
        "festival_season": "त्योहार और पराली जलाने का मौसम",
    },
    Lang.MR: {
        "current_level": "सध्याचे AQI वाचन",
        "typical": "या शहरासाठी, ऋतूसाठी आणि वेळेसाठी नेहमीची पातळी",
        "wind": "वारा",
        "humidity_rain": "आर्द्रता आणि पाऊस",
        "temperature_sun": "तापमान आणि सूर्यप्रकाश",
        "time_of_day": "दिवसाची वेळ",
        "festival_season": "सण आणि पीक-अवशेष जाळण्याचा हंगाम",
    },
}

EXPLAIN_TEMPLATES: dict[Lang, dict[str, str]] = {
    Lang.EN: {
        "up": "{driver} raised the model's forecast by about {points} AQI points.",
        "down": "{driver} lowered the model's forecast by about {points} AQI points.",
        "flat": "{driver} made little difference to the model's forecast.",
        "base": (
            "Starting point: {kind}, {start} AQI. The model's average adjustment is {adj:+d} "
            "AQI points, and the drivers below adjust it further."
        ),
        "kind_reading": "the current reading",
        "kind_typical": "the typical level for this city, month and hour",
    },
    Lang.HI: {
        "up": "{driver} ने मॉडल के पूर्वानुमान को लगभग {points} AQI अंक बढ़ाया।",
        "down": "{driver} ने मॉडल के पूर्वानुमान को लगभग {points} AQI अंक घटाया।",
        "flat": "{driver} से मॉडल के पूर्वानुमान में खास बदलाव नहीं हुआ।",
        "base": (
            "शुरुआती बिंदु: {kind}, {start} AQI। मॉडल का औसत समायोजन {adj:+d} AQI अंक है, और "
            "नीचे दिए कारक इसे और बदलते हैं।"
        ),
        "kind_reading": "मौजूदा रीडिंग",
        "kind_typical": "इस शहर, महीने और समय का सामान्य स्तर",
    },
    Lang.MR: {
        "up": "{driver} या घटकाने मॉडेलचा अंदाज सुमारे {points} AQI अंकांनी वाढवला.",
        "down": "{driver} या घटकाने मॉडेलचा अंदाज सुमारे {points} AQI अंकांनी कमी केला.",
        "flat": "{driver} या घटकाने मॉडेलच्या अंदाजात फारसा फरक केला नाही.",
        "base": (
            "सुरुवातीचा बिंदू: {kind}, {start} AQI. मॉडेलचे सरासरी समायोजन {adj:+d} AQI अंक आहे, "
            "आणि खालील घटक त्यात आणखी बदल करतात."
        ),
        "kind_reading": "सध्याचे वाचन",
        "kind_typical": "या शहरासाठी, महिन्यासाठी आणि वेळेसाठी नेहमीची पातळी",
    },
}

FLAT_THRESHOLD = 2.0  # AQI points


def explain_sentence(lang: Lang, driver: str, points: float) -> str:
    """Plain-language sentence for one driver's signed contribution (AQI points)."""
    t = EXPLAIN_TEMPLATES[lang]
    name = DRIVER_NAMES[lang][driver]
    if abs(points) < FLAT_THRESHOLD:
        return t["flat"].format(driver=name)
    key = "up" if points > 0 else "down"
    return t[key].format(driver=name, points=round(abs(points)))


def base_sentence(lang: Lang, kind: str, start: float, adjustment: float) -> str:
    """Sentence describing the starting point ("reading" or "typical") and average adjustment."""
    t = EXPLAIN_TEMPLATES[lang]
    return t["base"].format(kind=t[f"kind_{kind}"], start=round(start), adj=round(adjustment))


# CPCB "possible health impacts" per AQI category (CPCB National AQI, 2014). Hindi and
# Marathi are our translations.
CPCB_HEALTH: dict[Lang, dict[str, str]] = {
    Lang.EN: {
        "good": "Minimal impact.",
        "satisfactory": "May cause minor breathing discomfort to sensitive people.",
        "moderate": (
            "May cause breathing discomfort to people with lung disease such as asthma, and "
            "discomfort to people with heart disease, children and older adults."
        ),
        "poor": (
            "May cause breathing discomfort to people on prolonged exposure, and discomfort "
            "to people with heart disease."
        ),
        "very_poor": (
            "May cause respiratory illness to people on prolonged exposure. Effect may be more "
            "pronounced in people with lung and heart diseases."
        ),
        "severe": (
            "May cause respiratory effects even on healthy people, and serious health impacts "
            "on people with lung or heart diseases. Effects may be felt even during light "
            "physical activity."
        ),
    },
    Lang.HI: {
        "good": "न्यूनतम प्रभाव।",
        "satisfactory": "संवेदनशील लोगों को सांस लेने में हल्की तकलीफ हो सकती है।",
        "moderate": (
            "अस्थमा जैसी फेफड़ों की बीमारी वाले लोगों को सांस लेने में तकलीफ, और हृदय रोगियों, "
            "बच्चों व बुज़ुर्गों को असुविधा हो सकती है।"
        ),
        "poor": (
            "लंबे समय तक संपर्क में रहने पर सांस लेने में तकलीफ, और हृदय रोगियों को असुविधा हो "
            "सकती है।"
        ),
        "very_poor": (
            "लंबे समय तक संपर्क में रहने पर सांस की बीमारी हो सकती है। फेफड़ों और हृदय रोग वाले "
            "लोगों पर असर अधिक हो सकता है।"
        ),
        "severe": (
            "स्वस्थ लोगों पर भी सांस संबंधी असर, और फेफड़ों या हृदय रोग वाले लोगों पर गंभीर असर "
            "हो सकता है। हल्की शारीरिक गतिविधि में भी असर महसूस हो सकता है।"
        ),
    },
    Lang.MR: {
        "good": "किमान परिणाम.",
        "satisfactory": "संवेदनशील लोकांना श्वास घेताना थोडा त्रास होऊ शकतो.",
        "moderate": (
            "दम्यासारखे फुफ्फुसाचे आजार असलेल्यांना श्वास घेताना त्रास, आणि हृदयरोगी, मुले व "
            "ज्येष्ठांना अस्वस्थता जाणवू शकते."
        ),
        "poor": (
            "दीर्घकाळ संपर्कात राहिल्यास श्वास घेताना त्रास, आणि हृदयरोग्यांना अस्वस्थता होऊ शकते."
        ),
        "very_poor": (
            "दीर्घकाळ संपर्कात राहिल्यास श्वसनाचा आजार होऊ शकतो. फुफ्फुस व हृदयरोग असलेल्यांवर "
            "परिणाम अधिक दिसू शकतो."
        ),
        "severe": (
            "निरोगी लोकांवरही श्वसनावर परिणाम, आणि फुफ्फुस किंवा हृदयरोग असलेल्यांवर गंभीर "
            "परिणाम होऊ शकतो. हलक्या शारीरिक हालचालीतही परिणाम जाणवू शकतो."
        ),
    },
}

# Our rule-based activity suggestions per category for two groups (not medical advice).
ADVICE: dict[Lang, dict[str, dict[str, str]]] = {
    Lang.EN: {
        "general": {
            "good": "A good time for outdoor activity.",
            "satisfactory": "Fine for outdoor activity.",
            "moderate": "Fine for most people; consider lighter or shorter outdoor exercise.",
            "poor": "Cut down on long or hard outdoor exercise; use the Clear Hour.",
            "very_poor": "Avoid long outdoor exertion; consider moving exercise indoors.",
            "severe": "Avoid outdoor physical activity, even light activity.",
        },
        "sensitive": {
            "good": "A good time for outdoor activity.",
            "satisfactory": "Generally fine; very sensitive people may prefer lighter activity.",
            "moderate": "Prefer lighter, shorter outdoor activity and watch for symptoms.",
            "poor": "Avoid long outdoor exertion; prefer indoor activity.",
            "very_poor": "Avoid outdoor exertion; stay indoors where possible.",
            "severe": "Avoid going outdoors for activity; stay indoors where possible.",
        },
    },
    Lang.HI: {
        "general": {
            "good": "बाहर की गतिविधि के लिए अच्छा समय।",
            "satisfactory": "बाहर की गतिविधि के लिए ठीक है।",
            "moderate": "अधिकतर लोगों के लिए ठीक; व्यायाम हल्का या छोटा रखने पर विचार करें।",
            "poor": "लंबा या भारी बाहरी व्यायाम कम करें; Clear Hour चुनें।",
            "very_poor": "लंबे समय तक बाहर मेहनत से बचें; व्यायाम घर के अंदर करने पर विचार करें।",
            "severe": "बाहर शारीरिक गतिविधि से बचें, हल्की गतिविधि से भी।",
        },
        "sensitive": {
            "good": "बाहर की गतिविधि के लिए अच्छा समय।",
            "satisfactory": "सामान्यतः ठीक; बहुत संवेदनशील लोग हल्की गतिविधि चुन सकते हैं।",
            "moderate": "हल्की, छोटी बाहरी गतिविधि चुनें और लक्षणों पर ध्यान दें।",
            "poor": "लंबे समय तक बाहर मेहनत से बचें; घर के अंदर की गतिविधि चुनें।",
            "very_poor": "बाहर मेहनत से बचें; जहाँ संभव हो घर के अंदर रहें।",
            "severe": "गतिविधि के लिए बाहर जाने से बचें; जहाँ संभव हो घर के अंदर रहें।",
        },
    },
    Lang.MR: {
        "general": {
            "good": "बाहेरील हालचालींसाठी चांगली वेळ.",
            "satisfactory": "बाहेरील हालचालींसाठी ठीक आहे.",
            "moderate": "बहुतेकांसाठी ठीक; व्यायाम हलका किंवा कमी वेळेचा ठेवण्याचा विचार करा.",
            "poor": "दीर्घ किंवा जड बाहेरील व्यायाम कमी करा; Clear Hour निवडा.",
            "very_poor": "बाहेर दीर्घ श्रम टाळा; व्यायाम घरात करण्याचा विचार करा.",
            "severe": "बाहेरील शारीरिक हालचाल टाळा, हलकी हालचालसुद्धा.",
        },
        "sensitive": {
            "good": "बाहेरील हालचालींसाठी चांगली वेळ.",
            "satisfactory": "सामान्यतः ठीक; अतिसंवेदनशील लोक हलकी हालचाल निवडू शकतात.",
            "moderate": "हलकी, कमी वेळेची बाहेरील हालचाल निवडा आणि लक्षणांकडे लक्ष द्या.",
            "poor": "बाहेर दीर्घ श्रम टाळा; घरातील हालचाल निवडा.",
            "very_poor": "बाहेर श्रम टाळा; शक्य तिथे घरात राहा.",
            "severe": "हालचालीसाठी बाहेर जाणे टाळा; शक्य तिथे घरात राहा.",
        },
    },
}

SENSITIVE_PROFILES = frozenset({"child", "elder", "asthma"})
ADVICE_PROFILES = ("runner", "commuter", "child", "elder", "asthma")


def advice(lang: Lang, profile: str, category: str) -> str:
    """Activity advice for a language, profile and AQI category."""
    group = "sensitive" if profile in SENSITIVE_PROFILES else "general"
    return ADVICE[lang][group][category]
