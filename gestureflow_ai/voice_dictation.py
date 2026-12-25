"""OpenWhispr-compatible voice dictation, transcript cleanup, and Windows typing."""

from __future__ import annotations

import ctypes
import math
import os
import re
import sys
import threading
from ctypes import wintypes
from pathlib import Path

from gestureflow_ai.paths import get_app_root

# OpenWhispr waveform perceptual curve (from OpenWhispr waveformMath.ts)
WAVEFORM_LEVEL_GAIN = 8.0
WAVEFORM_LEVEL_EXPONENT = 0.75
DICTATION_SILENCE_TIMEOUT_SECONDS = 6.0
DEFAULT_WISPR_LANGUAGE = "en"

WISPR_LANGUAGE_MODES: dict[str, tuple[str | None, str, str]] = {
    "en": (
        "en",
        "English (IN / Global)",
        "Hey, my name is Dhruv Gautam, creator of GestureFlow AI and OpenWhispr.",
    ),
    "hinglish": (
        None,
        "Hinglish (Hindi + English)",
        "नमस्ते Dhruv Gautam GestureFlow AI OpenWhispr",
    ),
    "hi": (
        "hi",
        "हिन्दी (Proper Hindi)",
        "नमस्ते, मेरा नाम ध्रुव गौतम है। यह शुद्ध हिन्दी देवनागरी है।",
    ),
    "bn": (
        "bn",
        "বাংলা (Bengali)",
        "নমস্কার Dhruv Gautam GestureFlow AI OpenWhispr",
    ),
    "ta": (
        "ta",
        "தமிழ் (Tamil)",
        "நமஸ்தே Dhruv Gautam GestureFlow AI OpenWhispr",
    ),
    "te": (
        "te",
        "తెలుగు (Telugu)",
        "నమస్కారం Dhruv Gautam GestureFlow AI OpenWhispr",
    ),
    "mr": (
        "mr",
        "मराठी (Marathi)",
        "नमस्कार Dhruv Gautam GestureFlow AI OpenWhispr",
    ),
    "pa": (
        "pa",
        "ਪੰਜਾਬੀ (Punjabi)",
        "ਸਤ ਸ੍ਰੀ ਅਕਾਲ, Dhruv Gautam, GestureFlow AI ਅਤੇ OpenWhispr।",
    ),
    "gu": (
        "gu",
        "ગુજરાતી (Gujarati)",
        "નમસ્તે, Dhruv Gautam, GestureFlow AI અને OpenWhispr.",
    ),
    "kn": (
        "kn",
        "ಕನ್ನಡ (Kannada)",
        "ನಮಸ್ಕಾರ, Dhruv Gautam, GestureFlow AI ಮತ್ತು OpenWhispr.",
    ),
    "ml": (
        "ml",
        "മലയാളം (Malayalam)",
        "നമസ്കാരം, Dhruv Gautam, GestureFlow AI, OpenWhispr.",
    ),
    "ne": (
        "ne",
        "नेपाली (Nepali)",
        "नमस्ते, Dhruv Gautam, GestureFlow AI र OpenWhispr।",
    ),
    "ur": (
        "ur",
        "اردو (Urdu)",
        "آداب Dhruv Gautam GestureFlow AI OpenWhispr",
    ),
    "ar": (
        "ar",
        "العربية (Arabic)",
        "مرحبا Dhruv Gautam GestureFlow AI OpenWhispr",
    ),
    "es": (
        "es",
        "Español (Spanish)",
        "Hola, mi nombre es Dhruv Gautam, creador de GestureFlow AI y OpenWhispr.",
    ),
    "fr": (
        "fr",
        "Français (French)",
        "Bonjour, je m'appelle Dhruv Gautam, créateur de GestureFlow AI et OpenWhispr.",
    ),
    "de": (
        "de",
        "Deutsch (German)",
        "Hallo, ich bin Dhruv Gautam, Ersteller von GestureFlow AI und OpenWhispr.",
    ),
    "pt": (
        "pt",
        "Português (Portuguese)",
        "Olá, meu nome é Dhruv Gautam, criador do GestureFlow AI e OpenWhispr.",
    ),
    "it": (
        "it",
        "Italiano (Italian)",
        "Ciao, sono Dhruv Gautam, creatore di GestureFlow AI e OpenWhispr.",
    ),
    "nl": (
        "nl",
        "Nederlands (Dutch)",
        "Hallo, ik ben Dhruv Gautam, maker van GestureFlow AI en OpenWhispr.",
    ),
    "ru": (
        "ru",
        "Русский (Russian)",
        "Привет, Dhruv Gautam, создатель GestureFlow AI и OpenWhispr.",
    ),
    "uk": (
        "uk",
        "Українська (Ukrainian)",
        "Привіт, Dhruv Gautam, творець GestureFlow AI та OpenWhispr.",
    ),
    "pl": (
        "pl",
        "Polski (Polish)",
        "Cześć, jestem Dhruv Gautam, twórca GestureFlow AI i OpenWhispr.",
    ),
    "tr": (
        "tr",
        "Türkçe (Turkish)",
        "Merhaba, Dhruv Gautam, GestureFlow AI ve OpenWhispr yaratıcısı.",
    ),
    "fa": (
        "fa",
        "فارسی (Persian / Farsi)",
        "سلام، Dhruv Gautam، سازنده GestureFlow AI و OpenWhispr.",
    ),
    "ja": (
        "ja",
        "日本語 (Japanese)",
        "こんにちは、Dhruv Gautam、GestureFlow AIとOpenWhisprの作成者です。",
    ),
    "ko": (
        "ko",
        "한국어 (Korean)",
        "안녕하세요, Dhruv Gautam, GestureFlow AI와 OpenWhispr의 제작자입니다.",
    ),
    "zh": (
        "zh",
        "中文 (Chinese Mandarin)",
        "你好，Dhruv Gautam，GestureFlow AI和OpenWhispr的创建者。",
    ),
    "vi": (
        "vi",
        "Tiếng Việt (Vietnamese)",
        "Xin chào, tôi là Dhruv Gautam, tác giả của GestureFlow AI và OpenWhispr.",
    ),
    "th": (
        "th",
        "ไทย (Thai)",
        "สวัสดี Dhruv Gautam ผู้สร้าง GestureFlow AI และ OpenWhispr",
    ),
    "id": (
        "id",
        "Bahasa Indonesia (Indonesian)",
        "Halo, nama saya Dhruv Gautam, pembuat GestureFlow AI dan OpenWhispr.",
    ),
    "ms": (
        "ms",
        "Bahasa Melayu (Malay)",
        "Hai, nama saya Dhruv Gautam, pencipta GestureFlow AI dan OpenWhispr.",
    ),
    "tl": (
        "tl",
        "Tagalog (Filipino)",
        "Kumusta, ako si Dhruv Gautam, lumikha ng GestureFlow AI at OpenWhispr.",
    ),
    "sv": (
        "sv",
        "Svenska (Swedish)",
        "Hej, jag heter Dhruv Gautam, skapare av GestureFlow AI och OpenWhispr.",
    ),
    "no": (
        "no",
        "Norsk (Norwegian)",
        "Hei, jeg heter Dhruv Gautam, skaper av GestureFlow AI og OpenWhispr.",
    ),
    "da": (
        "da",
        "Dansk (Danish)",
        "Hej, jeg hedder Dhruv Gautam, skaber af GestureFlow AI og OpenWhispr.",
    ),
    "fi": (
        "fi",
        "Suomi (Finnish)",
        "Hei, olen Dhruv Gautam, GestureFlow AI:n ja OpenWhisprin tekijä.",
    ),
    "el": (
        "el",
        "Ελληνικά (Greek)",
        "Γεια σας, είμαι ο Dhruv Gautam, δημιουργός του GestureFlow AI και OpenWhispr.",
    ),
    "he": (
        "he",
        "עברית (Hebrew)",
        "שלום, אני Dhruv Gautam, היוצר של GestureFlow AI ו-OpenWhispr.",
    ),
    "ro": (
        "ro",
        "Română (Romanian)",
        "Salut, sunt Dhruv Gautam, creatorul GestureFlow AI și OpenWhispr.",
    ),
    "sw": (
        "sw",
        "Kiswahili (Swahili)",
        "Habari, mimi ni Dhruv Gautam, mtengenezaji wa GestureFlow AI na OpenWhispr.",
    ),
    "af": ("af", "Afrikaans", "Hallo, ek is Dhruv Gautam, GestureFlow AI en OpenWhispr."),
    "am": ("am", "አማርኛ (Amharic)", "ሰላም Dhruv Gautam GestureFlow AI OpenWhispr"),
    "as": ("as", "অসমীয়া (Assamese)", "নমস্কাৰ Dhruv Gautam GestureFlow AI OpenWhispr"),
    "az": ("az", "Azərbaycanca (Azerbaijani)", "Salam, Dhruv Gautam, GestureFlow AI və OpenWhispr."),
    "ba": ("ba", "Башҡортса (Bashkir)", "Сәләм Dhruv Gautam GestureFlow AI OpenWhispr"),
    "be": ("be", "Беларуская (Belarusian)", "Прывітанне, Dhruv Gautam, GestureFlow AI і OpenWhispr."),
    "bg": ("bg", "Български (Bulgarian)", "Здравейте, Dhruv Gautam, GestureFlow AI и OpenWhispr."),
    "bo": ("bo", "བོད་ཡིག (Tibetan)", "བཀྲ་ཤིས་བདེ་ལེགས Dhruv Gautam GestureFlow AI OpenWhispr"),
    "br": ("br", "Brezhoneg (Breton)", "Demat, Dhruv Gautam, GestureFlow AI hag OpenWhispr."),
    "bs": ("bs", "Bosanski (Bosnian)", "Zdravo, ja sam Dhruv Gautam, GestureFlow AI i OpenWhispr."),
    "ca": ("ca", "Català (Catalan)", "Hola, sóc Dhruv Gautam, GestureFlow AI i OpenWhispr."),
    "cs": ("cs", "Čeština (Czech)", "Ahoj, jsem Dhruv Gautam, GestureFlow AI a OpenWhispr."),
    "cy": ("cy", "Cymraeg (Welsh)", "Helo, Dhruv Gautam, GestureFlow AI ac OpenWhispr."),
    "et": ("et", "Eesti (Estonian)", "Tere, olen Dhruv Gautam, GestureFlow AI ja OpenWhispr."),
    "eu": ("eu", "Euskara (Basque)", "Kaixo, Dhruv Gautam naiz, GestureFlow AI eta OpenWhispr."),
    "fo": ("fo", "Føroyskt (Faroese)", "Halló, Dhruv Gautam, GestureFlow AI og OpenWhispr."),
    "gl": ("gl", "Galego (Galician)", "Ola, son Dhruv Gautam, GestureFlow AI e OpenWhispr."),
    "ha": ("ha", "Hausa", "Sannu, ni ne Dhruv Gautam, GestureFlow AI da OpenWhispr."),
    "haw": ("haw", "ʻŌlelo Hawaiʻi (Hawaiian)", "Aloha, Dhruv Gautam, GestureFlow AI a me OpenWhispr."),
    "hr": ("hr", "Hrvatski (Croatian)", "Bok, ja sam Dhruv Gautam, GestureFlow AI i OpenWhispr."),
    "ht": ("ht", "Kreyòl Ayisyen (Haitian Creole)", "Bonjou, mwen se Dhruv Gautam, GestureFlow AI ak OpenWhispr."),
    "hu": ("hu", "Magyar (Hungarian)", "Szia, Dhruv Gautam vagyok, GestureFlow AI és OpenWhispr."),
    "hy": ("hy", "Հայերեն (Armenian)", "Բարև, Dhruv Gautam, GestureFlow AI և OpenWhispr:"),
    "is": ("is", "Íslenska (Icelandic)", "Halló, ég er Dhruv Gautam, GestureFlow AI og OpenWhispr."),
    "jw": ("jw", "Basa Jawa (Javanese)", "Halo, aku Dhruv Gautam, GestureFlow AI lan OpenWhispr."),
    "ka": ("ka", "ქართული (Georgian)", "გამარჯობა, Dhruv Gautam, GestureFlow AI და OpenWhispr."),
    "kk": ("kk", "Қазақша (Kazakh)", "Сәлем, Dhruv Gautam, GestureFlow AI және OpenWhispr."),
    "km": ("km", "ភាសាខ្មែរ (Khmer)", "សួស្តី Dhruv Gautam GestureFlow AI OpenWhispr"),
    "la": ("la", "Latina (Latin)", "Salve, sum Dhruv Gautam, GestureFlow AI et OpenWhispr."),
    "lb": ("lb", "Lëtzebuergesch (Luxembourgish)", "Moien, ech sinn Dhruv Gautam, GestureFlow AI an OpenWhispr."),
    "ln": ("ln", "Lingála (Lingala)", "Mbote, nazali Dhruv Gautam, GestureFlow AI na OpenWhispr."),
    "lo": ("lo", "ລາວ (Lao)", "ສະບາຍດີ Dhruv Gautam GestureFlow AI OpenWhispr"),
    "lt": ("lt", "Lietuvių (Lithuanian)", "Labas, aš esu Dhruv Gautam, GestureFlow AI ir OpenWhispr."),
    "lv": ("lv", "Latviešu (Latvian)", "Sveiki, es esmu Dhruv Gautam, GestureFlow AI un OpenWhispr."),
    "mg": ("mg", "Malagasy", "Salama, izaho dia Dhruv Gautam, GestureFlow AI sy OpenWhispr."),
    "mi": ("mi", "Te Reo Māori (Maori)", "Kia ora, ko Dhruv Gautam ahau, GestureFlow AI me OpenWhispr."),
    "mk": ("mk", "Македонски (Macedonian)", "Здраво, јас сум Dhruv Gautam, GestureFlow AI и OpenWhispr."),
    "mn": ("mn", "Монгол (Mongolian)", "Сайн байна уу, Dhruv Gautam, GestureFlow AI ба OpenWhispr."),
    "mt": ("mt", "Malti (Maltese)", "Bonġu, jiena Dhruv Gautam, GestureFlow AI u OpenWhispr."),
    "my": ("my", "မြန်မာ (Burmese)", "မင်္ဂလာပါ Dhruv Gautam GestureFlow AI OpenWhispr"),
    "nn": ("nn", "Nynorsk (Norwegian Nynorsk)", "Hei, eg heiter Dhruv Gautam, GestureFlow AI og OpenWhispr."),
    "oc": ("oc", "Occitan", "Adieu, soi Dhruv Gautam, GestureFlow AI e OpenWhispr."),
    "ps": ("ps", "پښتو (Pashto)", "سلام Dhruv Gautam GestureFlow AI OpenWhispr"),
    "sa": ("sa", "संस्कृतम् (Sanskrit)", "नमस्ते, अहं ध्रुव गौतमः, GestureFlow AI OpenWhispr च।"),
    "sd": ("sd", "سنڌي (Sindhi)", "سلام Dhruv Gautam GestureFlow AI OpenWhispr"),
    "si": ("si", "සිංහල (Sinhala)", "ආයුබෝවන් Dhruv Gautam GestureFlow AI OpenWhispr"),
    "sk": ("sk", "Slovenčina (Slovak)", "Ahoj, som Dhruv Gautam, GestureFlow AI a OpenWhispr."),
    "sl": ("sl", "Slovenščina (Slovenian)", "Živjo, sem Dhruv Gautam, GestureFlow AI in OpenWhispr."),
    "sn": ("sn", "chiShona (Shona)", "Mhoro, ndini Dhruv Gautam, GestureFlow AI neOpenWhispr."),
    "so": ("so", "Soomaali (Somali)", "Salaan, waxaan ahay Dhruv Gautam, GestureFlow AI iyo OpenWhispr."),
    "sq": ("sq", "Shqip (Albanian)", "Përshëndetje, unë jam Dhruv Gautam, GestureFlow AI dhe OpenWhispr."),
    "sr": ("sr", "Српски (Serbian)", "Здраво, ја сам Dhruv Gautam, GestureFlow AI и OpenWhispr."),
    "su": ("su", "Basa Sunda (Sundanese)", "Halo, abdi Dhruv Gautam, GestureFlow AI sareng OpenWhispr."),
    "tg": ("tg", "Тоҷикӣ (Tajik)", "Салом, ман Dhruv Gautam, GestureFlow AI ва OpenWhispr."),
    "tk": ("tk", "Türkmençe (Turkmen)", "Salam, men Dhruv Gautam, GestureFlow AI we OpenWhispr."),
    "tt": ("tt", "Татарча (Tatar)", "Сәлам, мин Dhruv Gautam, GestureFlow AI һәм OpenWhispr."),
    "uz": ("uz", "Oʻzbekcha (Uzbek)", "Salom, men Dhruv Gautam, GestureFlow AI va OpenWhispr."),
    "yi": ("yi", "ייִדיש (Yiddish)", "שלום, איך בין Dhruv Gautam, GestureFlow AI און OpenWhispr."),
    "yo": ("yo", "Yorùbá (Yoruba)", "Báwo ni, èmi ni Dhruv Gautam, GestureFlow AI àti OpenWhispr."),
    "yue": ("yue", "粵語 (Cantonese)", "你好，我係 Dhruv Gautam，GestureFlow AI 同 OpenWhispr。"),
}

