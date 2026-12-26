import re
from typing import Any, Dict

# Common spoken Hindi -> natural everyday Romanized Hinglish overrides (100% offline)
_HINGLISH_LEXICON: Dict[str, str] = {
    "मैं": "main",
    "में": "mein",
    "हूँ": "hoon",
    "हूं": "hoon",
    "है": "hai",
    "हैं": "hain",
    "हो": "ho",
    "था": "tha",
    "थी": "thi",
    "थे": "the",
    "थीं": "theen",
    "नहीं": "nahi",
    "नही": "nahi",
    "ना": "na",
    "हाँ": "haan",
    "हां": "haan",
    "जी": "ji",
    "क्या": "kya",
    "क्यों": "kyun",
    "कैसे": "kaise",
    "कैसा": "kaisa",
    "कैसी": "kaisi",
    "कब": "kab",
    "कहाँ": "kahan",
    "कहां": "kahan",
    "यहाँ": "yahan",
    "यहां": "yahan",
    "वहाँ": "wahan",
    "वहां": "wahan",
    "जहाँ": "jahan",
    "जहां": "jahan",
    "कौन": "kaun",
    "किस": "kis",
    "किसका": "kiska",
    "किसकी": "kiski",
    "किसको": "kisko",
    "किसे": "kise",
    "और": "aur",
    "या": "ya",
    "कि": "ki",
    "की": "ki",
    "का": "ka",
    "के": "ke",
    "को": "ko",
    "से": "se",
    "ने": "ne",
    "पर": "par",
    "पे": "pe",
    "तक": "tak",
    "भी": "bhi",
    "तो": "toh",
    "ही": "hi",
    "यह": "yeh",
    "ये": "ye",
    "वह": "woh",
    "वो": "wo",
    "इस": "is",
    "उस": "us",
    "इन": "in",
    "उन": "un",
    "हम": "hum",
    "तुम": "tum",
    "आप": "aap",
    "तू": "tu",
    "मेरा": "mera",
    "मेरी": "meri",
    "मेरे": "mere",
    "तेरा": "tera",
    "तेरी": "teri",
    "तेरे": "tere",
    "हमारा": "hamara",
    "हमारी": "hamari",
    "हमारे": "hamare",
    "तुम्हारा": "tumhara",
    "तुम्हारी": "tumhari",
    "तुम्हारे": "tumhare",
    "आपका": "aapka",
    "आपकी": "aapki",
    "आपके": "aapke",
    "इसका": "iska",
    "इसकी": "iski",
    "इसके": "iske",
    "उसका": "uska",
    "उसकी": "uski",
    "उसके": "uske",
    "उनका": "unka",
    "उनकी": "unki",
    "उनके": "unke",
    "अपना": "apna",
    "अपनी": "apni",
    "अपने": "apne",
    "मुझे": "mujhe",
    "तुझे": "tujhe",
    "तुम्हें": "tumhein",
    "हमें": "humein",
    "उसे": "use",
    "इसे": "ise",
    "उन्हें": "unhein",
    "इन्हें": "inhein",
    "सब": "sab",
    "सभी": "sabhi",
    "कुछ": "kuch",
    "कोई": "koi",
    "किसी": "kisi",
    "बहुत": "bahut",
    "ज़्यादा": "zyada",
    "ज्यादा": "zyada",
    "कम": "kam",
    "थोड़ा": "thoda",
    "थोड़ी": "thodi",
    "थोड़े": "thode",
    "अच्छा": "accha",
    "अच्छी": "acchi",
    "अच्छे": "acche",
    "बुरा": "bura",
    "ठीक": "theek",
    "सही": "sahi",
    "गलत": "galat",
    "बड़ा": "bada",
    "बड़ी": "badi",
    "बड़े": "bade",
    "छोटा": "chhota",
    "छोटी": "chhoti",
    "छोटे": "chhote",
    "नया": "naya",
    "नयी": "nayi",
    "नई": "nayi",
    "नए": "naye",
    "पुराना": "purana",
    "पूरा": "poora",
    "पूरी": "poori",
    "पूरे": "poore",
    "अगर": "agar",
    "मगर": "magar",
    "लेकिन": "lekin",
    "फिर": "phir",
    "अभी": "abhi",
    "अब": "ab",
    "जब": "jab",
    "तब": "tab",
    "कभी": "kabhi",
    "हमेशा": "hamesha",
    "आज": "aaj",
    "कल": "kal",
    "रात": "raat",
    "दिन": "din",
    "समय": "samay",
    "वक्त": "waqt",
    "वक़्त": "waqt",
    "बात": "baat",
    "काम": "kaam",
    "नाम": "naam",
    "घर": "ghar",
    "दिल": "dil",
    "प्यार": "pyaar",
    "दोस्त": "dost",
    "भाई": "bhai",
    "बहन": "behen",
    "यार": "yaar",
    "लोग": "log",
    "लोगों": "logon",
    "दुनिया": "duniya",
    "ज़िंदगी": "zindagi",
    "ज़िन्दगी": "zindagi",
    "जिंदगी": "zindagi",
    "गाँव": "gaon",
    "गांव": "gaon",
    "साथ": "saath",
    "पास": "paas",
    "लिए": "liye",
    "बिना": "bina",
    "बाद": "baad",
    "पहले": "pehle",
    "पहला": "pehla",
    "पहली": "pehli",
    "मतलब": "matlab",
    "समझ": "samajh",
    "पता": "pata",
    "ज़रूर": "zaroor",
    "जरूर": "zaroor",
    "शायद": "shayad",
    "बिल्कुल": "bilkul",
    "सिर्फ": "sirf",
    "सिर्फ़": "sirf",
    "क्योंकि": "kyunki",
    "इसलिए": "isliye",
    "जैसे": "jaise",
    "वैसे": "waise",
    "ऐसे": "aise",
    "वैसा": "waisa",
    "ऐसा": "aisa",
    "जो": "jo",
    "रहा": "raha",
    "रही": "rahi",
    "रहे": "rahe",
    "हुआ": "hua",
    "हुई": "hui",
    "हुए": "hue",
    "गया": "gaya",
    "गयी": "gayi",
    "गई": "gayi",
    "गए": "gaye",
    "कर": "kar",
    "करना": "karna",
    "करता": "karta",
    "करती": "karti",
    "करते": "karte",
    "करो": "karo",
    "किया": "kiya",
    "रखो": "rakho",
    "देखो": "dekho",
    "देख": "dekh",
    "सुनो": "suno",
    "सुन": "sun",
    "चलो": "chalo",
    "चल": "chal",
    "आओ": "aao",
    "जाओ": "jaao",
    "बोलो": "bolo",
    "बताओ": "batao",
    "देना": "dena",
    "लेना": "lena",
    "दे": "de",
    "ले": "le",
    "वाला": "wala",
    "वाली": "wali",
    "वाले": "wale",
    "अरे": "arey",
    "ओह": "oh",
    "वाह": "wah",
    "रुको": "ruko",
    "रुक": "ruk",
    "भाईसाहब": "bhaisahab",
    "भैया": "bhaiya",
    "सर": "sir",
    "ज़रा": "zara",
    "जरा": "zara",
}

