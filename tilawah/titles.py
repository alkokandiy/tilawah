"""Turn a YouTube title into something a Qur'an player can show.

The shelf showed whatever the uploader typed, so the list read as
"Soothing recitation of Surah Waqiah by Yasser al Dosari, MUST WATCH!!!"
next to "Juz Amma | Sheikh Yasser Al-Dossary" and a line of hashtags. The
same reciter appeared under four spellings and the surah was buried in the
middle of a sentence.

Where the surah and the reciter can be recovered, the row becomes
"056  Al-Waqi'ah  -  Yasser Al-Dosari" and sorts, scans and reads like the
rest of the application. Where they cannot — "Who is Allah?" is not a surah —
the title is cleaned of clickbait and left alone, because inventing a surah
number would be worse than a plain sentence.
"""

import difflib
import re
import unicodedata

from .surahs import SURAHS

# Dropped wholesale: it carries no information about the recitation.
NOISE = re.compile(
    r"(?i)\b(must\s*watch|beautiful|amazing|emotional|soothing|mesmeri[sz]ing|"
    r"heart\s*touching|tearful|best|rare|powerful|incredible|"
    r"quran\s+is\s+life|full\s*hd|hd|4k|official|subscribe)\b")
HASHTAG = re.compile(r"#\S+")
BRACKETS = re.compile(r"[\[\(]\s*(?:youtube|shorts|hd|4k|official[^\)\]]*)\s*[\]\)]", re.I)
AYAH = re.compile(r"(?i)\b(?:ayah?|verse)s?\s*[:\-]?\s*(\d+)\s*[-\u2013to]+\s*(\d+)")
ONE_AYAH = re.compile(r"(?i)\b(?:ayah?|verse)\s*[:\-]?\s*(\d+)\b")
RANGE = re.compile(r"[\[\(]\s*(\d+)\s*[-\u2013]\s*(\d+)\s*[\]\)]")
HONORIFIC = re.compile(r"(?i)\b(sheikh|shaikh|shaykh|sh\.|qari|dr\.?|al\s*-?\s*qari|"
                       r"recitation by|recited by|by)\b")


def _fold(text):
    """Lowercase, strip accents, drop everything but letters and digits."""
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _bare(name):
    """A surah name without its article, so Al-Waqi'ah matches Waqiah."""
    f = _fold(name)
    for art in ("al", "ar", "as", "ash", "at", "an", "ad"):
        if f.startswith(art) and len(f) > len(art) + 2:
            return f[len(art):]
    return f


# SURAHS rows are (number, translit, arabic, meaning, ayat, revelation).
# SURAHS rows are (number, translit, arabic, meaning, ayat, revelation).
# Several surahs are also ordinary given names — Muhammad, Maryam, Yusuf,
# Ibrahim, Nuh, Hud, Luqman, Taha. "Surah At-Tur by Muhammad Al-Luhaidan"
# was being read as surah 47, because the reciter is called Muhammad. These
# only count when the title actually says surah.
ALSO_NAMES = {12, 14, 19, 31, 47, 71, 10, 11, 20}
SAYS_SURAH = re.compile(r"(?i)\b(sura[ht]?|surat|surah)\b|\u0633\u0648\u0631\u0629")

AR_FIX = str.maketrans({"\u0623": "\u0627", "\u0625": "\u0627", "\u0622": "\u0627",
                        "\u0629": "\u0647", "\u0649": "\u064a"})


def _fold_ar(text):
    """Arabic without diacritics or spelling variants."""
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.translate(AR_FIX)
    return "".join(c for c in text if "\u0621" <= c <= "\u064a")


_SURAH_KEYS = []
_SURAH_AR = []
for _s in SURAHS:
    _SURAH_KEYS.append((_bare(_s[1]), _s[0]))
    _SURAH_KEYS.append((_fold(_s[1]), _s[0]))
    _ar = _fold_ar(_s[2])
    if len(_ar) >= 4:
        _SURAH_AR.append((_ar, _s[0]))
        if _ar.startswith("\u0627\u0644") and len(_ar) >= 6:
            # Without this, As-Saff reduces to two letters and matches
            # almost any Arabic sentence.
            _SURAH_AR.append((_ar[2:], _s[0]))
