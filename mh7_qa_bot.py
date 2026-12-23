"""
MH7 Smart Q&A Bot V6 (Encyclopedia + Islamic & Seerah + Verified Quran + Wikipedia + Multi-Platform Web Search!)
Chalane ka tareeqa:
    py mh7_qa_bot.py
Poora verified Quran offline save karne ke liye (optional, 1-time):
    py download_quran.py
"""
import html
import json
import re
import urllib.parse
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path

QA_FILE = Path("data/qa_pairs.jsonl")
QURAN_FILE = Path("data/quran_complete.json")

ROMAN_URDU_HINTS = {
    "kia", "kya", "haal", "hai", "hain", "ho", "hoon", "main", "mein", "aap",
    "tum", "tumhara", "tumhari", "kaun", "kon", "kaise", "kaisa", "kaisi",
    "nahi", "nhi", "mujhe", "mujhey", "batao", "karo", "kr", "karna", "acha",
    "theek", "shukriya", "salam", "assalam", "walaikum", "mera", "meri", "mere",
    "naam", "allah", "hafiz", "pr", "par", "saab", "sab", "se", "pehla", "pehli",
    "insaan", "tha", "thi", "thay", "duniya", "img", "bna", "bana", "banao",
    "kaam", "kab", "kahan", "kitna", "kitne", "kitni", "hua", "hui", "hue", "ko",
    "ke", "ki", "ka", "aur", "ya", "lekin", "ab", "aaj", "samandar", "darya", "dam",
    "badshah", "ameer", "kheti", "baari", "abadi", "detail", "nabi", "sahaba",
    "farishte", "frasitey", "quran", "ayat", "surah", "wahi", "hijrat", "ghazwa",
    "hazrat", "baray", "barey",
}

WIKI_STOPWORDS = ROMAN_URDU_HINTS | {
    "who", "what", "when", "where", "why", "how", "is", "are", "was", "were",
    "tell", "me", "about", "the", "of", "in", "on", "to", "for", "and", "a", "an",
    "details", "info", "history", "story", "biography",
}


def detect_language(text: str) -> str:
    if re.search(r"[\u0600-\u06FF]", text):
        return "ur"
    words = set(re.findall(r"[a-z]+", text.lower()))
    if words & ROMAN_URDU_HINTS:
        return "roman_ur"
    return "en"


def normalize(text: str) -> str:
    return re.sub(r"[^\w\s\u0600-\u06FF]", "", text.lower()).strip()


def load_qa():
    items = []
    if QA_FILE.exists():
        for line in QA_FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if line:
                items.append(json.loads(line))
    return items