_NUKTA_MAP: Dict[str, str] = {
    "क\u093c": "q",
    "ख\u093c": "kh",
    "ग\u093c": "gh",
    "ज\u093c": "z",
    "ड\u093c": "d",
    "ढ\u093c": "dh",
    "फ\u093c": "f",
    "य\u093c": "y",
    "क़": "q",
    "ख़": "kh",
    "ग़": "gh",
    "ज़": "z",
    "ड़": "d",
    "ढ़": "dh",
    "फ़": "f",
    "य़": "y",
}

_VOWELS: Dict[str, str] = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo",
    "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au",
    "ऑ": "o", "ऍ": "e",
}

_MATRAS: Dict[str, str] = {
    "ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "oo",
    "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au",
    "ॉ": "o", "ॅ": "e",
}

_CONSONANTS: Dict[str, str] = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "ळ": "l", "व": "v",
    "श": "sh", "ष": "sh", "स": "s", "ह": "h",
}

_DIGITS: Dict[str, str] = {
    "०": "0", "१": "1", "२": "2", "३": "3", "४": "4",
    "५": "5", "६": "6", "७": "7", "८": "8", "९": "9",
}

_HALANT = "\u094d"
_NUKTA = "\u093c"
_ANUSVARA = "\u0902"
_CHANDRABINDU = "\u0901"
_VISARGA = "\u0903"

_DEVA_RE = re.compile(r"[\u0900-\u097F]")
_WORD_RE = re.compile(r"[\u0900-\u097F]+")


def contains_devanagari(text: str) -> bool:
    return bool(text and _DEVA_RE.search(text))