# Longest first, so Al-Mu'minun is not swallowed by Mu'min.
_SURAH_KEYS = sorted(set(_SURAH_KEYS), key=lambda kv: -len(kv[0]))
_SURAH_AR = sorted(set(_SURAH_AR), key=lambda kv: -len(kv[0]))

DROP_TOKENS = {"al", "el", "bin", "abu", "abd", "shaik", "shaikh", "shaykh",
               "sheikh", "dr", "ibn", "the", "and", "by", "qari", ""}

# Words that turn up in nearly every upload. Left in, they get fuzzy-matched
# against a nisba and produce a confident wrong name: Abdullah Qaulan was
# being credited for a recitation because "quran" is close to "qaulan".
TITLE_STOP = {"quran", "qur", "koran", "recitation", "recitations", "reciting",
              "surah", "sura", "surat", "ayah", "ayat", "aya", "verse",
              "verses", "complete", "full", "live", "shorts", "short",
              "youtube", "video", "audio", "taraweeh", "tarawih", "juz",
              "amma", "part", "edition", "translation", "english", "arabic",
              "islamic", "islam", "allah", "god", "with", "from", "for",
              "this", "that", "his", "her", "you", "your", "life", "heart",
              "beautiful", "voice", "sheikh", "shaikh", "centre", "center"}


def _words(text):
    return [w for w in re.split(r"[^a-z0-9]+", str(text).lower())
            if w and w not in DROP_TOKENS]


def find_surah(title, skip=""):
    """The surah this title names, or None.

    `skip` is text to ignore \u2014 normally the reciter, since several reciters
    are named after surahs.
    """
    raw = str(title)
    # "Surah 19" and "Surah Maryam" are both common, and what follows the
    # word surah beats anything found loose in the sentence.
    m = re.search(r"(?i)\bsura[ht]?\s+(\d{1,3})\b", raw)
    if m and 1 <= int(m.group(1)) <= 114:
        return int(m.group(1))
    m = re.search(r"(?i)\bsura[ht]?\s+([\w'\u2019\-]+(?:\s+[\w'\u2019\-]+)?)", raw)
    if m:
        named = _named(m.group(1))
        if named:
            return named

    ar = _fold_ar(raw)
    for key, num in _SURAH_AR:
        if key in ar:
            return num

    folded = _fold(raw)
    for word in _words(skip):
        folded = folded.replace(word, " ")
    if not folded:
        return None
    says = bool(SAYS_SURAH.search(raw))
    for key, num in _SURAH_KEYS:
        if len(key) >= 4 and key in folded:
            if num in ALSO_NAMES and not says:
                continue
            return num
    return None


def _named(text):
    """The surah a short phrase names, matched whole rather than inside."""
    folded = _fold(text)
    bare = _bare(text)
    for key, num in _SURAH_KEYS:
        if len(key) >= 3 and key in (folded, bare):
            return num
    for key, num in _SURAH_KEYS:
        if len(key) >= 4 and folded.startswith(key):
            return num
    return None