_WISPR_SHORT_LABELS: dict[str, str] = {
    "en": "EN (IN)",
    "hinglish": "Hinglish",
    "hi": "हिन्दी",
}

_WISPR_LANGUAGE_ALIASES: dict[str, str] = {
    "english": "en",
    "en-in": "en",
    "en-us": "en",
    "en-gb": "en",
    "indian english": "en",
    "bilingual": "hinglish",
    "hindi english": "hinglish",
    "hindi + english": "hinglish",
    "hindi": "hi",
    "proper hindi": "hi",
    "hi-in": "hi",
    "bengali": "bn",
    "bangla": "bn",
    "tamil": "ta",
    "telugu": "te",
    "marathi": "mr",
    "punjabi": "pa",
    "gujarati": "gu",
    "kannada": "kn",
    "malayalam": "ml",
    "nepali": "ne",
    "urdu": "ur",
    "arabic": "ar",
    "spanish": "es",
    "espanol": "es",
    "french": "fr",
    "francais": "fr",
    "german": "de",
    "deutsch": "de",
    "portuguese": "pt",
    "portugues": "pt",
    "italian": "it",
    "italiano": "it",
    "dutch": "nl",
    "nederlands": "nl",
    "russian": "ru",
    "ukrainian": "uk",
    "polish": "pl",
    "polski": "pl",
    "turkish": "tr",
    "turkce": "tr",
    "persian": "fa",
    "farsi": "fa",
    "japanese": "ja",
    "korean": "ko",
    "chinese": "zh",
    "mandarin": "zh",
    "vietnamese": "vi",
    "thai": "th",
    "indonesian": "id",
    "bahasa indonesia": "id",
    "malay": "ms",
    "bahasa melayu": "ms",
    "tagalog": "tl",
    "filipino": "tl",
    "swedish": "sv",
    "svenska": "sv",
    "norwegian": "no",
    "norsk": "no",
    "danish": "da",
    "dansk": "da",
    "finnish": "fi",
    "suomi": "fi",
    "greek": "el",
    "hebrew": "he",
    "romanian": "ro",
    "romana": "ro",
    "swahili": "sw",
    "kiswahili": "sw",
    "afrikaans": "af",
    "amharic": "am",
    "assamese": "as",
    "azerbaijani": "az",
    "bashkir": "ba",
    "belarusian": "be",
    "bulgarian": "bg",
    "tibetan": "bo",
    "breton": "br",
    "bosnian": "bs",
    "catalan": "ca",
    "czech": "cs",
    "welsh": "cy",
    "estonian": "et",
    "basque": "eu",
    "faroese": "fo",
    "galician": "gl",
    "hausa": "ha",
    "hawaiian": "haw",
    "croatian": "hr",
    "haitian creole": "ht",
    "hungarian": "hu",
    "armenian": "hy",
    "icelandic": "is",
    "javanese": "jw",
    "georgian": "ka",
    "kazakh": "kk",
    "khmer": "km",
    "latin": "la",
    "luxembourgish": "lb",
    "lingala": "ln",
    "lao": "lo",
    "lithuanian": "lt",
    "latvian": "lv",
    "malagasy": "mg",
    "maori": "mi",
    "macedonian": "mk",
    "mongolian": "mn",
    "maltese": "mt",
    "burmese": "my",
    "myanmar": "my",
    "nynorsk": "nn",
    "occitan": "oc",
    "pashto": "ps",
    "sanskrit": "sa",
    "sindhi": "sd",
    "sinhala": "si",
    "slovak": "sk",
    "slovenian": "sl",
    "shona": "sn",
    "somali": "so",
    "albanian": "sq",
    "serbian": "sr",
    "sundanese": "su",
    "tajik": "tg",
    "turkmen": "tk",
    "tatar": "tt",
    "uzbek": "uz",
    "yiddish": "yi",
    "yoruba": "yo",
    "cantonese": "yue",
}


