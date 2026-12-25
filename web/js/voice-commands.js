/**
 * GestureFlow AI — Mobile & Web Voice Commands + OpenWhispr Dictation HUD
 * Matches the desktop voice vocabulary:
 *   "find", "select the camera number 1", "activate camera" / "open camera",
 *   "switch on/off the ai", "switch on/off the mouse", "display",
 *   "repository" / "open repositories", "open wispr" / "close wispr",
 *   "mini", "shadow sleep" / "close", "arise" / "open".
 */

(function () {
  const SPOKEN_DIGITS = {
    zero: "0",
    one: "1",
    two: "2",
    three: "3",
    four: "4",
    five: "5",
    six: "6",
    seven: "7",
    eight: "8",
    nine: "9",
    won: "1",
    to: "2",
    too: "2",
    for: "4",
  };

  const DEFAULT_WISPR_LANGUAGE = "en";

  const WISPR_LANGUAGES = [
    { code: "en", label: "English (IN / Global)", shortLabel: "EN (IN)", bcp47: "en-IN", aliases: ["english", "indian english", "en-in", "en-us", "en-gb"] },
    { code: "hinglish", label: "Hinglish (हिन्दी + EN)", shortLabel: "Hinglish", bcp47: "hi-IN", aliases: ["bilingual", "hindi english", "hindi + english"] },
    { code: "hi", label: "हिन्दी (Devanagari)", shortLabel: "हिन्दी", bcp47: "hi-IN", aliases: ["hindi", "proper hindi", "hi-in"] },
    { code: "bn", label: "বাংলা (Bengali)", shortLabel: "BN", bcp47: "bn-IN", aliases: ["bengali", "bangla"] },
    { code: "ta", label: "தமிழ் (Tamil)", shortLabel: "TA", bcp47: "ta-IN", aliases: ["tamil"] },
    { code: "te", label: "తెలుగు (Telugu)", shortLabel: "TE", bcp47: "te-IN", aliases: ["telugu"] },
    { code: "mr", label: "मराठी (Marathi)", shortLabel: "MR", bcp47: "mr-IN", aliases: ["marathi"] },
    { code: "pa", label: "ਪੰਜਾਬੀ (Punjabi)", shortLabel: "PA", bcp47: "pa-IN", aliases: ["punjabi"] },
    { code: "gu", label: "ગુજરાતી (Gujarati)", shortLabel: "GU", bcp47: "gu-IN", aliases: ["gujarati"] },
    { code: "kn", label: "ಕನ್ನಡ (Kannada)", shortLabel: "KN", bcp47: "kn-IN", aliases: ["kannada"] },
    { code: "ml", label: "മലയാളം (Malayalam)", shortLabel: "ML", bcp47: "ml-IN", aliases: ["malayalam"] },
    { code: "ne", label: "नेपाली (Nepali)", shortLabel: "NE", bcp47: "ne-NP", aliases: ["nepali"] },
    { code: "ur", label: "اردو (Urdu)", shortLabel: "UR", bcp47: "ur-IN", aliases: ["urdu"] },
    { code: "ar", label: "العربية (Arabic)", shortLabel: "AR", bcp47: "ar-SA", aliases: ["arabic"] },
    { code: "es", label: "Español (Spanish)", shortLabel: "ES", bcp47: "es-ES", aliases: ["spanish", "espanol"] },
    { code: "fr", label: "Français (French)", shortLabel: "FR", bcp47: "fr-FR", aliases: ["french", "francais"] },
    { code: "de", label: "Deutsch (German)", shortLabel: "DE", bcp47: "de-DE", aliases: ["german", "deutsch"] },
    { code: "pt", label: "Português (Portuguese)", shortLabel: "PT", bcp47: "pt-PT", aliases: ["portuguese", "portugues"] },
    { code: "it", label: "Italiano (Italian)", shortLabel: "IT", bcp47: "it-IT", aliases: ["italian", "italiano"] },
    { code: "nl", label: "Nederlands (Dutch)", shortLabel: "NL", bcp47: "nl-NL", aliases: ["dutch", "nederlands"] },
    { code: "ru", label: "Русский (Russian)", shortLabel: "RU", bcp47: "ru-RU", aliases: ["russian"] },
    { code: "uk", label: "Українська (Ukrainian)", shortLabel: "UK", bcp47: "uk-UA", aliases: ["ukrainian"] },
    { code: "pl", label: "Polski (Polish)", shortLabel: "PL", bcp47: "pl-PL", aliases: ["polish", "polski"] },
    { code: "tr", label: "Türkçe (Turkish)", shortLabel: "TR", bcp47: "tr-TR", aliases: ["turkish", "turkce"] },
    { code: "fa", label: "فارسی (Persian / Farsi)", shortLabel: "FA", bcp47: "fa-IR", aliases: ["persian", "farsi"] },
    { code: "ja", label: "日本語 (Japanese)", shortLabel: "JA", bcp47: "ja-JP", aliases: ["japanese"] },
    { code: "ko", label: "한국어 (Korean)", shortLabel: "KO", bcp47: "ko-KR", aliases: ["korean"] },
    { code: "zh", label: "中文 (Chinese Mandarin)", shortLabel: "ZH", bcp47: "zh-CN", aliases: ["chinese", "mandarin"] },
    { code: "vi", label: "Tiếng Việt (Vietnamese)", shortLabel: "VI", bcp47: "vi-VN", aliases: ["vietnamese"] },
    { code: "th", label: "ไทย (Thai)", shortLabel: "TH", bcp47: "th-TH", aliases: ["thai"] },
    { code: "id", label: "Bahasa Indonesia (Indonesian)", shortLabel: "ID", bcp47: "id-ID", aliases: ["indonesian"] },
    { code: "ms", label: "Bahasa Melayu (Malay)", shortLabel: "MS", bcp47: "ms-MY", aliases: ["malay"] },
    { code: "tl", label: "Tagalog (Filipino)", shortLabel: "TL", bcp47: "fil-PH", aliases: ["tagalog", "filipino"] },
    { code: "sv", label: "Svenska (Swedish)", shortLabel: "SV", bcp47: "sv-SE", aliases: ["swedish", "svenska"] },
    { code: "no", label: "Norsk (Norwegian)", shortLabel: "NO", bcp47: "nb-NO", aliases: ["norwegian", "norsk"] },
    { code: "da", label: "Dansk (Danish)", shortLabel: "DA", bcp47: "da-DK", aliases: ["danish", "dansk"] },
    { code: "fi", label: "Suomi (Finnish)", shortLabel: "FI", bcp47: "fi-FI", aliases: ["finnish", "suomi"] },
    { code: "el", label: "Ελληνικά (Greek)", shortLabel: "EL", bcp47: "el-GR", aliases: ["greek"] },
    { code: "he", label: "עברית (Hebrew)", shortLabel: "HE", bcp47: "he-IL", aliases: ["hebrew"] },
    { code: "ro", label: "Română (Romanian)", shortLabel: "RO", bcp47: "ro-RO", aliases: ["romanian", "romana"] },
    { code: "sw", label: "Kiswahili (Swahili)", shortLabel: "SW", bcp47: "sw-KE", aliases: ["swahili", "kiswahili"] },
    { code: "af", label: "Afrikaans", shortLabel: "AF", bcp47: "af", aliases: ["afrikaans"] },
    { code: "am", label: "አማርኛ (Amharic)", shortLabel: "AM", bcp47: "am", aliases: ["amharic"] },
    { code: "as", label: "অসমীয়া (Assamese)", shortLabel: "AS", bcp47: "as", aliases: ["assamese"] },
    { code: "az", label: "Azərbaycanca (Azerbaijani)", shortLabel: "AZ", bcp47: "az", aliases: ["azerbaijani"] },
    { code: "ba", label: "Башҡортса (Bashkir)", shortLabel: "BA", bcp47: "ba", aliases: ["bashkir"] },
    { code: "be", label: "Беларуская (Belarusian)", shortLabel: "BE", bcp47: "be", aliases: ["belarusian"] },
    { code: "bg", label: "Български (Bulgarian)", shortLabel: "BG", bcp47: "bg", aliases: ["bulgarian"] },
    { code: "bo", label: "བོད་ཡིག (Tibetan)", shortLabel: "BO", bcp47: "bo", aliases: ["tibetan"] },
    { code: "br", label: "Brezhoneg (Breton)", shortLabel: "BR", bcp47: "br", aliases: ["breton"] },
    { code: "bs", label: "Bosanski (Bosnian)", shortLabel: "BS", bcp47: "bs", aliases: ["bosnian"] },
    { code: "ca", label: "Català (Catalan)", shortLabel: "CA", bcp47: "ca", aliases: ["catalan"] },
    { code: "cs", label: "Čeština (Czech)", shortLabel: "CS", bcp47: "cs", aliases: ["czech"] },
    { code: "cy", label: "Cymraeg (Welsh)", shortLabel: "CY", bcp47: "cy", aliases: ["welsh"] },
    { code: "et", label: "Eesti (Estonian)", shortLabel: "ET", bcp47: "et", aliases: ["estonian"] },
    { code: "eu", label: "Euskara (Basque)", shortLabel: "EU", bcp47: "eu", aliases: ["basque"] },
    { code: "fo", label: "Føroyskt (Faroese)", shortLabel: "FO", bcp47: "fo", aliases: ["faroese"] },
    { code: "gl", label: "Galego (Galician)", shortLabel: "GL", bcp47: "gl", aliases: ["galician"] },
    { code: "ha", label: "Hausa", shortLabel: "HA", bcp47: "ha", aliases: ["hausa"] },
    { code: "haw", label: "ʻŌlelo Hawaiʻi (Hawaiian)", shortLabel: "HAW", bcp47: "haw", aliases: ["hawaiian"] },
    { code: "hr", label: "Hrvatski (Croatian)", shortLabel: "HR", bcp47: "hr", aliases: ["croatian"] },
    { code: "ht", label: "Kreyòl Ayisyen (Haitian Creole)", shortLabel: "HT", bcp47: "ht", aliases: ["haitian creole"] },
    { code: "hu", label: "Magyar (Hungarian)", shortLabel: "HU", bcp47: "hu", aliases: ["hungarian"] },
    { code: "hy", label: "Հայերեն (Armenian)", shortLabel: "HY", bcp47: "hy", aliases: ["armenian"] },
    { code: "is", label: "Íslenska (Icelandic)", shortLabel: "IS", bcp47: "is", aliases: ["icelandic"] },
    { code: "jw", label: "Basa Jawa (Javanese)", shortLabel: "JW", bcp47: "jv-ID", aliases: ["javanese"] },
    { code: "ka", label: "ქართული (Georgian)", shortLabel: "KA", bcp47: "ka", aliases: ["georgian"] },
    { code: "kk", label: "Қазақша (Kazakh)", shortLabel: "KK", bcp47: "kk", aliases: ["kazakh"] },
    { code: "km", label: "ភាសាខ្មែរ (Khmer)", shortLabel: "KM", bcp47: "km", aliases: ["khmer"] },
    { code: "la", label: "Latina (Latin)", shortLabel: "LA", bcp47: "la", aliases: ["latin"] },
    { code: "lb", label: "Lëtzebuergesch (Luxembourgish)", shortLabel: "LB", bcp47: "lb", aliases: ["luxembourgish"] },
    { code: "ln", label: "Lingála (Lingala)", shortLabel: "LN", bcp47: "ln", aliases: ["lingala"] },
    { code: "lo", label: "ລາວ (Lao)", shortLabel: "LO", bcp47: "lo", aliases: ["lao"] },
    { code: "lt", label: "Lietuvių (Lithuanian)", shortLabel: "LT", bcp47: "lt", aliases: ["lithuanian"] },
    { code: "lv", label: "Latviešu (Latvian)", shortLabel: "LV", bcp47: "lv", aliases: ["latvian"] },
    { code: "mg", label: "Malagasy", shortLabel: "MG", bcp47: "mg", aliases: ["malagasy"] },
    { code: "mi", label: "Te Reo Māori (Maori)", shortLabel: "MI", bcp47: "mi", aliases: ["maori"] },
    { code: "mk", label: "Македонски (Macedonian)", shortLabel: "MK", bcp47: "mk", aliases: ["macedonian"] },
    { code: "mn", label: "Монгол (Mongolian)", shortLabel: "MN", bcp47: "mn", aliases: ["mongolian"] },
    { code: "mt", label: "Malti (Maltese)", shortLabel: "MT", bcp47: "mt", aliases: ["maltese"] },
    { code: "my", label: "မြန်မာ (Burmese)", shortLabel: "MY", bcp47: "my", aliases: ["burmese", "myanmar"] },
    { code: "nn", label: "Nynorsk (Norwegian Nynorsk)", shortLabel: "NN", bcp47: "nn", aliases: ["nynorsk"] },
    { code: "oc", label: "Occitan", shortLabel: "OC", bcp47: "oc", aliases: ["occitan"] },
    { code: "ps", label: "پښتو (Pashto)", shortLabel: "PS", bcp47: "ps", aliases: ["pashto"] },
    { code: "sa", label: "संस्कृतम् (Sanskrit)", shortLabel: "SA", bcp47: "sa", aliases: ["sanskrit"] },
    { code: "sd", label: "سنڌي (Sindhi)", shortLabel: "SD", bcp47: "sd", aliases: ["sindhi"] },
    { code: "si", label: "සිංහල (Sinhala)", shortLabel: "SI", bcp47: "si", aliases: ["sinhala"] },
    { code: "sk", label: "Slovenčina (Slovak)", shortLabel: "SK", bcp47: "sk", aliases: ["slovak"] },
    { code: "sl", label: "Slovenščina (Slovenian)", shortLabel: "SL", bcp47: "sl", aliases: ["slovenian"] },
    { code: "sn", label: "chiShona (Shona)", shortLabel: "SN", bcp47: "sn", aliases: ["shona"] },
    { code: "so", label: "Soomaali (Somali)", shortLabel: "SO", bcp47: "so", aliases: ["somali"] },
    { code: "sq", label: "Shqip (Albanian)", shortLabel: "SQ", bcp47: "sq", aliases: ["albanian"] },
    { code: "sr", label: "Српски (Serbian)", shortLabel: "SR", bcp47: "sr", aliases: ["serbian"] },
    { code: "su", label: "Basa Sunda (Sundanese)", shortLabel: "SU", bcp47: "su", aliases: ["sundanese"] },
    { code: "tg", label: "Тоҷикӣ (Tajik)", shortLabel: "TG", bcp47: "tg", aliases: ["tajik"] },
    { code: "tk", label: "Türkmençe (Turkmen)", shortLabel: "TK", bcp47: "tk", aliases: ["turkmen"] },
    { code: "tt", label: "Татарча (Tatar)", shortLabel: "TT", bcp47: "tt", aliases: ["tatar"] },
    { code: "uz", label: "Oʻzbekcha (Uzbek)", shortLabel: "UZ", bcp47: "uz", aliases: ["uzbek"] },
    { code: "yi", label: "ייִדיש (Yiddish)", shortLabel: "YI", bcp47: "yi", aliases: ["yiddish"] },
    { code: "yo", label: "Yorùbá (Yoruba)", shortLabel: "YO", bcp47: "yo", aliases: ["yoruba"] },
    { code: "yue", label: "粵語 (Cantonese)", shortLabel: "YUE", bcp47: "yue-Hant-HK", aliases: ["cantonese"] },
  ];

  const WISPR_LANGUAGE_MAP = Object.fromEntries(WISPR_LANGUAGES.map((entry) => [entry.code, entry]));
  const WISPR_LANGUAGE_LABELS = Object.fromEntries(WISPR_LANGUAGES.map((entry) => [entry.code, entry.label]));
  const WISPR_ALIAS_TO_CODE = {};
  for (const entry of WISPR_LANGUAGES) {
    WISPR_ALIAS_TO_CODE[entry.code] = entry.code;
    for (const alias of entry.aliases) {
      WISPR_ALIAS_TO_CODE[alias] = entry.code;
    }
  }

  function normalizeWisprLanguage(mode) {
    const clean = String(mode || "").trim().toLowerCase().replace(/_/g, "-");
    if (!clean) return DEFAULT_WISPR_LANGUAGE;
    if (WISPR_LANGUAGE_MAP[clean]) return clean;
    if (WISPR_ALIAS_TO_CODE[clean]) return WISPR_ALIAS_TO_CODE[clean];
    const spaced = clean.replace(/-/g, " ");
    if (WISPR_ALIAS_TO_CODE[spaced]) return WISPR_ALIAS_TO_CODE[spaced];
    return DEFAULT_WISPR_LANGUAGE;
  }

  function getWisprLanguageLabel(mode, short = false) {
    const code = normalizeWisprLanguage(mode);
    const meta = WISPR_LANGUAGE_MAP[code] || WISPR_LANGUAGE_MAP[DEFAULT_WISPR_LANGUAGE];
    return short ? meta.shortLabel : meta.label;
  }

  function searchWisprLanguages(query) {
    const needle = String(query || "").trim().toLowerCase();
    if (!needle) return WISPR_LANGUAGES.slice();
    return WISPR_LANGUAGES.filter((entry) => {
      if (entry.code.includes(needle)) return true;
      if (entry.label.toLowerCase().includes(needle)) return true;
      return entry.aliases.some((alias) => alias.includes(needle));
    });
  }

  function normalizeVoicePhrase(raw) {
    let text = String(raw || "").toLowerCase().trim();
    text = text.replace(/[^a-z0-9\s]/g, " ");
    text = text.replace(/\s+/g, " ").trim();
    text = text
      .replace(/\b(?:listener|listner|whisper|whispr|wispar|vesper|vissper|visper|whisp|with\s+spear|with\s+severe|this\s+per|with\s+her)\b/g, "wispr")
      .replace(/\b(?:hinglish|hindi\s+plus\s+english|hindi\s+and\s+english)\b/g, "hindi english")
      .replace(/\b(?:gesture\s*flow|just\s*a\s*flow|just\s*airflow|jest\s*airflow)\b/g, "gestureflow")
      .replace(/\b(?:a\s+i|eye)\b/g, "ai");
    return text;
  }

  function parseVoiceCommand(raw) {
    const clean = normalizeVoicePhrase(raw);
    if (!clean) return null;

    const words = clean.split(" ");
    let spokenLang = null;
    if (clean.includes("hindi") && clean.includes("english")) spokenLang = "hinglish";
    else if (clean.includes("hindi")) spokenLang = "hi";
    else if (clean.includes("english")) spokenLang = "en";
    else {
      for (const tok of words) {
        if (tok.length >= 3 && WISPR_ALIAS_TO_CODE[tok]) {
          spokenLang = WISPR_ALIAS_TO_CODE[tok];
          break;
        }
      }
    }

    if (/\b(?:open wispr|wispr open|start wispr|wispr on|open keyboard|voice keyboard)\b/.test(clean)) {
      if (spokenLang) return `wispr_open:${spokenLang}`;
      return "wispr_open";
    }
    if (clean === "hindi english" || /\b(?:hindi english mode|bilingual mode|switch to hindi english|use hindi english|open hindi english)\b/.test(clean)) {
      return "wispr_lang:hinglish";
    }
    if (/\b(?:hindi mode|switch to hindi|use proper hindi|use hindi|proper hindi)\b/.test(clean)) {
      return "wispr_lang:hi";
    }
    if (/\b(?:english mode|switch to english|use english|indian english)\b/.test(clean)) {
      return "wispr_lang:en";
    }
    if (spokenLang && /\b(?:mode|use|switch)\b/.test(clean)) {
      return `wispr_lang:${spokenLang}`;
    }
    if (/\b(?:close wispr|wispr close|stop wispr|wispr off|close keyboard|band karo)\b/.test(clean)) {
      return "wispr_close";
    }

    const withDigits = clean
      .split(" ")
      .map((w) => SPOKEN_DIGITS[w] || w)
      .join(" ");
    const camMatch = withDigits.match(/\b(?:select(?:\s+the)?\s+)?(?:camera|cam)(?:\s+number)?\s+(\d+)\b/);
    if (camMatch) {
      return `camera_select:${Number.parseInt(camMatch[1], 10)}`;
    }

    if (/\b(?:find|find camera|camera finder|open finder|scan camera|search camera)\b/.test(clean)) {
      return "camera_find";
    }
    if (/\b(?:activate|open|start|turn on|switch on|enable)\s+(?:the\s+)?(?:camera|cam)\b|\b(?:camera|cam)\s+on\b/.test(clean)) {
      return "camera_on";
    }
    if (/\b(?:deactivate|close|stop|turn off|switch off|disable)\s+(?:the\s+)?(?:camera|cam)\b|\b(?:camera|cam)\s+off\b/.test(clean)) {
      return "camera_off";
    }

    if (/\b(?:switch on and (?:switch )?off|switch on off|toggle)\s+(?:the\s+)?voice\b/.test(clean)) {
      return "toggle_voice";
    }
    if (/\b(?:switch on|turn on|activate|enable|start|unmute)\s+(?:the\s+)?voice\b|\bvoice on\b/.test(clean)) {
      return "voice_on";
    }
    if (/\b(?:switch off|turn off|deactivate|disable|stop|mute)\s+(?:the\s+)?voice\b|\bvoice off\b/.test(clean)) {
      return "voice_off";
    }
    if (clean === "mute") return "voice_off";
    if (clean === "unmute") return "voice_on";

    if (/\bmirror\b/.test(clean)) {
      if (/\b(?:on|enable|activate)\b/.test(clean)) return "mirror_on";
      if (/\b(?:off|disable|deactivate)\b/.test(clean)) return "mirror_off";
      return "mirror_toggle";
    }

    if (/\b(?:switch on and (?:switch )?off|switch on off|toggle)\s+(?:the\s+)?ai\b/.test(clean)) {
      return "ai_toggle";
    }
    if (/\b(?:switch on|turn on|activate|enable|start|resume)\s+(?:the\s+)?ai\b|\bai on\b/.test(clean)) {
      return "ai_on";
    }
    if (/\b(?:switch off|turn off|deactivate|disable|stop|pause)\s+(?:the\s+)?ai\b|\bai off\b/.test(clean)) {
      return "ai_off";
    }

    if (/\b(?:switch on and (?:switch )?off|switch on off|toggle)\s+(?:the\s+)?(?:mouse|cursor)\b/.test(clean)) {
      return "mouse_toggle";
    }
    if (/\b(?:switch on|turn on|activate|enable|start)\s+(?:the\s+)?(?:mouse|cursor)\b|\b(?:mouse|cursor) on\b/.test(clean)) {
      return "mouse_on";
    }
    if (/\b(?:switch off|turn off|deactivate|disable|close|stop)\s+(?:the\s+)?(?:mouse|cursor)\b|\b(?:mouse|cursor)\s+(?:off|close)\b/.test(clean)) {
      return "mouse_off";
    }

    if (/\b(?:start|turn on|enable|activate)\s+(?:all|everything)\b/.test(clean)) {
      return "start_all";
    }
    if (/\b(?:stop|turn off|disable|deactivate)\s+(?:all|everything)\b/.test(clean)) {
      return "stop_all";
    }

    if (clean === "normal screen" || /\b(?:full\s*to\s*full\s*screen|full\s*screen|fullscreen)\b/.test(clean)) {
      if (clean === "normal screen" || /\b(?:exit|leave|off|close|stop|disable|normal|restore)\b/.test(clean)) {
        return "fullscreen_off";
      }
      return "fullscreen_on";
    }
    if (/\b(?:expand|expanded|maximize|maximise)\b/.test(clean)) {
      return "expand";
    }

    if (/\b(?:close|hide)\s+(?:the\s+)?(?:settings|specs|guide|privacy|modal|dialog)\b/.test(clean)) {
      return "modal_close";
    }
    if (/\b(?:display|show guide|open guide|display guide)\b/.test(clean)) {
      return "guide_open";
    }
    if (/\b(?:open|show)\s+(?:the\s+)?(?:settings|specs)\b/.test(clean)) {
      return "tab_specs";
    }
    if (/\b(?:open|show)\s+(?:the\s+)?privacy\b/.test(clean)) {
      return "tab_privacy";
    }
    if (/\b(?:open|show)\s+(?:the\s+)?gestures\b/.test(clean)) {
      return "tab_gestures";
    }
    if (/\b(?:open|show)\s+(?:the\s+)?tune\b/.test(clean)) {
      return "tab_tune";
    }
    if (/\b(?:open|show)\s+(?:the\s+)?share(?:\s+drop)?\b/.test(clean)) {
      return "tab_share";
    }
    if (/\b(?:repository|repositories|open repository|open repositories|github repo)\b/.test(clean)) {
      return "repo_open";
    }

    if (/^(?:mini|minimize|go mini|open mini)$/.test(clean) || /\b(?:mini view|mini mode|mini viewer|minimize window|minimize gestureflow|gestureflow mini)\b/.test(clean)) {
      return "mini";
    }
    if (/^(?:exit|quit)$/.test(clean) || /\b(?:exit|quit)\s+gestureflow\b/.test(clean)) {
      return "exit";
    }
    if (/^(?:close|hide|sleep)$/.test(clean) || /\b(?:shadow sleep|hide gestureflow|close gestureflow|close app|close window|hide app|hide window|go to tray)\b/.test(clean)) {
      return "hide";
    }
    if (/\b(?:arise|arises|a rise|uh rise|rise|arrive|arrived|her eyes|a rice|gestureflow arise|open gestureflow|show gestureflow)\b/.test(clean) || /^(?:open|open app|show)$/.test(clean)) {
      return "show";
    }
    return null;
  }

  function cleanDictationText(raw, options = {}) {
    const languageMode = normalizeWisprLanguage(options.languageMode || "hinglish");
    const forceCloseStrip = Boolean(options.forceCloseStrip);
    let text = String(raw || "").trim();
    text = text.replace(
      /^(?:open\s+(?:listener|listner|wispr|whisper|whispr|vesper|with\s+spear|with\s+severe|this\s+per)(?:\s+(?:in\s+)?(?:indian\s+english|proper\s+hindi|hindi\s+english|hinglish|hindi|english))?|(?:listener|listner|wispr|whisper|vesper)\s+open)\b[\s,.:;-]*/i,
      ""
    );
    const closeMatch = text.match(
      /[\s,.:;-]*(?:(?:close|stop|clothes|closed|exit|end)\s+(?:listener|listner|wispr|whisper|whispr|vesper|with\s+spear|with\s+severe|this\s+per|with\s+her)|(?:listener|listner|wispr|whisper)\s+close|band\s+karo|बंद\s+करो|\b(?:check|cheque|chek))[.!?]*$/i
    );
    let closedByCommand = false;
    if (closeMatch) {
      closedByCommand = true;
      text = text.slice(0, closeMatch.index).trim();
    }

    if (languageMode === "en" || languageMode === "hinglish") {
      text = text
        .replace(/\b(?:uh|um|erm)\b/gi, "")
        .replace(/\b(?:drove\s+them|dhruv\s+gotham|dhruv\s+gautham|drew\s+gotham|dhruv\s+got\s+them)\b/gi, "Dhruv Gautam")
        .replace(/\b(?:vansh\s+chaudhary|once\s+chaudhary|vansh\s+choudhary|vansh\s+chaudhry)\b/gi, "Vansh Chaudhary")
        .replace(/\b(?:kaimnati|keimnati|carry\s*minati|kerry\s*minati|carrie\s*minati|cari\s*minati|kari\s*minati|kairi\s*minati|karri\s*minati|carry\s+me\s+nati|carey\s+minati|keriminati)\b/gi, "CarryMinati")
        .replace(/\b(?:tanmay\s+bhatt|tanmay\s+bhat|tanmay\s+bat|tanmay\s+but|thanmay\s+bhatt?)\b/gi, "Tanmay Bhat")
        .replace(/\b(?:thanmay|tonmay|tan\s+mai|tan\s+may|tanmy|tanmei)\b/gi, "Tanmay")
        .replace(/\b(?:ajey\s+nagar|ajay\s+nager|ajay\s+nagar)\b/gi, "Ajey Nagar")
        .replace(/\b(?:bhuvan\s+bam|bhuvan\s+bomb|bhuwan\s+bam|bhuvan\s+bum)\b/gi, "Bhuvan Bam")
        .replace(/\b(?:ashish\s+chanchlani|aashish\s+chanchlani|ashish\s+chanclani)\b/gi, "Ashish Chanchlani")
        .replace(/\b(?:triggered\s+insaan|triggered\s+insan|triggred\s+insaan)\b/gi, "Triggered Insaan")
        .replace(/\b(?:samay\s+raina|samai\s+raina|samey\s+raina)\b/gi, "Samay Raina")
        .replace(/\b(?:dhruv\s+rathee|dhruv\s+rathi)\b/gi, "Dhruv Rathee")
        .replace(/\b(?:virat\s+kohli|virat\s+koli)\b/gi, "Virat Kohli")
        .replace(/\b(?:m\.?\s*s\.?\s*dhoni|ms\s+doni)\b/gi, "MS Dhoni")
        .replace(/\b(?:or|of)\s+(?:just\s+airflow|jest\s+airflow|chest\s+airflow|just\s+air\s+flow|gesture\s*flow)(?:\s+(?:ai|a\s+i|a\s+clause|a))?\b/gi, "of GestureFlow AI")
        .replace(/\b(?:just\s+airflow|jest\s+airflow|chest\s+airflow|just\s+air\s+flow|gesture\s*flow)(?:\s+(?:ai|a\s+i|a\s+clause))?\b/gi, "GestureFlow AI")
        .replace(/\b(?:open\s+(?:wispr|whisper|vesper|with\s+spear))\b/gi, "OpenWhispr")
        .replace(/\b(?:blue\s*stacks)\b/gi, "BlueStacks")
        .replace(/\b(?:cursor\s*flow)\b/gi, "CursorFlow")
        .replace(/\b(?:anti\s*gravity)\b/gi, "Antigravity")
        .replace(/\b(?:media\s*pipe)\b/gi, "MediaPipe")
        .replace(/\b(?:you\s*tube)\b/gi, "YouTube")
        .replace(/\b(?:whats\s*app)\b/gi, "WhatsApp")
        .replace(/\b(?:linked\s*in)\b/gi, "LinkedIn")
        .replace(/\b(?:git\s*hub)\b/gi, "GitHub")
        .replace(/\b(open|on|in|from|to|check)\s+get\s+up\b/gi, "$1 GitHub")
        .replace(/\b(the|a|an|i|to|in|is|it|of|and|my|we)\s+\1\b/gi, "$1")
        .replace(/\bi\b/g, "I")
        .replace(/\bi'(m|ve|ll|d)\b/gi, (_, sfx) => `I'${sfx.toLowerCase()}`)
        .replace(/\b(im)\b/gi, "I'm")
        .replace(/\b(dont)\b/gi, "don't")
        .replace(/\b(cant)\b/gi, "can't")
        .replace(/\b(wont)\b/gi, "won't")
        .replace(/\b(didnt)\b/gi, "didn't")
        .replace(/\b(doesnt)\b/gi, "doesn't")
        .replace(/\b(youre)\b/gi, "you're")
        .replace(/\b(hes)\b/gi, "he's")
        .replace(/\b(shes)\b/gi, "she's")
        .replace(/\b(thats)\b/gi, "that's")
        .replace(/\b(theres)\b/gi, "there's")
        .replace(/^(Hey|Hi|Hello)\s+(?=my\s+name\s+is\b)/i, "$1, ");
    }

    if (closedByCommand || forceCloseStrip) {
      text = text.replace(/[\s,.:;-]+(?:the\s+clause|a\s+clause|clause)[.!?]*$/i, "").trim();
    }

    text = text.replace(/\s+/g, " ").trim();
    if (text && /^[a-z]/.test(text)) {
      text = text[0].toUpperCase() + text.slice(1);
    }
    return { text, closedByCommand };
  }

  class MobileVoiceController {
    constructor(handlers) {
      this.handlers = handlers || {};
      this.listening = false;
      this.wisprOpen = false;
      this.languageMode = normalizeWisprLanguage(
        (typeof localStorage !== "undefined" && localStorage.getItem("gestureflow_wispr_lang")) || DEFAULT_WISPR_LANGUAGE
      );
      this.recognition = null;
      this.lastActionAt = 0;
      this.lastActionKey = "";
      this.wisprSilenceTimer = null;
      this.wisprBuffer = "";
    }

    _recognitionLocaleForMode(forDictation) {
      if (!forDictation) return "en-IN";
      const meta = WISPR_LANGUAGE_MAP[normalizeWisprLanguage(this.languageMode)];
      return (meta && meta.bcp47) || "en-IN";
    }

    setLanguageMode(mode) {
      const next = normalizeWisprLanguage(mode);
      this.languageMode = next;
      try {
        if (typeof localStorage !== "undefined") localStorage.setItem("gestureflow_wispr_lang", next);
      } catch (_) {}
      if (window.GestureFlowAndroid && typeof window.GestureFlowAndroid.setWisprLanguage === "function") {
        try { window.GestureFlowAndroid.setWisprLanguage(next); } catch (_) {}
      }
      if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.gestureFlowiOS) {
        try {
          window.webkit.messageHandlers.gestureFlowiOS.postMessage({
            action: "setVoiceLanguage",
            lang: this.wisprOpen ? next : "en",
          });
        } catch (_) {}
      }
      if (this.recognition) {
        const wanted = this._recognitionLocaleForMode(this.wisprOpen);
        if (this.recognition.lang !== wanted) {
          this.recognition.lang = wanted;
          try { this.recognition.stop(); } catch (_) {}
        }
      }
      if (this.wisprOpen && this.handlers.onWisprState) {
        this.handlers.onWisprState(true, `Listening (${WISPR_LANGUAGE_LABELS[next] || next})…`);
      }
      return next;
    }

    isSupported() {
      return Boolean(window.SpeechRecognition || window.webkitSpeechRecognition || window.GestureFlowAndroid?.startVoice || window.webkit?.messageHandlers?.gestureFlowiOS);
    }

    toggleListening() {
      if (this.listening) {
        this.stop();
        return false;
      }
      return this.start();
    }

    start() {
      if (window.GestureFlowAndroid && typeof window.GestureFlowAndroid.startVoice === "function") {
        this.listening = true;
        window.GestureFlowAndroid.startVoice();
        if (this.handlers.onStatus) this.handlers.onStatus("Android voice listening", true);
        return true;
      }
      if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.gestureFlowiOS) {
        try {
          this.listening = true;
          window.webkit.messageHandlers.gestureFlowiOS.postMessage({
            action: "startVoice",
            lang: this.wisprOpen ? this.languageMode : "en",
          });
          if (this.handlers.onStatus) this.handlers.onStatus("iOS voice listening", true);
          return true;
        } catch (_) {}
      }
      const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!Rec) {
        this.listening = false;
        if (this.handlers.onStatus) {
          this.handlers.onStatus("Voice mic unavailable in this browser; native bridge ready", false);
        }
        return false;
      }
      if (this.listening && this.recognition) return true;
      try {
        const rec = new Rec();
        rec.lang = this._recognitionLocaleForMode(this.wisprOpen);
        rec.continuous = true;
        rec.interimResults = true;
        rec.maxAlternatives = 1;

        rec.onstart = () => {
          this.listening = true;
          if (this.handlers.onStatus) this.handlers.onStatus("Voice listening", true);
        };
        this._errorStreak = 0;
        rec.onresult = (event) => {
          this._errorStreak = 0;
          for (let i = event.resultIndex; i < event.results.length; i++) {
            const res = event.results[i];
            const best = res && res[0] ? res[0] : null;
            const transcript = best ? best.transcript : "";
            const conf = best && typeof best.confidence === "number" ? best.confidence : 1.0;
            this.handleTranscript(transcript, Boolean(res.isFinal), conf);
          }
        };
        rec.onerror = (err) => {
          const code = err && err.error ? err.error : "";
          if (code === "not-allowed" || code === "service-not-allowed") {
            this.listening = false;
            if (this.handlers.onStatus) this.handlers.onStatus("Mic permission blocked", false);
          } else if (code && code !== "no-speech" && code !== "aborted") {
            this._errorStreak = (this._errorStreak || 0) + 1;
            if (this._errorStreak >= 3) {
              this.listening = false;
              if (this.handlers.onStatus) this.handlers.onStatus(`Voice paused (${code})`, false);
            }
          }
        };
        rec.onend = () => {
          if (this.listening && this.recognition === rec) {
            setTimeout(() => {
              if (this.listening && this.recognition === rec) {
                try {
                  rec.lang = this._recognitionLocaleForMode(this.wisprOpen);
                  rec.start();
                } catch (_) {}
              }
            }, 220);
          } else if (!this.listening && this.handlers.onStatus) {
            this.handlers.onStatus("Voice off", false);
          }
        };
        this.recognition = rec;
        this.listening = true;
        rec.start();
        return true;
      } catch (_) {
        this.listening = false;
        return false;
      }
    }

    stop() {
      this.listening = false;
      clearTimeout(this.wisprSilenceTimer);
      if (window.GestureFlowAndroid && typeof window.GestureFlowAndroid.stopVoice === "function") {
        try { window.GestureFlowAndroid.stopVoice(); } catch (_) {}
      }
      if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.gestureFlowiOS) {
        try { window.webkit.messageHandlers.gestureFlowiOS.postMessage({ action: "stopVoice" }); } catch (_) {}
      }
      if (this.recognition) {
        try { this.recognition.stop(); } catch (_) {}
        this.recognition = null;
      }
      if (this.handlers.onStatus) this.handlers.onStatus("Voice off", false);
    }

    openWispr(languageOverride = null) {
      if (languageOverride) {
        this.languageMode = normalizeWisprLanguage(languageOverride);
        try {
          if (typeof localStorage !== "undefined") localStorage.setItem("gestureflow_wispr_lang", this.languageMode);
        } catch (_) {}
      }
      this.wisprOpen = true;
      this.wisprBuffer = "";
      this._resetWisprSilenceTimer();
      if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.gestureFlowiOS) {
        try {
          window.webkit.messageHandlers.gestureFlowiOS.postMessage({
            action: "setVoiceLanguage",
            lang: this.languageMode,
          });
        } catch (_) {}
      }
      if (this.recognition) {
        const wanted = this._recognitionLocaleForMode(true);
        if (this.recognition.lang !== wanted) {
          this.recognition.lang = wanted;
          try { this.recognition.stop(); } catch (_) {}
        }
      }
      if (!this.listening) this.start();
      if (this.handlers.onWisprState) {
        this.handlers.onWisprState(true, `Listening (${WISPR_LANGUAGE_LABELS[this.languageMode] || this.languageMode})…`);
      }
    }

    closeWispr(commitText = true) {
      clearTimeout(this.wisprSilenceTimer);
      this.wisprSilenceTimer = null;
      const finalText = this.wisprBuffer.trim();
      this.wisprOpen = false;
      this.wisprBuffer = "";
      if (window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.gestureFlowiOS) {
        try {
          window.webkit.messageHandlers.gestureFlowiOS.postMessage({
            action: "setVoiceLanguage",
            lang: "en",
          });
        } catch (_) {}
      }
      if (this.recognition && this.recognition.lang !== "en-IN") {
        this.recognition.lang = "en-IN";
        try { this.recognition.stop(); } catch (_) {}
      }
      if (this.handlers.onWisprState) this.handlers.onWisprState(false, "");
      if (commitText && finalText && this.handlers.onWisprCommit) {
        this.handlers.onWisprCommit(finalText);
      }
    }

    _resetWisprSilenceTimer() {
      clearTimeout(this.wisprSilenceTimer);
      this.wisprSilenceTimer = setTimeout(() => {
        if (this.wisprOpen) this.closeWispr(true);
      }, 6000);
    }

    handleTranscript(rawTranscript, isFinal = true, confidence = 1.0) {
      if (!rawTranscript || !String(rawTranscript).trim()) return null;

      if (this.wisprOpen) {
        this._resetWisprSilenceTimer();
        const { text, closedByCommand } = cleanDictationText(rawTranscript, {
          languageMode: this.languageMode,
        });
        if (text) {
          this.wisprBuffer = text;
        }
        if (this.handlers.onWisprState) {
          this.handlers.onWisprState(true, this.wisprBuffer || text || `Listening (${WISPR_LANGUAGE_LABELS[this.languageMode] || this.languageMode})…`);
        }
        if (closedByCommand) {
          this.closeWispr(true);
          return "wispr_close";
        }
        return "wispr_dictation";
      }

      if (isFinal && typeof confidence === "number" && confidence > 0 && confidence < 0.56) {
        return null;
      }

      const norm = normalizeVoicePhrase(rawTranscript);
      if (
        !isFinal &&
        /^(?:open|close|exit|mini|minimize|sleep|shadow|full|full\s+to|enable|disable|switch(?:\s+(?:on|off)(?:\s+and(?:\s+switch)?(?:\s+off)?)?)?|turn(?:\s+(?:on|off))?|start|stop|activate|deactivate|select(?:\s+the)?(?:\s+camera(?:\s+number)?)?|camera(?:\s+number)?|gesture|gestureflow)$/.test(
          norm
        )
      ) {
        return null;
      }

      const cmd = parseVoiceCommand(rawTranscript);
      if (!cmd) return null;
      if (!isFinal && (cmd === "mini" || cmd === "hide" || cmd === "exit")) {
        return null;
      }

      const now = performance.now();
      if (cmd === this.lastActionKey && now - this.lastActionAt < 900) {
        return null;
      }
      this.lastActionAt = now;
      this.lastActionKey = cmd;

      if (cmd === "wispr_open" || cmd.startsWith("wispr_open:")) {
        const lang = cmd.includes(":") ? cmd.split(":")[1] : null;
        this.openWispr(lang);
        return cmd;
      }
      if (cmd.startsWith("wispr_lang:")) {
        this.setLanguageMode(cmd.split(":")[1]);
      }
      if (this.handlers.onCommand) {
        this.handlers.onCommand(cmd, rawTranscript);
      }
      return cmd;
    }
  }

  window.GestureFlowVoice = {
    DEFAULT_WISPR_LANGUAGE,
    WISPR_LANGUAGES,
    parseVoiceCommand,
    normalizeVoicePhrase,
    normalizeWisprLanguage,
    getWisprLanguageLabel,
    searchWisprLanguages,
    cleanDictationText,
    WISPR_LANGUAGE_LABELS,
    MobileVoiceController,
  };
})();