def load_quran():
    if QURAN_FILE.exists():
        try:
            return json.loads(QURAN_FILE.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None


def _fetch_json(url: str, timeout: int = 6):
    req = urllib.request.Request(url, headers={"User-Agent": "MH7Bot/6.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def quran_lookup(user_msg: str, quran_data=None, use_online: bool = True):
    s = user_msg.strip().lower()

    m_ayah = re.search(r"(?:ayah|ayat|verse)?\s*(\d{1,3})\s*:\s*(\d{1,3})\b", s)
    if m_ayah:
        sn, an = int(m_ayah.group(1)), int(m_ayah.group(2))
        if 1 <= sn <= 114 and an >= 1:
            if quran_data and sn <= len(quran_data):
                surah = quran_data[sn - 1]
                if an <= len(surah["ayahs"]):
                    a = surah["ayahs"][an - 1]
                    return f"Surah {surah['name']} ({sn}:{an})\nArabic: {a['ar']}\nUrdu: {a['ur']}"
            if use_online:
                try:
                    data = _fetch_json(
                        f"https://api.alquran.cloud/v1/ayah/{sn}:{an}/editions/quran-uthmani,ur.jalandhry"
                    )["data"]
                    ar_text, ur_text = data[0]["text"], data[1]["text"]
                    sname = data[0]["surah"]["englishName"]
                    return f"Surah {sname} ({sn}:{an})\nArabic: {ar_text}\nUrdu: {ur_text}"
                except Exception:
                    return None

    m_surah = re.search(r"\bsurah\s+(\d{1,3})\b", s)
    if m_surah:
        sn = int(m_surah.group(1))
        if 1 <= sn <= 114:
            if quran_data and sn <= len(quran_data):
                surah = quran_data[sn - 1]
                lines = [f"Surah {surah['name']} ({surah['arabicName']}) — {len(surah['ayahs'])} Ayahs ({surah['revelationType']})"]
                for a in surah["ayahs"][:10]:
                    lines.append(f"{a['number']}. {a['ar']}\n   Urdu: {a['ur']}")
                if len(surah["ayahs"]) > 10:
                    lines.append(f"... (mazeed {len(surah['ayahs']) - 10} ayahs ke liye likhein: {sn}:11)")
                return "\n".join(lines)
            if use_online:
                try:
                    data = _fetch_json(
                        f"https://api.alquran.cloud/v1/surah/{sn}/editions/quran-uthmani,ur.jalandhry"
                    )["data"]
                    ar_s, ur_s = data[0], data[1]
                    lines = [f"Surah {ar_s['englishName']} ({ar_s['name']}) — {len(ar_s['ayahs'])} Ayahs ({ar_s['revelationType']})"]
                    for a_ar, a_ur in list(zip(ar_s["ayahs"], ur_s["ayahs"]))[:10]:
                        lines.append(f"{a_ar['numberInSurah']}. {a_ar['text']}\n   Urdu: {a_ur['text']}")
                    if len(ar_s["ayahs"]) > 10:
                        lines.append(f"... (mazeed {len(ar_s['ayahs']) - 10} ayahs ke liye likhein: {sn}:11)")
                    return "\n".join(lines)
                except Exception:
                    return None
    return None


def wiki_lookup(query: str):
    cleaned_words = [w for w in re.findall(r"[a-zA-Z0-9]+", query) if w.lower() not in WIKI_STOPWORDS]
    clean_q = " ".join(cleaned_words) if cleaned_words else query.strip()

    # 1. Direct summary lookup
    try:
        title = urllib.parse.quote(clean_q.replace(" ", "_"))
        data = _fetch_json(f"https://en.wikipedia.org/api/rest_v1/page/summary/{title}", timeout=4)
        extract = data.get("extract", "").strip()
        if extract:
            return extract[:450]
    except Exception:
        pass

    # 2. Smart Wikipedia Search API (finds best article even for messy questions!)
    try:
        sr = urllib.parse.quote(clean_q)
        s_url = f"https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={sr}&format=json&srlimit=1"
        results = _fetch_json(s_url, timeout=4).get("query", {}).get("search", [])
        if results:
            best_title = urllib.parse.quote(results[0]["title"].replace(" ", "_"))
            data = _fetch_json(f"https://en.wikipedia.org/api/rest_v1/page/summary/{best_title}", timeout=4)
            extract = data.get("extract", "").strip()
            if extract:
                return f"[{results[0]['title']}] {extract[:450]}"
    except Exception:
        pass
    return None


def web_platform_search(query: str, max_results: int = 2):
    """Free public DuckDuckGo HTML search (no login/password needed)."""
    sites = [
        ("Web", ""),
        ("YouTube", "site:youtube.com"),
        ("Instagram", "site:instagram.com"),
        ("Threads", "site:threads.net"),
        ("LinkedIn", "site:linkedin.com"),
        ("X", "site:x.com"),
    ]
    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    lines = []
    for name, op in sites:
        q = f"{op} {query}".strip() if op else query
        try:
            url = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(q)
            req = urllib.request.Request(url, headers={"User-Agent": ua})
            with urllib.request.urlopen(req, timeout=5) as resp:
                page = resp.read().decode("utf-8", errors="ignore")
            hits = re.findall(
                r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
                page,
                flags=re.S,
            )
            if hits:
                lines.append(f"[{name}]")
                for href, title_raw in hits[:max_results]:
                    if "uddg=" in href:
                        href = urllib.parse.parse_qs(urllib.parse.urlparse(href).query).get("uddg", [href])[0]
                    title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", title_raw))).strip()
                    lines.append(f"- {title}: {href}")
        except Exception:
            pass
    return "\n".join(lines) if lines else None


def smart_reply(
    user_msg: str,
    qa_items,
    quran_data=None,
    use_wiki: bool = True,
    use_quran_api: bool = True,
    use_web: bool = True,
) -> str:
    # 0. Exact verified Quran ayah/surah lookup
    q_ans = quran_lookup(user_msg, quran_data=quran_data, use_online=use_quran_api)
    if q_ans:
        return q_ans

    norm_u = normalize(user_msg)
    lang = detect_language(user_msg)
    if not norm_u:
        return "Please type your question." if lang == "en" else "Baraye meharbani apna sawal likhein."

    # 1. Exact & longest tag keyword match
    for item in qa_items:
        if normalize(item["q"]) == norm_u:
            return item["a"]
    best_tag_len, best_tag_ans = 0, None
    for item in qa_items:
        for tag in item.get("tags", []):
            nt = normalize(tag)
            if not nt:
                continue
            if nt == norm_u:
                return item["a"]
            if len(nt) >= 4 and nt in norm_u and len(nt) > best_tag_len:
                best_tag_len, best_tag_ans = len(nt), item["a"]
    if best_tag_ans:
        return best_tag_ans

    # 2. Fuzzy similarity match
    best_score, best_ans = 0.0, None
    u_words = set(norm_u.split())
    for item in qa_items:
        nq = normalize(item["q"])
        sim = SequenceMatcher(None, norm_u, nq).ratio()
        q_words = set(nq.split())
        ov = len(u_words & q_words) / max(len(u_words | q_words), 1)
        sc = max(sim, ov)
        if sc > best_score:
            best_score, best_ans = sc, item["a"]
    if best_score >= 0.68 and best_ans:
        return best_ans

    # 3. Smart live Wikipedia Search
    if use_wiki and len(norm_u) >= 3:
        wiki = wiki_lookup(user_msg)
        if wiki:
            return wiki

    # 4. Multi-platform public web search (Web, YouTube, Instagram, Threads, LinkedIn, X)
    if use_web and len(norm_u) >= 3:
        web_res = web_platform_search(user_msg)
        if web_res:
            return web_res

    if lang == "ur":
        return "معذرت، مجھے ابھی اس سوال کا جواب نہیں ملا۔ آپ اسے data/qa_pairs.jsonl میں شامل کر سکتے ہیں!"
    if lang == "roman_ur":
        return "Maazrat, mujhe abhi is sawal ka jawab nahi mila. Aap isay data/qa_pairs.jsonl mein add kar sakte hain!"
    return "Sorry, I couldn't find that answer yet. You can teach me by adding it to data/qa_pairs.jsonl!"


def main():
    qa_items = load_qa()
    quran_data = load_quran()
    q_status = f"Offline Quran ({len(quran_data)} Surahs)" if quran_data else "Live Quran API"
    print(f"=== MH7 Smart Q&A V6 Ready ({len(qa_items)} Entries | {q_status} | Wikipedia + Multi-Platform Web Search) ===")
    print("Tip: 'ayah 2:255', 'surah 1', ya kisi bhi mulk/shakhs/tareekh ka sawal poochhein.")
    print("Band karne ke liye 'exit' likhein.\n")
    while True:
        q = input("Aap: ").strip()
        if q.lower() in ("exit", "quit"):
            break
        print("MH7:", smart_reply(q, qa_items, quran_data=quran_data))


if __name__ == "__main__":
    main()