def normalize_wispr_language(mode: str | None) -> str:
    """Resolve an ISO code or language name to a supported OpenWhispr key (default: 'en')."""
    raw = str(mode or "").strip().lower()
    if not raw:
        return DEFAULT_WISPR_LANGUAGE
    if raw in WISPR_LANGUAGE_MODES:
        return raw
    normalized = raw.replace("_", "-")
    if normalized in WISPR_LANGUAGE_MODES:
        return normalized
    if normalized in _WISPR_LANGUAGE_ALIASES:
        return _WISPR_LANGUAGE_ALIASES[normalized]
    spaced = raw.replace("_", " ").replace("-", " ")
    if spaced in _WISPR_LANGUAGE_ALIASES:
        return _WISPR_LANGUAGE_ALIASES[spaced]
    return DEFAULT_WISPR_LANGUAGE


def get_wispr_language_label(mode: str | None, *, short: bool = False) -> str:
    """Return display label (or compact button tag) for an OpenWhispr language key."""
    key = normalize_wispr_language(mode)
    if short:
        if key in _WISPR_SHORT_LABELS:
            return _WISPR_SHORT_LABELS[key]
        return key.upper()
    return WISPR_LANGUAGE_MODES[key][1]


def search_wispr_languages(query: str = "") -> list[tuple[str, str]]:
    """Filter OpenWhispr languages by code, English name, native script, or alias."""
    needle = str(query or "").strip().lower()
    items = [(code, meta[1]) for code, meta in WISPR_LANGUAGE_MODES.items()]
    if not needle:
        return items
    matched: list[tuple[str, str]] = []
    alias_hits = {
        target
        for alias, target in _WISPR_LANGUAGE_ALIASES.items()
        if needle in alias
    }
    for code, label in items:
        if needle in code or needle in label.lower() or code in alias_hits:
            matched.append((code, label))
    return matched

