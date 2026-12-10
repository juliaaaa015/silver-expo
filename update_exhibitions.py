
# Silver Expo 2.1
# 銀髮展覽資訊自動蒐集系統

import json
import re
import time
import hashlib
import unicodedata

from pathlib import Path
from datetime import datetime, date
from zoneinfo import ZoneInfo
from urllib.request import Request, urlopen
from urllib.parse import urlsplit, urljoin
from urllib.robotparser import RobotFileParser
from urllib.error import HTTPError
from html.parser import HTMLParser

BASE = Path(__file__).resolve().parent
DATA_FILE = BASE / "exhibitions.json"

NOW = datetime.now(ZoneInfo("Asia/Taipei"))
TODAY = NOW.date().isoformat()

AGENT = "SilverExpoStudentProject/2.0"

# ==========================
# 官方展覽來源
# ==========================

SOURCES = [
    ("atlife", "臺灣輔具暨長期照護大展",
     "台灣", "https://www.chanchao.com.tw/ATLife/",
     ["輔具", "長照"]),

    ("medical-taiwan", "台灣國際醫療暨健康照護展",
     "台灣", "https://www.medicaltaiwan.com.tw/",
     ["輔具", "智慧醫療"]),

    ("hcr", "日本國際福祉機器展",
     "日本", "https://hcr.or.jp/en/exhibitors/",
     ["輔具", "長照"]),

    ("dmea", "德國數位醫療展",
     "德國",
     "https://dmea.de/en/trade-fair/plan-your-visit/opening-hours/",
     ["遠距醫療", "智慧醫療"]),

    ("rehacare", "德國復健照護展",
     "德國", "https://www.rehacare.com/",
     ["輔具", "長照"]),

    ("medica", "德國國際醫療展",
     "德國", "https://www.medica-tradefair.com/",
     ["智慧醫療", "輔具"]),

    ("himss", "HIMSS 全球醫療資訊展",
     "美國", "https://www.himssconference.com/",
     ["智慧醫療", "遠距醫療"]),

    ("whx-dubai", "杜拜世界醫療展",
     "阿拉伯聯合大公國",
     "https://www.worldhealthexpo.com/",
     ["智慧醫療"]),

    ("care-show", "英國照護展",
     "英國", "https://www.careshow.co.uk/",
     ["長照", "輔具"]),

    ("health-plus-care", "英國健康照護展",
     "英國", "https://www.healthpluscare.co.uk/",
     ["長照", "智慧醫療"]),

    ("abilities-expo", "美國輔具展",
     "美國", "https://www.abilities.com/",
     ["輔具"]),

    ("reha-homecare", "韓國復健居家照護展",
     "韓國", "https://www.rehahomecare.com/",
     ["輔具", "長照"]),

    ("kimes", "韓國國際醫療器材展",
     "韓國", "https://www.kimes.kr/",
     ["輔具", "智慧醫療"]),

    ("medical-fair-asia", "亞洲國際醫療展",
     "新加坡", "https://www.medicalfair-asia.com/",
     ["輔具", "智慧醫療"]),

    ("medical-fair-thailand", "泰國國際醫療展",
     "泰國", "https://www.medicalfair-thailand.com/",
     ["輔具", "智慧醫療"]),

    ("medical-fair-india", "印度國際醫療展",
     "印度", "https://www.medicalfair-india.com/",
     ["智慧醫療", "輔具"]),

    ("expomed", "土耳其國際醫療展",
     "土耳其", "https://expomedistanbul.com/en/Home/about-the-fair",
     ["輔具", "智慧醫療"]),

    ("santexpo", "法國健康醫療展",
     "法國", "https://www.santexpo.com/en/content/informations-pratiques",
     ["智慧醫療", "長照"]),

    ("healthcare-week", "澳洲醫療照護展",
     "澳洲", "https://www.australianhealthcareweek.com/events-austhealthweek",
     ["智慧醫療", "長照"]),

    ("eldercare", "日本高齡照護展",
     "日本", "https://www.caretex.jp/",
     ["長照", "輔具"]),

    ("healthcare-expo-taiwan", "台灣醫療科技展",
     "台灣", "https://expo.taiwan-healthcare.org/",
     ["智慧醫療", "遠距醫療"])
]

