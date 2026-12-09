
# Silver Expo 銀髮展覽通
# 官方展覽資訊自動更新

import json
import re
import copy
import time
import unicodedata

from pathlib import Path
from datetime import datetime, date
from zoneinfo import ZoneInfo
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser
from html.parser import HTMLParser

BASE = Path(__file__).resolve().parent
DATA_FILE = BASE / "exhibitions.json"

TZ = ZoneInfo("Asia/Taipei")
NOW = datetime.now(TZ)
TODAY = NOW.date().isoformat()

AGENT = "SilverExpoStudentProject/1.0"

# 官方資料來源

SOURCES = {
    "atlife": "https://www.chanchao.com.tw/ATLife/",
    "medical-taiwan": "https://www.medicaltaiwan.com.tw/zh-tw/index.html",
    "hcr": "https://hcr.or.jp/en/",
    "dmea": "https://dmea.de/en/trade-fair/plan-your-visit/opening-hours/"
}


# HTML 轉換為純文字

class TextParser(HTMLParser):

    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data.strip())

    def get_text(self):
        return " ".join(self.parts)


# 讀取官方網站

def fetch_page(url):

    parsed = urlsplit(url)

    robots_url = (
        f"{parsed.scheme}://"
        f"{parsed.netloc}/robots.txt"
    )

    robots = RobotFileParser()
    robots.set_url(robots_url)
    robots.read()

    if not robots.can_fetch(AGENT, url):
        raise RuntimeError("網站不允許自動擷取")

    delay = robots.crawl_delay(AGENT) or 2
    time.sleep(max(2, delay))

    request = Request(
        url,
        headers={
            "User-Agent": AGENT,
            "Accept-Language": "zh-TW,en;q=0.9"
        }
    )

    with urlopen(request, timeout=30) as response:

        charset = (
            response.headers.get_content_charset()
            or "utf-8"
        )

        html = response.read().decode(
            charset,
            errors="replace"
        )

    parser = TextParser()
    parser.feed(html)

    text = parser.get_text()

    text = unicodedata.normalize("NFKC", text)

    text = re.sub(r"\s+", " ", text)

    return text


# 驗證日期

def make_date(year, month, day):

    try:
        return date(
            int(year),
            int(month),
            int(day)
        ).isoformat()

    except (ValueError, TypeError):
        return None


# 擷取官方日期