def _transliterate_word(word: str) -> str:
    if word in _HINGLISH_LEXICON:
        return _HINGLISH_LEXICON[word]

    # Strip Devanagari danda/double-danda inside token
    chars = list(word.replace("।", ".").replace("॥", "."))
    n = len(chars)
    tokens = []  # list of [roman, is_consonant_with_inherent_a]
    i = 0

    while i < n:
        ch = chars[i]
        # Handle nukta combined with preceding consonant
        if i + 1 < n and chars[i + 1] == _NUKTA and (ch + _NUKTA) in _NUKTA_MAP:
            base = _NUKTA_MAP[ch + _NUKTA]
            i += 2
            tokens.append([base, True])
            continue
        if ch in _NUKTA_MAP:
            tokens.append([_NUKTA_MAP[ch], True])
            i += 1
            continue
        if ch in _CONSONANTS:
            tokens.append([_CONSONANTS[ch], True])
            i += 1
            continue
        if ch in _MATRAS:
            if tokens and tokens[-1][1]:
                tokens[-1][1] = False
            tokens.append([_MATRAS[ch], False])
            i += 1
            continue
        if ch == _HALANT:
            if tokens and tokens[-1][1]:
                tokens[-1][1] = False
            i += 1
            continue
        if ch in _VOWELS:
            tokens.append([_VOWELS[ch], False])
            i += 1
            continue
        if ch in (_ANUSVARA, _CHANDRABINDU):
            # Nasal 'm' before bilabials, otherwise 'n'
            nxt = chars[i + 1] if i + 1 < n else ""
            nasal = "m" if nxt in ("प", "फ", "ब", "भ", "म") else "n"
            tokens.append([nasal, False])
            i += 1
            continue
        if ch == _VISARGA:
            tokens.append(["h", False])
            i += 1
            continue
        if ch in _DIGITS:
            tokens.append([_DIGITS[ch], False])
            i += 1
            continue
        if ch == _NUKTA:
            i += 1
            continue
        tokens.append([ch, False])
        i += 1

    # Hindi schwa deletion rule (simplified, accurate for everyday speech):
    # - Delete final inherent 'a' if word has 2+ tokens
    # - Delete medial inherent 'a' in VC-CV pattern when preceded by vowel-bearing token and followed by consonant+vowel
    out = []
    tlen = len(tokens)
    for idx, (rom, has_a) in enumerate(tokens):
        if has_a:
            is_last = (idx == tlen - 1)
            prev_is_vowel = idx > 0 and (tokens[idx - 1][1] or tokens[idx - 1][0] in ("a", "aa", "i", "e", "o", "u", "oo", "ai", "au", "ee", "ri"))
            next_is_matra_c = (
                idx + 2 < tlen
                and tokens[idx + 1][1] is True
                and tokens[idx + 2][0] in ("a", "aa", "i", "e", "o", "u", "oo", "ai", "au", "ee", "ri")
            )
            if is_last and tlen > 1:
                out.append(rom)
            elif prev_is_vowel and next_is_matra_c and not is_last:
                # e.g., sa-m(a)-jh-na / ka-m(a)-ra
                out.append(rom)
            else:
                out.append(rom + "a")
        else:
            out.append(rom)

    return "".join(out)


def devanagari_to_hinglish(text: str) -> str:
    """Converts Hindi Devanagari words into Romanized Hinglish offline while preserving English/punctuation."""
    if not text:
        return text
    converted = text.replace("।", ".").replace("॥", ".")
    if not contains_devanagari(converted):
        return converted
    return _WORD_RE.sub(lambda m: _transliterate_word(m.group(0)), converted)


def transliterate_transcript_to_hinglish(transcript_data: Dict[str, Any]) -> Dict[str, Any]:
    """Converts segments, words, and full_text in a transcript dict from Devanagari Hindi to Hinglish offline."""
    if not transcript_data:
        return transcript_data

    changed = False
    for seg in transcript_data.get("segments") or []:
        raw_txt = str(seg.get("text") or "")
        new_txt = devanagari_to_hinglish(raw_txt)
        if new_txt != raw_txt:
            changed = True
        seg["text"] = new_txt
        for w in seg.get("words") or []:
            rw = str(w.get("word") or "")
            nw = devanagari_to_hinglish(rw)
            if nw != rw:
                changed = True
            w["word"] = nw

    for w in transcript_data.get("words") or []:
        rw = str(w.get("word") or "")
        nw = devanagari_to_hinglish(rw)
        if nw != rw:
            changed = True
        w["word"] = nw

    full = str(transcript_data.get("full_text") or "")
    new_full = devanagari_to_hinglish(full)
    if new_full != full:
        changed = True
    transcript_data["full_text"] = new_full or " ".join(s.get("text", "") for s in (transcript_data.get("segments") or []))
    transcript_data["translated_to"] = "hinglish"
    if changed or (transcript_data.get("language") or "").lower().startswith("hi"):
        transcript_data["language"] = "hinglish"
        prev_src = str(transcript_data.get("source") or "whisper")
        if "hinglish" not in prev_src:
            transcript_data["source"] = f"{prev_src}+hinglish_offline"
    return transcript_data