VOICE_WISPR_OPEN_PHRASES: tuple[str, ...] = (
    "open listener",
    "listener open",
    "open open listener",
    "start listener",
    "open listner",
    "open wispr",
    "wispr open",
    "open open wispr",
    "open whisper",
    "whisper open",
    "open open whisper",
    "open whispr",
    "whispr open",
    "open vesper",
    "vesper open",
    "open with spear",
    "open with severe",
    "open this per",
    "open whisp",
    "start wispr",
    "start whisper",
)

VOICE_WISPR_CLOSE_PHRASES: tuple[str, ...] = (
    "close listener",
    "listener close",
    "stop listener",
    "close listner",
    "check",
    "close wispr",
    "wispr close",
    "close whisper",
    "whisper close",
    "close whispr",
    "whispr close",
    "close vesper",
    "vesper close",
    "close with spear",
    "close with severe",
    "close this per",
    "close with her",
    "clothes whisper",
    "closed whisper",
    "stop wispr",
    "stop whisper",
)

_LEADING_OPEN_PAIR_WORDS: frozenset[tuple[str, str]] = frozenset(
    {
        ("open", "listener"),
        ("listener", "open"),
        ("start", "listener"),
        ("open", "listner"),
        ("open", "wispr"),
        ("wispr", "open"),
        ("open", "whisper"),
        ("whisper", "open"),
        ("open", "whispr"),
        ("whispr", "open"),
        ("open", "vesper"),
        ("vesper", "open"),
        ("open", "whisp"),
        ("start", "wispr"),
        ("start", "whisper"),
    }
)