KEYWORDS = {
    "輔具": [
        "輔具", "復健", "福祉機器",
        "assistive", "rehabilitation",
        "wheelchair", "mobility aid"
    ],
    "長照": [
        "長照", "高齡", "介護", "老人照護",
        "eldercare", "elderly care",
        "long-term care", "senior care"
    ],
    "遠距醫療": [
        "遠距醫療", "遠隔医療",
        "telemedicine", "telehealth",
        "remote patient monitoring"
    ],
    "智慧醫療": [
        "智慧醫療", "數位醫療", "医療dx",
        "digital health", "smart healthcare",
        "health informatics", "healthtech"
    ]
}

ROBOTS = {}
MAX_PAGES = 3


# ==========================
# 網頁解析
# ==========================

class PageParser(HTMLParser):

    def __init__(self):
        super().__init__()
        self.parts = []
        self.links = []
        self.structured = []
        self.skip = False
        self.in_json = False
        self.buffer = ""
        self.link = None
        self.link_text = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if tag == "script":
            self.skip = True

            if attrs.get("type") == "application/ld+json":
                self.in_json = True
                self.buffer = ""

        elif tag == "style":
            self.skip = True

        elif tag == "a":
            self.link = attrs.get("href")
            self.link_text = []

    def handle_endtag(self, tag):

        if tag == "script":

            if self.in_json:
                try:
                    self.structured.append(
                        json.loads(self.buffer)
                    )
                except (ValueError, TypeError):
                    pass

            self.in_json = False
            self.skip = False

        elif tag == "style":
            self.skip = False

        elif tag == "a":

            if self.link:
                self.links.append((
                    self.link,
                    " ".join(self.link_text)
                ))

            self.link = None
            self.link_text = []

    def handle_data(self, data):

        if self.in_json:
            self.buffer += data

        elif not self.skip:
            self.parts.append(data.strip())

            if self.link:
                self.link_text.append(data.strip())

    @property
    def text(self):
        return normalize(" ".join(self.parts))


def normalize(text):
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"\s+", " ", text).strip()


# ==========================
# 安全讀取官方網站
# ==========================