def extract_dates(text):

    results = set()

    months = {
        "january": 1,
        "february": 2,
        "march": 3,
        "april": 4,
        "may": 5,
        "june": 6,
        "july": 7,
        "august": 8,
        "september": 9,
        "october": 10,
        "november": 11,
        "december": 12
    }

    sep = r"(?:-|–|—|~|～|至|to)"

    def add(y, m1, d1, m2, d2):

        start = make_date(y, m1, d1)
        end = make_date(y, m2, d2)

        if not start or not end:
            return

        days = (
            date.fromisoformat(end)
            - date.fromisoformat(start)
        ).days

        if 0 <= days <= 14:
            results.add((start, end))

    # 中文及數字日期
    # 2027/5/13-5/16
    # 2027年5月13日至5月16日

    pattern = (
        r"(20\d{2})\s*[年./-]\s*"
        r"(\d{1,2})\s*[月./-]\s*"
        r"(\d{1,2})\s*日?\s*"
        + sep +
        r"\s*(\d{1,2})\s*[月./-]\s*"
        r"(\d{1,2})\s*日?"
    )

    for match in re.finditer(pattern, text):
        add(*match.groups())

    # 同月份中文日期
    # 2027年5月13日至16日

    pattern = (
        r"(20\d{2})\s*年\s*"
        r"(\d{1,2})\s*月\s*"
        r"(\d{1,2})\s*日?\s*"
        + sep +
        r"\s*(\d{1,2})\s*日"
    )

    for match in re.finditer(pattern, text):
        y, m, d1, d2 = match.groups()
        add(y, m, d1, m, d2)

    # 英文日期
    # April 13–15, 2027

    month_pattern = "|".join(months)

    pattern = (
        rf"({month_pattern})\s+"
        r"(\d{1,2})\s*"
        + sep +
        r"\s*(\d{1,2})"
        r",?\s+(20\d{2})"
    )

    for match in re.finditer(
        pattern, text, re.I
    ):
        month, d1, d2, y = match.groups()
        m = months[month.lower()]
        add(y, m, d1, m, d2)

    # 英文日期
    # April 13 to 15, 2027
    # May 9 to 11, 2028
    # 已包含於上述規則

    # 英文日期
    # 13–15 April 2027

    pattern = (
        r"(\d{1,2})\s*"
        + sep +
        rf"\s*(\d{{1,2}})\s+"
        rf"({month_pattern})\s+"
        r"(20\d{2})"
    )

    for match in re.finditer(
        pattern, text, re.I
    ):
        d1, d2, month, y = match.groups()
        m = months[month.lower()]
        add(y, m, d1, m, d2)

    # 英文日期
    # October 13 to October 15, 2027

    pattern = (
        rf"({month_pattern})\s+"
        r"(\d{1,2})\s*"
        + sep +
        rf"\s*({month_pattern})\s+"
        r"(\d{1,2}),?\s+(20\d{2})"
    )

    for match in re.finditer(
        pattern, text, re.I
    ):
        m1, d1, m2, d2, y = match.groups()

        add(
            y,
            months[m1.lower()],
            d1,
            months[m2.lower()],
            d2
        )

    # ===== 2.0 多語言日期辨識 =====

    # 中文、日文完整日期
    # 2027年10月13日～2027年10月15日

    pattern = (
        r"(20\d{2})\s*年\s*"
        r"(\d{1,2})\s*月\s*"
        r"(\d{1,2})\s*日"
        r"\s*(?:\([^)]*\))?\s*"
        + sep +
        r"\s*(20\d{2})\s*年\s*"
        r"(\d{1,2})\s*月\s*"
        r"(\d{1,2})\s*日"
    )

    for match in re.finditer(pattern, text):
        y1, m1, d1, y2, m2, d2 = match.groups()

        if y1 == y2:
            add(y1, m1, d1, m2, d2)

    # 數字日期含完整年份
    # 2027/05/13 - 2027/05/16

    pattern = (
        r"(20\d{2})[./-]"
        r"(\d{1,2})[./-]"
        r"(\d{1,2})\s*"
        + sep +
        r"\s*(20\d{2})[./-]"
        r"(\d{1,2})[./-]"
        r"(\d{1,2})"
    )

    for match in re.finditer(pattern, text):
        y1, m1, d1, y2, m2, d2 = match.groups()

        if y1 == y2:
            add(y1, m1, d1, m2, d2)

    # 日文日期含星期
    # 2027年10月13日(水)～15日(金)

    pattern = (
        r"(20\d{2})\s*年\s*"
        r"(\d{1,2})\s*月\s*"
        r"(\d{1,2})\s*日?"
        r"\s*(?:\([^)]*\))?\s*"
        + sep +
        r"\s*(?:(\d{1,2})\s*月\s*)?"
        r"(\d{1,2})\s*日"
    )

    for match in re.finditer(pattern, text):
        y, m1, d1, m2, d2 = match.groups()
        add(y, m1, d1, m2 or m1, d2)

    # 英文月份縮寫

    short_months = {
        name[:3]: number
        for name, number in months.items()
    }

    short_pattern = "|".join(short_months)

    pattern = (
        rf"({short_pattern})\.?\s+"
        r"(\d{1,2})\s*"
        + sep +
        r"\s*(\d{1,2}),?\s+"
        r"(20\d{2})"
    )

    for match in re.finditer(pattern, text, re.I):
        month, d1, d2, y = match.groups()
        m = short_months[month.lower()]
        add(y, m, d1, m, d2)

    # 德文日期格式

    german_months = {
        "Januar": 1,
        "Februar": 2,
        "März": 3,
        "April": 4,
        "Mai": 5,
        "Juni": 6,
        "Juli": 7,
        "August": 8,
        "September": 9,
        "Oktober": 10,
        "November": 11,
        "Dezember": 12
    }

    german_pattern = "|".join(german_months)

    pattern = (
        r"(\d{1,2})\.?\s*"
        r"(?:-|–|—|bis)\s*"
        r"(\d{1,2})\.?\s+"
        rf"({german_pattern})\s+"
        r"(20\d{2})"
    )

    for match in re.finditer(pattern, text):
        d1, d2, month, y = match.groups()
        m = german_months[month]
        add(y, m, d1, m, d2)


    return sorted(results)