_LEADING_OPEN_TRIPLE_WORDS: frozenset[tuple[str, str, str]] = frozenset(
    {
        ("open", "with", "spear"),
        ("open", "with", "severe"),
        ("open", "this", "per"),
        ("open", "with", "her"),
    }
)

_TRAILING_CLOSE_PAIR_WORDS: frozenset[tuple[str, str]] = frozenset(
    {
        ("close", "listener"),
        ("listener", "close"),
        ("stop", "listener"),
        ("close", "listner"),
        ("close", "wispr"),
        ("wispr", "close"),
        ("close", "whisper"),
        ("whisper", "close"),
        ("close", "whispr"),
        ("whispr", "close"),
        ("close", "vesper"),
        ("vesper", "close"),
        ("close", "whisp"),
        ("close", "crisper"),
        ("close", "prosper"),
        ("clothes", "whisper"),
        ("closed", "whisper"),
        ("stop", "wispr"),
        ("stop", "whisper"),
        ("stop", "vesper"),
    }
)

_TRAILING_CLOSE_SINGLE_WORDS: frozenset[str] = frozenset({"check", "cheque", "chek"})

_TRAILING_CLOSE_TRIPLE_WORDS: frozenset[tuple[str, str, str]] = frozenset(
    {
        ("close", "with", "spear"),
        ("close", "with", "severe"),
        ("close", "this", "per"),
        ("close", "is", "per"),
        ("close", "with", "her"),
        ("close", "we", "spur"),
        ("clothes", "with", "spear"),
        ("clothes", "with", "severe"),
        ("closed", "with", "spear"),
        ("stop", "with", "spear"),
    }
)

_CONTRACTION_MAP: dict[str, str] = {
    "im": "I'm",
    "ive": "I've",
    "ill": "I'll",
    "id": "I'd",
    "dont": "don't",
    "cant": "can't",
    "wont": "won't",
    "didnt": "didn't",
    "doesnt": "doesn't",
    "isnt": "isn't",
    "wasnt": "wasn't",
    "werent": "weren't",
    "hasnt": "hasn't",
    "havent": "haven't",
    "hadnt": "hadn't",
    "couldnt": "couldn't",
    "wouldnt": "wouldn't",
    "shouldnt": "shouldn't",
    "youre": "you're",
    "youve": "you've",
    "youll": "you'll",
    "theyre": "they're",
    "theyve": "they've",
    "theyll": "they'll",
    "weve": "we've",
    "thats": "that's",
    "whats": "what's",
    "heres": "here's",
    "theres": "there's",
    "wheres": "where's",
    "lets": "let's",
}


_FORCE_CLOSE_TRAILING_PAIRS: frozenset[tuple[str, str]] = frozenset(
    {
        ("close", "with"),
        ("close", "this"),
        ("close", "is"),
        ("close", "it"),
        ("a", "clause"),
        ("the", "clause"),
        ("clothes", "with"),
        ("closed", "with"),
        ("stop", "with"),
        ("with", "spear"),
        ("with", "severe"),
        ("this", "per"),
        ("band", "karo"),
    }
)