def robots_for(url):

    parsed = urlsplit(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"

    if origin in ROBOTS:
        return ROBOTS[origin]

    parser = RobotFileParser()
    robots_url = origin + "/robots.txt"

    try:
        request = Request(
            robots_url,
            headers={"User-Agent": AGENT}
        )

        with urlopen(request, timeout=10) as response:
            content = response.read(500000)

            parser.parse(
                content.decode(
                    "utf-8", errors="replace"
                ).splitlines()
            )

    except HTTPError as error:

        if error.code == 404:
            parser.parse(["User-agent: *", "Disallow:"])
        else:
            raise RuntimeError("無法確認擷取權限")

    ROBOTS[origin] = parser

    return parser


def fetch_page(url):

    if urlsplit(url).scheme not in ("http", "https"):
        raise RuntimeError("不支援的網址")

    robots = robots_for(url)

    if not robots.can_fetch(AGENT, url):
        raise RuntimeError("官網不允許自動擷取")

    delay = robots.crawl_delay(AGENT) or 2

    if delay > 30:
        raise RuntimeError("網站要求較長擷取間隔")

    time.sleep(max(2, delay))

    request = Request(
        url,
        headers={
            "User-Agent": AGENT,
            "Accept-Language": "zh-TW,en,ja"
        }
    )

    with urlopen(request, timeout=15) as response:

        final_url = response.geturl()

        if not robots_for(final_url).can_fetch(
            AGENT, final_url
        ):
            raise RuntimeError("轉址頁面不允許擷取")

        charset = (
            response.headers.get_content_charset()
            or "utf-8"
        )

        html = response.read(3000000).decode(
            charset, errors="replace"
        )

    parser = PageParser()
    parser.feed(html)

    return parser, final_url


# ==========================
# 日期辨識
# ==========================

MONTHS = {
    "january": 1, "february": 2,
    "march": 3, "april": 4,
    "may": 5, "june": 6,
    "july": 7, "august": 8,
    "september": 9, "october": 10,
    "november": 11, "december": 12
}

MONTHS.update({
    key[:3]: value
    for key, value in list(MONTHS.items())
})

MONTHS.update({
    "januar": 1, "februar": 2,
    "märz": 3, "mai": 5,
    "juni": 6, "juli": 7,
    "oktober": 10, "dezember": 12
})


def make_date(y, m, d):

    try:
        return date(
            int(y), int(m), int(d)
        ).isoformat()

    except (ValueError, TypeError):
        return ""


def valid_range(start, end):

    try:
        a = date.fromisoformat(start)
        b = date.fromisoformat(end)

        return (
            NOW.year <= a.year <= NOW.year + 3
            and 0 <= (b - a).days <= 14
        )

    except (ValueError, TypeError):
        return False


def extract_dates(text):

    text = normalize(text)

    text = re.sub(
        r"\((?:Mon|Tue|Wed|Thu|Fri|Sat|Sun|[月火水木金土日一二三四五六])[^)]*\)",
        "", text, flags=re.I
    )

    text = re.sub(
        r"\b(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b,?\s*",
        "",
        text,
        flags=re.I
    )

    text = normalize(text)

    results = set()
    sep = r"(?:-|–|—|~|至|到|to|bis)"

    def add(y, m1, d1, m2, d2):

        start = make_date(y, m1, d1)
        end = make_date(y, m2, d2)

        if valid_range(start, end):
            results.add((start, end))

    # 中文、日文及數字日期

    pattern = (
        r"(20\d{2})\s*[年./-]\s*"
        r"(\d{1,2})\s*[月./-]\s*"
        r"(\d{1,2})\s*日?\s*"
        + sep +
        r"\s*(?:(20\d{2})\s*[年./-]\s*)?"
        r"(?:(\d{1,2})\s*[月./-]\s*)?"
        r"(\d{1,2})\s*日?"
        r"(?![\d./])"
    )

    for match in re.finditer(pattern, text):

        y, m1, d1, y2, m2, d2 = match.groups()

        if not y2 or y == y2:
            add(y, m1, d1, m2 or m1, d2)

    # 英文及德文月份

    mp = "|".join(
        sorted(MONTHS, key=len, reverse=True)
    )

    pattern = (
        rf"\b({mp})\.?\s+"
        r"(\d{1,2})\s*" + sep +
        rf"\s*(?:({mp})\.?\s+)?"
        r"(\d{1,2}),?\s+(20\d{2})"
    )

    for match in re.finditer(pattern, text, re.I):

        m1, d1, m2, d2, y = match.groups()

        add(
            y, MONTHS[m1.lower()], d1,
            MONTHS[(m2 or m1).lower()], d2
        )

    pattern = (
        r"(\d{1,2})\.?\s*" + sep +
        rf"\s*(\d{{1,2}})\.?\s+"
        rf"({mp})\.?\s+(20\d{{2}})"
    )

    for match in re.finditer(pattern, text, re.I):

        d1, d2, m, y = match.groups()

        add(
            y, MONTHS[m.lower()], d1,
            MONTHS[m.lower()], d2
        )

    return sorted(results)


# ==========================
# 自動辨識展覽分類
# ==========================

def classify(text):

    text = text.lower()

    return [
        category
        for category, words in KEYWORDS.items()
        if any(word.lower() in text for word in words)
    ]


# ==========================
# JSON-LD 結構化資料
# ==========================

def walk_json(value):

    if isinstance(value, dict):

        yield value

        for child in value.values():
            yield from walk_json(child)

    elif isinstance(value, list):

        for child in value:
            yield from walk_json(child)


def structured_events(page, source, page_url):

    key, title, country, url, defaults = source

    for document in page.structured:

        for obj in walk_json(document):

            types = obj.get("@type", [])

            if isinstance(types, str):
                types = [types]

            if not any(
                str(t).split("/")[-1].endswith("Event")
                for t in types
            ):
                continue

            name = obj.get("name", "")
            description = obj.get("description", "")

            if not isinstance(name, str) or not name:
                continue

            if not isinstance(description, str):
                description = ""

            context = (name + " " + description).lower()

            exhibition_words = [
                "expo", "exhibition", "trade fair",
                "trade show", "exhibitor",
                "展覽", "展示会", "博覧会",
                "messe", "salon"
            ]

            if not any(
                word in context
                for word in exhibition_words
            ):
                continue

            categories = classify(context)

            if not categories:
                continue

            if "EventCancelled" in str(
                obj.get("eventStatus", "")
            ):
                continue

            start = str(obj.get("startDate", ""))[:10]
            end = str(obj.get("endDate", ""))[:10]

            if not valid_range(start, end):
                continue

            if end < TODAY:
                continue

            city = ""
            venue = ""

            location = obj.get("location", {})

            if isinstance(location, dict):

                venue = location.get("name", "")
                address = location.get("address", {})

                if isinstance(address, dict):
                    city = address.get(
                        "addressLocality", ""
                    )

            official = obj.get("url", page_url)

            if not isinstance(official, str):
                official = page_url

            official = urljoin(page_url, official)

            if urlsplit(official).scheme != "https":
                official = page_url

            registration = ""
            offers = obj.get("offers", {})

            if isinstance(offers, list):
                offers = offers[0] if offers else {}

            if isinstance(offers, dict):
                candidate = offers.get("url", "")

                if isinstance(candidate, str) and candidate:

                    candidate = urljoin(page_url, candidate)

                    if urlsplit(candidate).scheme == "https":
                        registration = candidate

            identity = normalize(name).lower()
            identity = re.sub(r"20\d{2}", "", identity)

            digest = hashlib.sha256(
                identity.encode("utf-8")
            ).hexdigest()[:12]

            yield {
                "id": f"{key}-{digest}-{start[:4]}",
                "titleZh": name,
                "titleEn": "",
                "country": country,
                "city": str(city or ""),
                "venue": str(venue or ""),
                "categories": categories,
                "startDate": start,
                "endDate": end,
                "url": official,
                "registrationUrl": registration,
                "description": "",
                "sourceUrl": page_url,
                "lastChecked": TODAY
            }


# ==========================
# 尋找官網相關頁面
# ==========================

def discover_links(page, page_url):

    host = urlsplit(page_url).netloc
    found = []

    words = [
        "opening hours", "show dates",
        "event calendar", "exhibition",
        "event schedule", "開催概要",
        "開催日程", "展覽日期", "展覽資訊"
    ]

    for href, label in page.links:

        target = urljoin(page_url, href)
        parsed = urlsplit(target)

        if parsed.scheme != "https":
            continue

        if parsed.netloc != host:
            continue

        if parsed.fragment or parsed.query:
            continue

        if target == page_url:
            continue

        if re.search(
            r"\.(pdf|jpg|png|zip|docx)$",
            parsed.path, re.I
        ):
            continue

        if any(
            word in label.lower()
            for word in words
        ):
            if target not in found:
                found.append(target)

    return found[:MAX_PAGES - 1]


# ==========================
# 避免重複資料
# ==========================

def name_key(item):

    name = item.get("titleEn") or item.get("titleZh", "")
    name = normalize(name).lower()
    name = re.sub(r"20\d{2}", "", name)

    name = re.sub(
        r"\b(?:mai|may)\b",
        "", name
    )

    return re.sub(r"[\W_]+", "", name)


def deduplicate_events(items):

    result = []

    for event in items:

        duplicate = next(
            (
                old for old in result
                if name_key(old) == name_key(event)
                and old.get("country") == event.get("country")
                and old.get("startDate") == event.get("startDate")
                and old.get("endDate") == event.get("endDate")
                and old.get("city", "") == event.get("city", "")
            ),
            None
        )

        if duplicate is None:
            result.append(event)
            continue

        if event.get("titleEn") and not duplicate.get("titleEn"):
            keep, extra = event, duplicate
            result[result.index(duplicate)] = keep
        else:
            keep, extra = duplicate, event

        keep["categories"] = list(dict.fromkeys(
            keep.get("categories", []) +
            extra.get("categories", [])
        ))

        for field in (
            "city", "venue", "registrationUrl",
            "description", "titleEn"
        ):
            if not keep.get(field) and extra.get(field):
                keep[field] = extra[field]

        print(f"合併重複展覽：{keep.get('titleZh')}")

    return result


def merge_event(items, event):

    for old in items:

        same_id = old["id"] == event["id"]

        same_event = (
            name_key(old) == name_key(event)
            and old.get("country") == event.get("country")
            and old.get("startDate") == event.get("startDate")
            and old.get("endDate") == event.get("endDate")
            and (
                not old.get("city")
                or not event.get("city")
                or old.get("city") == event.get("city")
            )
        )

        if same_id or same_event:

            if (
                old.get("startDate") != event["startDate"]
                or old.get("endDate") != event["endDate"]
            ):
                print("日期有衝突，保留原始資料")
                return 0

            for field in (
                "city", "venue", "registrationUrl",
                "description", "titleEn"
            ):
                if not old.get(field) and event.get(field):
                    old[field] = event[field]

            old["lastChecked"] = TODAY

            return 0

    items.append(event)

    return 1


# ==========================
# 多城市展覽追蹤
# ==========================

def track_multi_city(items, source, page, page_url):

    key, title, country, url, categories = source

    if page_url.rstrip("/") != url.rstrip("/"):
        return 0, 0

    configs = {
        "abilities-expo": [
            ("los-angeles", "洛杉磯", "Los Angeles"),
            ("new-york", "紐約都會區", "New York Metro"),
            ("chicago", "芝加哥", "Chicago"),
            ("houston", "休士頓", "Houston"),
            ("phoenix", "鳳凰城", "Phoenix"),
            ("orlando", "奧蘭多", "Orlando")
        ],
        "medical-fair-india": [
            ("new-delhi", "新德里", "New Delhi"),
            ("mumbai", "孟買", "Mumbai")
        ]
    }

    text = page.text
    added = 0
    confirmed = 0

    for slug, city, city_en in configs.get(key, []):

        candidates = set()

        if key == "abilities-expo":

            pattern = (
                re.escape(city_en)
                + r"\s*[,:\-]?\s*"
                + r"([A-Za-z]{3,9}\.?\s+\d{1,2}"
                + r"\s*[-–—]\s*"
                + r"(?:[A-Za-z]{3,9}\.?\s+)?"
                + r"\d{1,2},?\s+20\d{2})"
            )

        else:

            pattern = (
                r"(\d{1,2}\s*[-–—]\s*\d{1,2}"
                + r"\s+[A-Za-z]{3,9}\.?\s+20\d{2})"
                + r"(?:(?!20\d{2}).){0,100}?"
                + re.escape(city_en)
            )

        for match in re.finditer(pattern, text, re.I):

            for start, end in extract_dates(match.group(1)):

                if end >= TODAY:
                    candidates.add((start, end))

        groups = {}

        for start, end in candidates:

            groups.setdefault(start[:4], set()).add(
                (start, end)
            )

        for year, dates in groups.items():

            if len(dates) != 1:
                print(f"{city} {year} 展期衝突，暫不新增")
                continue

            start, end = next(iter(dates))

            english_title = (
                "Abilities Expo"
                if key == "abilities-expo"
                else "Medical Fair India"
            )

            venue = ""

            venues = {
                "los-angeles": "Long Beach Convention Center",
                "new-york": "New Jersey Convention Center",
                "chicago": "Renaissance Schaumburg Convention Center",
                "houston": "NRG Center",
                "phoenix": "WestWorld of Scottsdale",
                "orlando": "OHP Events Center",
                "new-delhi": "Bharat Mandapam",
                "mumbai": "Bombay Exhibition Center"
            }

            candidate = venues.get(slug, "")

            if candidate:

                for match in re.finditer(pattern, text, re.I):

                    if (start, end) not in extract_dates(match.group(1)):
                        continue

                    context = text[
                        match.start():match.end() + 100
                    ]

                    if candidate.lower() in context.lower():
                        venue = candidate
                        break

            event = {
                "id": f"{key}-{slug}-{year}",
                "titleZh": f"{year} {title}－{city}站",
                "titleEn": f"{english_title} {city_en} {year}",
                "country": country,
                "city": city,
                "venue": venue,
                "categories": categories,
                "startDate": start,
                "endDate": end,
                "url": url,
                "registrationUrl": "",
                "description": "",
                "sourceUrl": page_url,
                "lastChecked": TODAY
            }

            old = next(
                (
                    item for item in items
                    if item["id"] == event["id"]
                ),
                None
            )

            if old and (
                old.get("startDate") != start
                or old.get("endDate") != end
            ):
                print(f"{city} 日期不同，保留舊資料")
                continue

            added += merge_event(items, event)
            confirmed += 1

            print(f"多城市展覽：{city} {start} ~ {end}")

    return added, confirmed


# ==========================
# 報名網址辨識及診斷
# ==========================

def find_registration(page, page_url, start, end):

    candidates = set()
    year = start[:4]

    print(f"報名診斷：{page_url}")
    print(f"目標年度：{year}")
    print(f"頁面連結總數：{len(page.links)}")

    matched_labels = 0

    for href, label in page.links:

        target = urljoin(page_url, href)
        parsed = urlsplit(target)
        text = normalize(label).lower()

        if not re.search(
            r"visitor registration|register now|"
            r"register to visit|參觀報名|參觀登記|"
            r"来場登録",
            text
        ):
            continue

        matched_labels += 1

        print(f"報名候選文字：{label}")
        print(f"報名候選網域：{parsed.netloc}")

        if parsed.scheme != "https":
            print("報名排除原因：非 HTTPS")
            continue

        if parsed.netloc != urlsplit(page_url).netloc:
            print("報名排除原因：不同網域")
            continue

        if re.search(
            r"exhibitor|sponsor|closed|coming soon|"
            r"參展|尚未開放",
            text
        ):
            print("報名排除原因：不適用的報名類型")
            continue

        years = set(re.findall(
            r"20\d{2}", target + " " + text
        ))

        if years != {year}:

            if not years:
                print("報名排除原因：連結未標示年度")
            else:
                print(f"報名排除原因：年度不符 {years}")

            continue

        candidates.add(target)

    print(f"符合報名文字的連結數量：{matched_labels}")
    print(f"報名候選數量：{len(candidates)}")

    if not candidates:
        print("報名診斷結果：沒有符合條件的候選連結")
        return ""

    if len(candidates) > 1:
        print("報名診斷結果：存在多個候選連結")
        return ""

    target = next(iter(candidates))

    try:

        reg_page, final_url = fetch_page(target)

        if urlsplit(final_url).netloc != urlsplit(page_url).netloc:
            print("報名排除原因：轉址網域不符")
            return ""

        content = reg_page.text.casefold()

        if re.search(
            r"registration closed|registration opens soon|"
            r"registration not yet open|coming soon|"
            r"報名截止|尚未開放|受付終了",
            content
        ):
            print("報名排除原因：尚未開放或已截止")
            return ""

        if start[:4] not in content:
            print("報名排除原因：頁面年度不符")
            return ""

        print(f"確認報名候選網址：{final_url}")

        return final_url

    except Exception as error:

        print(f"報名頁面無法確認：{error}")

    return ""


# ==========================
# 單一展覽追蹤
# ==========================

def track_dates(items, source, page, page_url):

    key, title, country, url, categories = source

    if key in ("abilities-expo", "medical-fair-india"):

        print("報名診斷略過：多城市展覽尚未啟用報名辨識")

        return track_multi_city(
            items, source, page, page_url
        )

    locations = {
        "atlife": ("台北", "Taipei Nangang Exhibition Center"),
        "dmea": ("柏林", "Messe Berlin"),
        "rehacare": ("杜塞道夫", "Messe Düsseldorf"),
        "medica": ("杜塞道夫", "Messe Düsseldorf"),
        "care-show": ("伯明罕", "NEC Birmingham"),
        "medical-fair-asia": ("新加坡", "Marina Bay Sands"),
        "medical-fair-thailand": ("曼谷", "BITEC"),
        "expomed": ("伊斯坦堡", "Tüyap"),
        "santexpo": ("巴黎", "Paris Expo Porte de Versailles"),
        "healthcare-week": ("雪梨", "ICC Sydney")
    }

    trusted_pages = {
        "https://dmea.de/en/trade-fair/plan-your-visit/opening-hours": "DMEA",
        "https://www.rehacare.com": "REHACARE",
        "https://www.medica-tradefair.com": "MEDICA",
        "https://www.himssconference.com": "HIMSS Global Health Conference & Exhibition",
        "https://www.careshow.co.uk": "Care Show",
        "https://www.medicalfair-asia.com": "MEDICAL FAIR ASIA",
        "https://www.medicalfair-thailand.com": "MEDICAL FAIR THAILAND",
        "https://www.australianhealthcareweek.com/events-austhealthweek": "Australian Healthcare Week",
        "https://hcr.or.jp/en/exhibitors": "H.C.R.",
        "https://expomedistanbul.com/en/Home/about-the-fair": "Expomed Eurasia",
        "https://www.santexpo.com/en/content/informations-pratiques": "SantExpo"
    }

    current_page = page_url.rstrip("/")

    dates = extract_dates(page.text)

    print(f"診斷頁面：{page_url}")
    print(f"網頁文字長度：{len(page.text)}")
    print(f"辨識到的候選展期：{dates}")

    groups = {}

    for start, end in dates:

        if end >= TODAY:

            groups.setdefault(
                start[:4], set()
            ).add((start, end))

    added = 0
    confirmed = 0

    if not groups:
        print("報名診斷略過：未取得有效展期")

    for year, candidates in groups.items():

        if len(candidates) != 1:

            print(f"{year} 有多組展期，暫不新增")
            print("報名診斷略過：展期不唯一")

            continue

        start, end = next(iter(candidates))

        event_id = f"{key}-{year}"

        registration = ""

        if (
            len(groups) == 1
            and current_page == url.rstrip("/")
        ):

            registration = find_registration(
                page, page_url, start, end
            )

        elif len(groups) != 1:

            print("報名診斷略過：同時存在多年度展期")

        else:

            print("報名診斷略過：非指定主要來源頁面")

        city = ""
        venue = ""

        candidate_city, candidate_venue = locations.get(
            key, ("", "")
        )

        if (
            candidate_venue
            and len(groups) == 1
            and current_page == url.rstrip("/")
            and candidate_venue.casefold() in page.text.casefold()
        ):

            city = candidate_city
            venue = candidate_venue

        old = next(
            (
                item for item in items
                if item["id"] == event_id
            ),
            None
        )

        if old:

            if (
                old.get("startDate") == start
                and old.get("endDate") == end
            ):

                if not old.get("city") and city:
                    old["city"] = city

                if not old.get("venue") and venue:
                    old["venue"] = venue

                if registration:

                    old["registrationUrl"] = registration

                    print(
                        f"更新報名候選網址：{event_id}"
                    )

                old["lastChecked"] = TODAY

                confirmed += 1

            else:

                print(
                    f"{event_id} 日期不同，"
                    "暫不覆蓋既有資料"
                )

            continue

        if current_page not in trusted_pages:

            print("此頁面尚未開放自動新增")

            continue

        if len(groups) != 1 and key != "dmea":

            print("存在多年度候選展期，暫不新增")

            continue

        english_title = trusted_pages[current_page]

        event = {
            "id": event_id,
            "titleZh": f"{year} {title}",
            "titleEn": f"{english_title} {year}",
            "country": country,
            "city": city,
            "venue": venue,
            "categories": categories,
            "startDate": start,
            "endDate": end,
            "url": url,
            "registrationUrl": registration,
            "description": "",
            "sourceUrl": page_url,
            "lastChecked": TODAY
        }

        added += merge_event(items, event)
        confirmed += 1

        print(f"已處理展覽：{title} {start} ~ {end}")

    return added, confirmed


# ==========================
# 每日自動更新
# ==========================

def main():

    print("Silver Expo 2.1 自動更新開始")
    print(f"執行時間：{NOW.isoformat()}")

    data = json.loads(
        DATA_FILE.read_text(encoding="utf-8")
    )

    items = data["exhibitions"]

    original_count = len(items)

    added = 0
    success = 0
    failed = 0
    reports = []

    for source in SOURCES:

        key, title, country, url, categories = source

        print(f"\n正在檢查：{title}")

        source_added = 0
        matched = 0

        try:

            page, final_url = fetch_page(url)

            pages = [(page, final_url)]

            for link in discover_links(page, final_url):

                try:

                    pages.append(fetch_page(link))

                except Exception as error:

                    print(f"子頁面略過：{error}")

            for current, current_url in pages:

                for event in structured_events(
                    current, source, current_url
                ):

                    source_added += merge_event(
                        items, event
                    )

                    matched += 1

            for current, current_url in pages:

                count, confirmed = track_dates(
                    items, source, current, current_url
                )

                source_added += count
                matched += confirmed

            added += source_added

            if matched:

                success += 1
                status = "success"

                message = (
                    f"辨識 {matched} 筆，"
                    f"新增 {source_added} 筆"
                )

            else:

                failed += 1
                status = "unconfirmed"
                message = "未取得可確認的展期資料"

        except Exception as error:

            failed += 1
            status = "failed"
            message = str(error)

        reports.append({
            "source": key,
            "name": title,
            "status": status,
            "message": message
        })

        print(message)

    # 合併重複資料

    before_dedup = len(items)

    items = deduplicate_events(items)

    unique = {
        item["id"]: item
        for item in items
    }

    data["exhibitions"] = sorted(
        unique.values(),
        key=lambda item:
            item.get("startDate") or "9999"
    )

    final_count = len(data["exhibitions"])

    registration_count = sum(
        1 for item in data["exhibitions"]
        if item.get("registrationUrl")
    )

    venue_count = sum(
        1 for item in data["exhibitions"]
        if item.get("venue")
    )

    city_count = sum(
        1 for item in data["exhibitions"]
        if item.get("city")
    )

    data["lastAttempted"] = NOW.isoformat()

    if success:
        data["lastUpdated"] = NOW.isoformat()

    data["sourceReports"] = reports

    data["updateStatus"] = (
        f"共檢查 {len(SOURCES)} 個來源，"
        f"成功 {success} 個，"
        f"未確認或失敗 {failed} 個，"
        f"新增 {added} 筆展覽。"
    )

    # 安全儲存資料

    temp = DATA_FILE.with_suffix(".tmp")

    temp.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2
        ) + "\n",
        encoding="utf-8"
    )

    temp.replace(DATA_FILE)

    # 執行結果摘要

    print("\n==========================")
    print("Silver Expo 2.1 更新摘要")
    print("==========================")

    print(f"原本展覽數量：{original_count}")
    print(f"目前展覽數量：{final_count}")
    print(f"合併重複資料：{before_dedup - final_count}")

    print(f"已有城市資訊：{city_count} 筆")
    print(f"已有場館資訊：{venue_count} 筆")
    print(f"已有報名網址：{registration_count} 筆")

    if SOURCES:

        rate = success / len(SOURCES) * 100

        print(f"蒐集成功率：{rate:.1f}%")

    print(data["updateStatus"])

    print("==========================")
    print("Silver Expo 2.1 更新結束")