def find_reciter(title, names):
    """The known reciter this title credits, or None.

    Reciters share first names — Ahmad Al-Ajmy and Ahmad Al Amin, Mohammed
    Al-Hafiz and Mohammed Al-Lohaidan — so matching on the longest or first
    token picks whoever comes first in the catalogue. The nisba is what tells
    them apart, and it survives transliteration: Lohaidan/Luhaidan score 0.88
    while Ajmy/Amin score 0.50, which is a wide enough gap to trust.
    """
    if not names:
        return None
    words = _words(title)
    if not words:
        return None
    words = [w for w in words if w not in TITLE_STOP]
    if not words:
        return None
    scored = []
    for name in names:
        toks = _words(name)
        if not toks:
            continue
        nisba = toks[-1]
        if len(nisba) < 4:
            continue
        near, at = 0.0, -1
        for i, w in enumerate(words):
            r = difflib.SequenceMatcher(None, nisba, w).ratio()
            if r > near:
                near, at = r, i
        if near < 0.70:
            continue
        first = toks[0]
        first_at = next(
            (i for i, w in enumerate(words)
             if difflib.SequenceMatcher(None, first, w).ratio() > 0.72), -1)
        # One word cannot be both halves of the evidence. "Surah Maryam |
        # Ahmad Al Amin" was credited to Ahmad Talib bin Humaid because the
        # single word Ahmad matched the first name and, loosely, Humaid.
        if first_at == at:
            continue
        first_too = first_at >= 0   # Mohammed/Muhammad scores 0.75
        # A short nisba is not evidence on its own: Ahmad Saud was winning
        # "by Sheikh Saud Al-Juma'a" on the four letters of Saud alone. Short
        # ones must have the first name with them.
        if len(nisba) < 6 and not first_too:
            continue
        # And the first name is what separates two reciters who share a
        # nisba, such as Asim and Mohammed Al-Lohaidan.
        # The first name has to outweigh a nisba that matches exactly, or
        # Asim Al-Luhaidan beats Mohammed Al-Lohaidan on a title that plainly
        # says Muhammad.
        scored.append((near + (0.30 if first_too else 0.0), name))
    if not scored:
        return None
    scored.sort(key=lambda t: -t[0])
    top, who = scored[0]
    if top < 0.80:
        return None
    # Two reciters can share a nisba (Asim and Mohammed Al-Lohaidan). When
    # the title does not say which, saying nothing is right: a wrong name
    # against a saved recitation is worse than a missing one.
    if len(scored) > 1 and top - scored[1][0] < 0.15:
        return None
    return who


def clean(title):
    """Strip clickbait, hashtags and decoration; keep the words."""
    t = str(title or "")
    t = HASHTAG.sub(" ", t)
    t = BRACKETS.sub(" ", t)
    t = NOISE.sub(" ", t)
    t = "".join(c for c in t if unicodedata.category(c)[0] != "S"
                or c in "\u00b7-")
    t = re.sub(r"\s*[|/]\s*", " \u00b7 ", t)
    t = re.sub(r"[!]{2,}", "", t)
    t = re.sub(r"[\s\u00b7,\-\u2013]*$", "", t)
    t = re.sub(r"^[\s\u00b7,\-\u2013]*", "", t)
    t = re.sub(r"\s{2,}", " ", t)
    t = re.sub(r"(?:\s*\u00b7\s*){2,}", " \u00b7 ", t)
    return t.strip()


def pretty(title, reciter_names=(), width=0):
    """A shelf row: surah, ayat and reciter when they can be recovered."""
    raw = str(title or "")
    who = find_reciter(raw, reciter_names)
    num = find_surah(raw, skip=who or "")

    ayat = ""
    m = AYAH.search(raw) or RANGE.search(raw)
    if m:
        ayat = f"{m.group(1)}-{m.group(2)}"
    else:
        m = ONE_AYAH.search(raw)
        if m:
            ayat = m.group(1)

    if num:
        s = next((x for x in SURAHS if x[0] == num), None)
        bits = [f"{num:03d} {s[1]}" if s else f"{num:03d}"]
        if ayat:
            bits.append(f"ayah {ayat}")
        if who:
            bits.append(who)
        out = "  \u00b7  ".join(bits)
    else:
        out = clean(raw)
        if who and find_reciter(out, [who]) is None:
            out = f"{out}  \u00b7  {who}"
        out = HONORIFIC.sub("", out)
        out = re.sub(r"\s{2,}", " ", out).strip(" \u00b7-")

    if width and len(out) > width:
        out = out[:max(1, width - 1)].rstrip() + "\u2026"
    return out or clean(raw) or "untitled"