# 更新展覽資料

def main():

    with DATA_FILE.open(
        "r", encoding="utf-8"
    ) as file:
        data = json.load(file)

    exhibitions = data["exhibitions"]

    success = 0
    failed = 0
    added = 0
    changed = 0

    for key, url in SOURCES.items():

        print(f"正在檢查：{key}")

        try:

            text = fetch_page(url)
            dates = extract_dates(text)

            # 只處理合理的近期展覽年份

            dates = [
                (start, end)
                for start, end in dates
                if NOW.year <= int(start[:4])
                <= NOW.year + 2
            ]

            if not dates:
                raise RuntimeError(
                    "未辨識到完整展期"
                )

            # 同一年出現不同日期時，
            # 避免將報名日期誤當成展期

            by_year = {}

            for start, end in dates:

                year = start[:4]

                by_year.setdefault(
                    year, set()
                ).add((start, end))

            templates = [
                item for item in exhibitions
                if item["id"].startswith(key + "-")
            ]

            if not templates:
                raise RuntimeError("找不到基礎資料")

            template = max(
                templates,
                key=lambda item: item["id"]
            )

            processed = 0

            for year, candidates in by_year.items():

                if len(candidates) != 1:
                    print(
                        f"{key} {year} 日期有歧義，"
                        "保留原始資料"
                    )
                    continue

                start, end = next(iter(candidates))

                event_id = f"{key}-{year}"

                existing = next(
                    (
                        item for item in exhibitions
                        if item["id"] == event_id
                    ),
                    None
                )

                if existing:

                    if (
                        existing.get("startDate") != start
                        or existing.get("endDate") != end
                    ):

                        existing["startDate"] = start
                        existing["endDate"] = end

                        changed += 1

                    existing["lastChecked"] = TODAY
                    existing["sourceUrl"] = url

                else:

                    if end < TODAY:
                        continue

                    item = copy.deepcopy(template)

                    item["id"] = event_id

                    for field in ("titleZh", "titleEn"):
                        item[field] = re.sub(
                            r"20\d{2}",
                            year,
                            item.get(field, "")
                        )

                    item["startDate"] = start
                    item["endDate"] = end
                    item["lastChecked"] = TODAY
                    item["sourceUrl"] = url

                    # 新年度報名與場地不沿用舊資料

                    item["registrationUrl"] = ""
                    item["venue"] = ""
                    item["city"] = ""

                    exhibitions.append(item)

                    added += 1

                processed += 1

            if processed == 0:
                raise RuntimeError(
                    "沒有可安全更新的展期"
                )

            success += 1

        except Exception as error:

            failed += 1

            print(
                f"檢查失敗：{key}：{error}"
            )

    # 避免重複展覽

    unique = {
        item["id"]: item
        for item in exhibitions
    }

    data["exhibitions"] = sorted(
        unique.values(),
        key=lambda item:
            item.get("startDate") or "9999"
    )

    data["lastAttempted"] = NOW.isoformat()

    if success > 0:
        data["lastUpdated"] = NOW.isoformat()

    data["updateStatus"] = (
        f"本次成功檢查 {success} 個來源，"
        f"未能更新 {failed} 個來源，"
        f"新增 {added} 筆，"
        f"修改 {changed} 筆展期。"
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

    print(data["updateStatus"])

    if success == 0:
        print("所有來源均未成功，請檢查執行紀錄")


if __name__ == "__main__":
    main()