# ==========================
# Silver Expo 2.2 第一階段升級
# ==========================

AGENT = "SilverExpoStudentProject/2.2"

SOURCE_UPDATES = {
    "hcr": "https://hcr.or.jp/en/",
    "kimes": "https://www.kimes.kr/en/about/overview",
    "eldercare": "https://caretex.jp/eng/info/showinfo_eng",
    "healthcare-expo-taiwan": "https://expo.taiwan-healthcare.org/zh//"
}

SOURCES = [
    (
        key,
        title,
        country,
        SOURCE_UPDATES.get(key, url),
        categories
    )
    for key, title, country, url, categories in SOURCES
]

# 保留原有日期辨識功能

original_extract_dates = extract_dates


def extract_dates(text):

    results = set(original_extract_dates(text))

    text = normalize(text)

    # 移除日期中間的星期標示

    text = re.sub(
        r"\((?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*\)",
        "",
        text,
        flags=re.I
    )

    text = re.sub(
        r"\([月火水木金土日一二三四五六]\)",
        "",
        text
    )

    text = normalize(text)

    results.update(original_extract_dates(text))

    months = "|".join(
        sorted(MONTHS, key=len, reverse=True)
    )

    separator = r"(?:-|–|—|~|〜|～|至|到|to|bis)"

    def add(year, month1, day1, month2, day2):

        start = make_date(year, month1, day1)
        end = make_date(year, month2, day2)

        if valid_range(start, end):
            results.add((start, end))

    # 月 日－日, 年

    pattern = (
        rf"\b({months})\.?\s+"
        r"(\d{1,2})\s*"
        + separator +
        rf"\s*(?:({months})\.?\s+)?"
        r"(\d{1,2})\s*,?\s*(20\d{2})\b"
    )

    for match in re.finditer(pattern, text, re.I):

        m1, d1, m2, d2, year = match.groups()

        add(
            year,
            MONTHS[m1.lower()],
            d1,
            MONTHS[(m2 or m1).lower()],
            d2
        )

    # 年 月 日－日

    pattern = (
        r"(20\d{2})\s*[年./-]\s*"
        r"(\d{1,2})\s*[月./-]\s*"
        r"(\d{1,2})\s*日?\s*"
        + separator +
        r"\s*(?:(\d{1,2})\s*[月./-]\s*)?"
        r"(\d{1,2})\s*日?(?![\d./])"
    )

    for match in re.finditer(pattern, text):

        year, m1, d1, m2, d2 = match.groups()

        add(year, m1, d1, m2 or m1, d2)

    return sorted(results)