def _norm_token(word: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", word.lower())


def find_openwhispr_repo_dir() -> Path | None:
    """Locate the downloaded OpenWhispr GitHub repository if present on disk."""
    candidates: list[Path] = []
    app_root = get_app_root()
    candidates.append(app_root / "openwhispr")
    home = Path.home()
    one_drive = os.environ.get("OneDrive")
    if one_drive:
        candidates.append(Path(one_drive) / "Desktop" / "HomeGuard" / "GestureFlow AI" / "openwhispr")
    candidates.append(home / "OneDrive" / "Desktop" / "HomeGuard" / "GestureFlow AI" / "openwhispr")
    candidates.append(home / "Desktop" / "HomeGuard" / "GestureFlow AI" / "openwhispr")
    for path in candidates:
        try:
            if path.is_dir() and (path / "package.json").is_file():
                return path
        except OSError:
            continue
    return None


def compute_rms_level(pcm_int16: bytes) -> float:
    """Map raw 16-bit PCM audio bytes to a normalized 0..1 waveform amplitude."""
    if not pcm_int16 or len(pcm_int16) < 2:
        return 0.0
    sample_count = len(pcm_int16) // 2
    if sample_count <= 0:
        return 0.0
    try:
        import numpy as np

        samples = np.frombuffer(pcm_int16[: sample_count * 2], dtype=np.int16).astype(np.float32)
        samples /= 32768.0
        rms = float(np.sqrt(np.mean(samples * samples)))
    except Exception:
        total_sq = 0.0
        for idx in range(0, sample_count * 2, 2):
            val = int.from_bytes(pcm_int16[idx : idx + 2], "little", signed=True) / 32768.0
            total_sq += val * val
        rms = math.sqrt(total_sq / sample_count)

    if rms < 0.0025:
        return 0.0
    return min(1.0, (max(0.0, rms) * WAVEFORM_LEVEL_GAIN) ** WAVEFORM_LEVEL_EXPONENT)


def has_close_wispr_suffix(text: str) -> bool:
    """Return True if utterance ends with 'check', 'close listener', or 'close wispr'."""
    tokens = [_norm_token(w) for w in str(text or "").split()]
    tokens = [t for t in tokens if t]
    if not tokens:
        return False
    if tokens[-1] in _TRAILING_CLOSE_SINGLE_WORDS:
        return True
    if len(tokens) >= 3 and (tokens[-3], tokens[-2], tokens[-1]) in _TRAILING_CLOSE_TRIPLE_WORDS:
        return True
    if len(tokens) >= 2 and (tokens[-2], tokens[-1]) in _TRAILING_CLOSE_PAIR_WORDS:
        return True
    return False


def polish_dictation_grammar(text: str, *, language_mode: str = "hinglish") -> str:
    """Clean ASR casing, Indian-English / Hinglish proper nouns, contractions, and punctuation."""
    cleaned = re.sub(r"\s+", " ", str(text or "")).strip()
    if not cleaned:
        return ""

    # Strip repeated/leading hesitation fillers at utterance start/end
    tokens = cleaned.split(" ")
    while tokens and _norm_token(tokens[0]) in ("uh", "um", "erm"):
        tokens.pop(0)
    while tokens and _norm_token(tokens[-1]) in ("uh", "um", "erm"):
        tokens.pop()
    if not tokens:
        return ""

    # Remove mid-sentence hesitation fillers & accidental immediate word stutters
    deduped: list[str] = []
    for tok in tokens:
        nt = _norm_token(tok)
        if nt in ("uh", "um", "erm"):
            continue
        if deduped and nt and nt == _norm_token(deduped[-1]) and nt in ("the", "a", "an", "i", "to", "in", "is", "it", "of", "and", "my", "we"):
            continue
        deduped.append(tok)
    if not deduped:
        return ""

    cleaned = " ".join(deduped)
    # Repair frequent speech-to-text slurs for creator, Indian names, and project entities
    _ENTITY_FIXES: tuple[tuple[str, str], ...] = (
        (r"\b(?:drove\s+them|dhruv\s+gautham|dhruv\s+got\s*em|dhruv\s+got\s+them|bruce\s+goddamn)\b", "Dhruv Gautam"),
        (r"\bdhruv\b", "Dhruv"),
        (r"\bgautam\b", "Gautam"),
        (r"\b(?:vansh\s+chaudhary|once\s+chaudhary|vansh\s+choudhary|vansh\s+chaudhry)\b", "Vansh Chaudhary"),
        (r"\bvansh\b", "Vansh"),
        (r"\bchaudhary\b", "Chaudhary"),
        # Popular Indian creators & common names frequently mangled by Whisper / Vosk
        (r"\b(?:kaimnati|keimnati|carry\s*minati|kerry\s*minati|carrie\s*minati|cari\s*minati|kari\s*minati|kairi\s*minati|karri\s*minati|carry\s+me\s+nati|carey\s+minati|keriminati)\b", "CarryMinati"),
        (r"\b(?:tanmay\s+bhatt|tanmay\s+bhat|tanmay\s+bat|tanmay\s+but|thanmay\s+bhatt?)\b", "Tanmay Bhat"),
        (r"\b(?:thanmay|tonmay|tan\s+mai|tan\s+may|tanmy|tanmei)\b", "Tanmay"),
        (r"\b(?:ajey\s+nagar|ajay\s+nager|ajay\s+nagar)\b", "Ajey Nagar"),
        (r"\b(?:bhuvan\s+bam|bhuvan\s+bomb|bhuwan\s+bam|bhuvan\s+bum)\b", "Bhuvan Bam"),
        (r"\b(?:ashish\s+chanchlani|aashish\s+chanchlani|ashish\s+chanclani)\b", "Ashish Chanchlani"),
        (r"\b(?:harsh\s+beniwal|harsh\s+benival)\b", "Harsh Beniwal"),
        (r"\b(?:triggered\s+insaan|triggered\s+insan|triggred\s+insaan)\b", "Triggered Insaan"),
        (r"\b(?:techno\s+gamerz|techno\s+gamers)\b", "Techno Gamerz"),
        (r"\b(?:dhruv\s+rathee|dhruv\s+rathi)\b", "Dhruv Rathee"),
        (r"\b(?:samay\s+raina|samai\s+raina|samey\s+raina)\b", "Samay Raina"),
        (r"\b(?:zakir\s+khan|zaakir\s+khan)\b", "Zakir Khan"),
        (r"\b(?:arijit\s+singh|arijeet\s+singh)\b", "Arijit Singh"),
        (r"\b(?:virat\s+kohli|virat\s+koli)\b", "Virat Kohli"),
        (r"\b(?:rohit\s+sharma)\b", "Rohit Sharma"),
        (r"\b(?:m\.?\s*s\.?\s*dhoni|ms\s+doni)\b", "MS Dhoni"),
        # Project & developer ecosystem terms
        (r"\b(?:or\s+just\s+airflow(?:\s+a)?|of\s+just\s+airflow)\b", "of GestureFlow AI"),
        (r"\b(?:gesture\s*flow\s*a\.?\s*i\.?|gesture\s+flowing|just\s+airflow(?:\s*a\.?\s*i\.?)?)\b", "GestureFlow AI"),
        (r"\b(?:gesture\s*flow)\b", "GestureFlow"),
        (r"\b(?:open\s+wispr|open\s+whisper|open\s+visper|ओपन\s+विस्पर|ओपन\s+व्हिस्पर)\b", "OpenWhispr"),
        (r"\b(?:wispr)\b", "Wispr"),
        (r"\b(?:blue\s*stacks)\b", "BlueStacks"),
        (r"\b(?:cursor\s*flow)\b", "CursorFlow"),
        (r"\b(?:anti\s*gravity)\b", "Antigravity"),
        (r"\b(?:media\s*pipe)\b", "MediaPipe"),
        (r"\b(?:you\s*tube)\b", "YouTube"),
        (r"\b(?:whats\s*app)\b", "WhatsApp"),
        (r"\b(?:linked\s*in)\b", "LinkedIn"),
        (r"\b(?:java\s*script)\b", "JavaScript"),
        (r"\b(?:type\s*script)\b", "TypeScript"),
        (r"\b(?:open\s*ai)\b", "OpenAI"),
        (r"\b(?:git\s*hub)\b", "GitHub"),
        (r"\b(?:mac\s*os)\b", "macOS"),
        (r"\b(?:i\s*phone)\b", "iPhone"),
        (r"\b(?:i\s*pad)\b", "iPad"),
        (r"\b(open|on|in|from|to|check)\s+get\s+up\b", r"\1 GitHub"),
        (r"\bi\s+(am|have|will|would|had)\b", lambda m: f"I {m.group(1)}"),
        (r"\bi\s+(m|ve|ll|d)\b", lambda m: f"I'{m.group(1)}"),
    )
    for pat, repl in _ENTITY_FIXES:
        cleaned = re.sub(pat, repl, cleaned, flags=re.IGNORECASE)

    out_words: list[str] = []
    for raw_w in cleaned.split(" "):
        m = re.match(r"^([^A-Za-z0-9']*)([A-Za-z0-9']+)([^A-Za-z0-9']*)$", raw_w)
        if not m:
            out_words.append(raw_w)
            continue
        pre, core, post = m.groups()
        low = core.lower()
        if low == "i":
            fixed = "I"
        elif low in ("i'm", "i've", "i'll", "i'd"):
            fixed = "I" + low[1:]
        elif low in _CONTRACTION_MAP:
            fixed = _CONTRACTION_MAP[low]
        elif low == "ok":
            fixed = "OK"
        else:
            fixed = core
        out_words.append(f"{pre}{fixed}{post}")

    result = " ".join(out_words).strip()
    result = re.sub(r"^(Hey|Hi|Hello)\s+(?=my\s+name\s+is\b)", r"\1, ", result, flags=re.IGNORECASE)
    result = re.sub(r"\s+([,.;!?।])", r"\1", result)
    # Capitalize only Latin starting letters cleanly without mangling Unicode Devanagari
    if result and "a" <= result[0] <= "z":
        result = result[0].upper() + result[1:]
    _ = language_mode
    return result


def clean_dictation_transcript(
    text: str,
    *,
    force_close_strip: bool = False,
    apply_grammar: bool = False,
    language_mode: str = "hinglish",
) -> tuple[str, bool]:
    """Remove leading 'open wispr' and trailing 'close wispr' / 'wispr close' commands.

    Crucially, if a recording ends via the 5-7s silence timeout without the stop command
    at the end, normal trailing words are preserved untouched unless ``force_close_strip``
    indicates the separate close-command grammar recognizer matched.

    Returns ``(cleaned_text, stopped_by_command)``.
    """
    raw_words = str(text or "").strip().split()
    if not raw_words:
        return "", False

    words = [w for w in raw_words if w]

    # Strip repeated/leading 'open wispr' / 'open with spear' commands captured at start
    while words:
        if len(words) >= 3:
            t0, t1, t2 = _norm_token(words[0]), _norm_token(words[1]), _norm_token(words[2])
            if (t0, t1, t2) in _LEADING_OPEN_TRIPLE_WORDS:
                words = words[3:]
                continue
            if t0 == "open" and (t1, t2) in _LEADING_OPEN_PAIR_WORDS:
                words = words[3:]
                continue
        if len(words) >= 2:
            t0, t1 = _norm_token(words[0]), _norm_token(words[1])
            if (t0, t1) in _LEADING_OPEN_PAIR_WORDS:
                words = words[2:]
                continue
        if len(words) >= 1 and _norm_token(words[0]) in ("listener", "listner", "wispr", "whisper", "whispr", "vesper"):
            words = words[1:]
            continue
        break

    # Check if the utterance ends with 'check', 'close listener', or 'close wispr' before stripping
    stopped_by_command = False
    while words:
        if len(words) >= 3:
            n1, n2, n3 = _norm_token(words[-3]), _norm_token(words[-2]), _norm_token(words[-1])
            if (n1, n2, n3) in _TRAILING_CLOSE_TRIPLE_WORDS:
                words = words[:-3]
                stopped_by_command = True
                continue
        if len(words) >= 2:
            n1, n2 = _norm_token(words[-2]), _norm_token(words[-1])
            if (n1, n2) in _TRAILING_CLOSE_PAIR_WORDS:
                words = words[:-2]
                stopped_by_command = True
                if words and words[-1].endswith(","):
                    words[-1] = words[-1].rstrip(",")
                continue
        if _norm_token(words[-1]) in _TRAILING_CLOSE_SINGLE_WORDS:
            words.pop()
            stopped_by_command = True
            if words and words[-1].endswith(","):
                words[-1] = words[-1].rstrip(",")
            continue
        if force_close_strip and not stopped_by_command:
            if len(words) >= 2 and (_norm_token(words[-2]), _norm_token(words[-1])) in _FORCE_CLOSE_TRAILING_PAIRS:
                words = words[:-2]
                stopped_by_command = True
                continue
            if _norm_token(words[-1]) in (
                "close",
                "clause",
                "closed",
                "stop",
                "check",
                "cheque",
                "chek",
                "listener",
                "listner",
                "wispr",
                "whisper",
                "vesper",
                "spear",
                "severe",
            ):
                words.pop()
                continue
        break

    if force_close_strip:
        stopped_by_command = True

    cleaned = re.sub(r"\s+", " ", " ".join(words)).strip()
    if apply_grammar and cleaned:
        cleaned = polish_dictation_grammar(cleaned, language_mode=language_mode)
    return cleaned, stopped_by_command


class WhisperDictationEngine:
    """Offline multilingual Whisper engine supporting Indian English, Devanagari Hindi, and Hinglish."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model = None
        self._load_failed = False

    @staticmethod
    def resolve_model_location() -> str | None:
        bundled = get_app_root() / "models" / "whisper" / "base"
        if bundled.is_dir() and (bundled / "model.bin").is_file():
            return str(bundled)
        if getattr(sys, "frozen", False):
            exe_rel = Path(sys.executable).resolve().parent / "models" / "whisper" / "base"
            if exe_rel.is_dir() and (exe_rel / "model.bin").is_file():
                return str(exe_rel)
        return "base"

    def is_available(self) -> bool:
        if self._load_failed:
            return False
        try:
            import faster_whisper  # noqa: F401
            import numpy  # noqa: F401

            return True
        except Exception:
            return False

    def _ensure_model(self):
        with self._lock:
            if self._model is not None:
                return self._model
            if self._load_failed:
                return None
            try:
                from faster_whisper import WhisperModel

                loc = self.resolve_model_location() or "base"
                local_only = loc != "base"
                try:
                    self._model = WhisperModel(
                        loc,
                        device="cpu",
                        compute_type="int8",
                        cpu_threads=4,
                        local_files_only=True,
                    )
                except Exception:
                    if local_only:
                        raise
                    self._model = WhisperModel(
                        "base",
                        device="cpu",
                        compute_type="int8",
                        cpu_threads=4,
                        local_files_only=False,
                    )
                return self._model
            except Exception:
                self._load_failed = True
                return None

    def warmup_async(self) -> None:
        if os.environ.get("PYTEST_CURRENT_TEST") or not self.is_available():
            return
        threading.Thread(
            target=self._ensure_model,
            name="GestureFlowWhisperWarmup",
            daemon=True,
        ).start()

    def transcribe_pcm(
        self,
        pcm_int16: bytes,
        *,
        language_mode: str = DEFAULT_WISPR_LANGUAGE,
        trim_tail_seconds: float = 0.0,
    ) -> str | None:
        """Transcribe raw 16 kHz mono PCM int16 bytes into the selected OpenWhispr language."""
        if not pcm_int16 or len(pcm_int16) < 6400:
            return None
        model = self._ensure_model()
        if model is None:
            return None

        import numpy as np

        samples = np.frombuffer(pcm_int16, dtype=np.int16).astype(np.float32) / 32768.0
        if trim_tail_seconds > 0.0 and len(samples) > int(16000 * (trim_tail_seconds + 0.6)):
            samples = samples[: -int(16000 * trim_tail_seconds)]
        active_mask = np.abs(samples) > 0.008
        if active_mask.any():
            start_idx = max(0, int(np.argmax(active_mask)) - 1920)
            end_idx = min(len(samples), len(samples) - int(np.argmax(active_mask[::-1])) + 2400)
            if end_idx > start_idx:
                samples = samples[start_idx:end_idx]
        if len(samples) < 4000:
            return None

        mode_key = normalize_wispr_language(language_mode)
        lang_code, _label, prompt = WISPR_LANGUAGE_MODES[mode_key]

        decode_opts = dict(
            beam_size=1,
            condition_on_previous_text=False,
            vad_filter=False,
            max_new_tokens=112,
            repetition_penalty=1.2,
            no_repeat_ngram_size=3,
            compression_ratio_threshold=2.0,
            no_speech_threshold=0.55,
            hotwords="Dhruv Gautam, Vansh Chaudhary, GestureFlow AI, OpenWhispr",
        )

        with self._lock:
            segs, info = model.transcribe(
                samples,
                language=lang_code,
                initial_prompt=prompt,
                **decode_opts,
            )
            text = " ".join(s.text.strip() for s in segs if s.text and s.text.strip()).strip()
            # Guard against Urdu/Arabic script in Hinglish/Auto mode -> enforce Devanagari Hindi
            detected = getattr(info, "language", "") or ""
            if lang_code is None and (
                detected in ("ur", "ar", "ps", "sd", "fa")
                or re.search(r"[\u0600-\u06FF]", text)
            ):
                segs_hi, _ = model.transcribe(
                    samples,
                    language="hi",
                    initial_prompt=WISPR_LANGUAGE_MODES["hi"][2],
                    **decode_opts,
                )
                text = " ".join(s.text.strip() for s in segs_hi if s.text and s.text.strip()).strip()
        return text


def type_text_at_cursor(text: str) -> bool:
    """Type Unicode text directly at the currently active cursor without clipboard clutter."""
    payload = str(text or "")
    if not payload:
        return True
    if sys.platform == "darwin":
        try:
            import subprocess

            subprocess.run(["pbcopy"], input=payload.encode("utf-8"), check=True, timeout=2)
            subprocess.run(
                [
                    "osascript",
                    "-e",
                    'tell application "System Events" to keystroke "v" using command down',
                ],
                check=False,
                timeout=3,
            )
            return True
        except Exception:
            return False
    if sys.platform != "win32":
        return False

    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)

        class _MOUSEINPUT(ctypes.Structure):
            _fields_ = [
                ("dx", wintypes.LONG),
                ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t),
            ]

        class _KEYBDINPUT(ctypes.Structure):
            _fields_ = [
                ("wVk", wintypes.WORD),
                ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t),
            ]

        class _HARDWAREINPUT(ctypes.Structure):
            _fields_ = [
                ("uMsg", wintypes.DWORD),
                ("wParamL", wintypes.WORD),
                ("wParamH", wintypes.WORD),
            ]

        class _INPUTUNION(ctypes.Union):
            _fields_ = [
                ("mi", _MOUSEINPUT),
                ("ki", _KEYBDINPUT),
                ("hi", _HARDWAREINPUT),
            ]

        class _INPUT(ctypes.Structure):
            _fields_ = [
                ("type", wintypes.DWORD),
                ("union", _INPUTUNION),
            ]

        user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
        user32.SendInput.restype = wintypes.UINT

        input_keyboard = 1
        keyeventf_keyup = 0x0002
        keyeventf_unicode = 0x0004
        vk_return = 0x0D

        events: list[_INPUT] = []
        for ch in payload:
            if ch == "\r":
                continue
            if ch == "\n":
                down = _INPUT(type=input_keyboard)
                down.union.ki = _KEYBDINPUT(wVk=vk_return, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)
                up = _INPUT(type=input_keyboard)
                up.union.ki = _KEYBDINPUT(
                    wVk=vk_return, wScan=0, dwFlags=keyeventf_keyup, time=0, dwExtraInfo=0
                )
                events.extend((down, up))
                continue

            code_units = ch.encode("utf-16-le")
            for pos in range(0, len(code_units), 2):
                unit = int.from_bytes(code_units[pos : pos + 2], "little")
                down = _INPUT(type=input_keyboard)
                down.union.ki = _KEYBDINPUT(
                    wVk=0, wScan=unit, dwFlags=keyeventf_unicode, time=0, dwExtraInfo=0
                )
                up = _INPUT(type=input_keyboard)
                up.union.ki = _KEYBDINPUT(
                    wVk=0,
                    wScan=unit,
                    dwFlags=keyeventf_unicode | keyeventf_keyup,
                    time=0,
                    dwExtraInfo=0,
                )
                events.extend((down, up))

        if not events:
            return True
        arr = (_INPUT * len(events))(*events)
        sent = int(user32.SendInput(len(events), arr, ctypes.sizeof(_INPUT)))
        return sent == len(events)
    except Exception:
        return False