# 加強官方展覽子頁面的尋找

original_discover_links = discover_links


def discover_links(page, page_url):

    found = original_discover_links(page, page_url)

    keywords = [
        "event overview",
        "show info",
        "exhibition overview",
        "dates and venue",
        "facts and figures",
        "save the date",
        "開催概要",
        "開催情報",
        "展會資訊",
        "展覽資訊",
        "展覽概要",
        "展覽時間"
    ]

    host = urlsplit(page_url).hostname

    for href, label in page.links:

        target = urljoin(page_url, href)
        parsed = urlsplit(target)

        if parsed.scheme != "https":
            continue

        if parsed.hostname != host:
            continue

        if parsed.fragment or parsed.query:
            continue

        if target.rstrip("/") == page_url.rstrip("/"):
            continue

        if re.search(
            r"\.(pdf|jpg|png|zip|docx)$",
            parsed.path,
            re.I
        ):
            continue

        if any(
            word in normalize(label).lower()
            for word in keywords
        ):

            if target not in found:
                found.append(target)

    return found[:4]


# 新增網頁擷取診斷

original_fetch_page = fetch_page


def fetch_page(url):

    page, final_url = original_fetch_page(url)

    if url.rstrip("/") != final_url.rstrip("/"):
        print(f"網頁轉址：{url} -> {final_url}")

    if len(page.text) < 100:

        print(
            "來源警告：網頁文字過少，"
            "可能需要官方替代頁面或動態網頁支援"
        )

    return page, final_url


# 升級執行標示

original_main = main


def main():

    print("==========================")
    print("Silver Expo 2.2 第一階段")
    print("官方來源及日期辨識升級")
    print("==========================")

    original_main()

    print("Silver Expo 2.2 第一階段執行完成")

if __name__ == "__main__":
    main()
