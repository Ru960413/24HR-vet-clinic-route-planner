import json
import os
import re
from datetime import datetime, timedelta, timezone

from flask import Flask, abort, jsonify, redirect, render_template, request, url_for
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

CLINICS_PATH = os.path.join(os.path.dirname(__file__), "JSON", "clinics.json")
# browser key: public by design (ships in the page source) and referrer-locked
# to the production domain + localhost, so the fallback here is safe.
# NOTE: deliberately NOT "MAPS_KEY" — that env var holds the server key for
# scripts/, and Flask auto-loads .env, which would feed the wrong key to the map
MAPS_KEY = os.environ.get("MAPS_BROWSER_KEY", "AIzaSyDGIhVa1IgIS69H7oOjC5l4nog_ZY5L1_c")

# clinics.json is tiny and changes rarely — cache it, reload when the file does
_cache = {"mtime": None, "data": None}

UI_TEXT = {
    "zh": {
        "route_title": "夜星｜急診獸醫地圖",
        "seo_route_title": "夜星｜24小時急診獸醫地圖・全台深夜動物醫院即時查詢",
        "companion_btn": "🫂 陪伴",
        "companion_title": "陪伴",
        "companion_sub": "看完醫生之後的事",
        "companion_disclaimer": "靈氣不是醫療的替代。毛孩不舒服，請永遠先找獸醫——這一頁說的，是看完醫生之後的事。",
        "companion_cta": "了解與預約（soulbrush.art）",
        "companion_story_pending": "這裡會放一個真實的故事——做這張地圖的人，和她十七歲的狗。",
        "snakebite_title": "蛇咬急救",
        "snakebite_btn": "🐍 蛇咬急救",
        "snakebite_sub": "毛孩被蛇咬了怎麼辦",
        "seo_snakebite_desc": "毛孩被毒蛇咬傷怎麼辦：急救三步驟、台灣毒蛇與血清分型、全台深夜有抗蛇毒血清的獸醫院名單、費用預告。每一筆人工查證。",
        "season_banner": "🐍 蛇季出沒中——毛孩被蛇咬了怎麼辦？看這頁",
        "seo_route_desc": "全台 24 小時與深夜急診獸醫院地圖：一鍵導航與撥號、「此刻開著」即時篩選、特寵（鳥龜鼠兔）收治標示。免費、免登入，每間人工查證。",
        "seo_details_title": "全台24小時急診獸醫院名單（依縣市）｜夜間動物醫院電話與急診時段",
        "seo_details_desc": "各縣市 24 小時／深夜急診獸醫院完整名單：地址、電話、急診時段與特寵收治註記，並誠實標示目前沒有夜間急診資源的地區。每間人工查證、持續更新。",
        "seo_about_desc": "為什麼有這張免費的急診獸醫地圖、資料怎麼人工查證、以及如何支持它繼續亮著。",
        "more_info": "更多獸醫院的詳細資訊",
        "details_title": "獸醫院詳細資訊",
        "details_heading": "全台提供24小時急診服務的獸醫院",
        "toc_title": "內容摘要",
        "toc_suffix": "獸醫院",
        "th_name": "醫院名稱",
        "th_address": "地址",
        "th_website": "網站",
        "th_note": "備註",
        "th_phone": "電話",
        "link": "連結",
        "no_coverage_title": "目前無夜間急診資源的地區",
        "no_coverage_hint": "以下地區經查目前沒有 24 小時或夜間急診獸醫院。緊急時請先電話聯絡當地診所，或前往鄰近縣市：",
        "list_title": "全台 24 小時與深夜急診獸醫院清單",
        "list_hint": "地圖上的每一間都在這裡，出發前請先電話確認。完整地址、特寵收治與無急診地區說明，請見",
        "list_hint_link": "診所清單",
        "evening_label": "🌙 晚間門診（非深夜急診，請先電話）：",
        "verified": "資料確認於",
        "verified_hint": "診所名後的 ✓ 標的是最近一次人工查證的月份；急診資訊變動快，前往前建議先電話確認。",
        "report_link": "資訊有誤？回報給我",
        "about_title": "關於這張地圖",
        "nightlight_title": "關於夜燈",
        "kofi": "請這張地圖喝杯抹茶",
        "campaign_title": "讓地圖亮一整年",
        "support_twd": "支持地圖（台灣・Oen）",
        "support_intl": "海外朋友請走 Ko-fi",
        "back_to_map": "回地圖",
        "support": "支持",
        "faq_title": "常見問題",
        "contact_title": "聯絡我",
        "form_name": "姓名",
        "form_subject": "主旨",
        "form_email": "Email",
        "form_message": "訊息",
        "form_send": "送出",
    },
    "en": {
        "route_title": "Emergency Vet Map",
        "seo_route_title": "Night Star | 24-Hour Emergency Vet Map · Night Animal Hospitals in Taiwan",
        "companion_btn": "🫂 Companion",
        "companion_title": "Companionship",
        "companion_sub": "For after the vet visit",
        "companion_disclaimer": "Reiki is not a substitute for veterinary care. If your animal is unwell, always see a vet first — this page is about what comes after.",
        "companion_cta": "Learn more & book (soulbrush.art)",
        "companion_story_pending": "A true story will live here — about the person who made this map, and her seventeen-year-old dog.",
        "snakebite_title": "Snakebite First Aid",
        "snakebite_btn": "🐍 Snakebite",
        "snakebite_sub": "If your pet is bitten by a snake",
        "seo_snakebite_desc": "What to do when your pet is bitten by a venomous snake in Taiwan: first-aid steps, snake and antivenom types, night vet hospitals that stock antivenom, and cost. Hand-verified.",
        "season_banner": "🐍 Snake season — what to do if your pet is bitten? Read this page",
        "seo_route_desc": "Live map of 24-hour and late-night emergency vet clinics across Taiwan: one-tap navigation and calls, open-now filter, exotic-pet flags. Free, no login, human-verified.",
        "seo_details_title": "24-Hour Emergency Vet Clinics in Taiwan — Full List by City",
        "seo_details_desc": "Complete list of 24-hour and late-night emergency veterinary clinics by city: addresses, phones, ER hours and exotic-pet notes, plus an honest list of regions with no night ER. Human-verified.",
        "seo_about_desc": "Why this free emergency vet map exists, how every clinic is human-verified, and how to keep it lit.",
        "more_info": "More info about vet clinics",
        "details_title": "Clinic Details",
        "details_heading": "Emergency Veterinary Services in Taiwan",
        "toc_title": "Contents",
        "toc_suffix": " Emergency Vet Clinics",
        "th_name": "Name",
        "th_address": "Address",
        "th_website": "Website",
        "th_note": "Note",
        "th_phone": "Phone",
        "link": "Link",
        "no_coverage_title": "Areas currently without night emergency care",
        "no_coverage_hint": "These areas currently have no 24-hour or night-emergency vet clinic. In an emergency, call a local clinic first or head to a neighboring county:",
        "list_title": "24-hour and late-night emergency vet clinics in Taiwan — full list",
        "list_hint": "Every clinic on the map, as text. Always call before setting off. For full addresses, exotic-pet notes and no-coverage regions, see the",
        "list_hint_link": "clinic list",
        "evening_label": "🌙 Evening hours (not a late-night ER — call first): ",
        "verified": "Verified",
        "verified_hint": "The date after each ✓ is that clinic's last hand-verification month; emergency info changes fast — please call before going.",
        "report_link": "Spotted an error? Report it",
        "about_title": "About This Map",
        "nightlight_title": "About the Night Light",
        "kofi": "Buy this map a matcha",
        "campaign_title": "Keep the map lit for a year",
        "support_twd": "Support in Taiwan (Oen, TWD)",
        "support_intl": "International? Ko-fi",
        "back_to_map": "Back to map",
        "support": "Support",
        "faq_title": "FAQ",
        "contact_title": "Get In Touch",
        "form_name": "Name",
        "form_subject": "Subject",
        "form_email": "Email",
        "form_message": "Message",
        "form_send": "Send",
    },
}


def load_clinics():
    mtime = os.path.getmtime(CLINICS_PATH)
    if _cache["mtime"] != mtime:
        with open(CLINICS_PATH, encoding="utf-8") as f:
            _cache["data"] = json.load(f)
        _cache["mtime"] = mtime
    return _cache["data"]


LANG_FIELDS = ["name", "address", "city", "district", "note"]


def localize(clinic, lang):
    out = {k: v for k, v in clinic.items()
           if not any(k.startswith(f + "_") for f in LANG_FIELDS)}
    for f in LANG_FIELDS:
        out[f] = clinic.get(f"{f}_{lang}") or clinic.get(f"{f}_zh")
    return out


def split_phones(raw):
    return [{"label": p.strip(), "tel": re.sub(r"[^0-9+]", "", p)}
            for p in raw.split(" or ") if p.strip()]


def require_lang(lang):
    if lang not in ("zh", "en"):
        abort(404)


CANONICAL_HOST = "vetmap.soulbrush.art"


@app.before_request
def redirect_legacy_host():
    # the old railway.app URL lives on in viral posts and QR codes —
    # permanently forward it (and any other alias) to the canonical domain
    if request.host != CANONICAL_HOST and "localhost" not in request.host \
            and "127.0.0.1" not in request.host:
        return redirect(f"https://{CANONICAL_HOST}{request.full_path.rstrip('?')}", 301)


EVENING_PATH = os.path.join(os.path.dirname(__file__), "JSON", "evening.json")
_evening_cache = {"mtime": None, "data": None}


def load_evening():
    # evening-tier clinics (no-coverage regions, open until ~21:00, NOT ERs).
    # NOTE: the prose rows in NO_COVERAGE below describe the same clinics —
    # when one changes, update both.
    mtime = os.path.getmtime(EVENING_PATH)
    if _evening_cache["mtime"] != mtime:
        with open(EVENING_PATH, encoding="utf-8") as f:
            _evening_cache["data"] = json.load(f)
        _evening_cache["mtime"] = mtime
    return _evening_cache["data"]


@app.route("/api/evening")
def api_evening():
    lang = request.args.get("lang")
    data = load_evening()
    if lang:
        if lang not in ("zh", "en"):
            abort(400, "lang must be 'zh' or 'en'")
        data = [localize(c, lang) for c in data]
    return jsonify(data)


@app.route("/api/clinics")
def api_clinics():
    clinics = [c for c in load_clinics() if c["active"]]
    lang = request.args.get("lang")
    if lang:
        if lang not in ("zh", "en"):
            abort(400, "lang must be 'zh' or 'en'")
        clinics = [localize(c, lang) for c in clinics]
    return jsonify(clinics)


@app.route("/")
def index():
    latest = max((c["last_verified"] or "" for c in load_clinics()), default="")
    if not latest:
        latest = "2026-07-25"  # launch date; only reachable if every stamp were ever cleared
    y, m = latest[:4], latest[5:7].lstrip("0")
    months_en = ["", "January", "February", "March", "April", "May", "June", "July",
                 "August", "September", "October", "November", "December"]
    return render_template("index.html", updated_zh=f"{y}年{m}月",
                           updated_en=f"{months_en[int(m)]} {y}",
                           snake_season=snake_season_now())


WEEKDAYS = {"zh": ["週日", "週一", "週二", "週三", "週四", "週五", "週六"],
            "en": ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]}


def text_list_cities(lang):
    """Server-rendered clinic list for the map page: the same data the map
    draws, as plain text search engines can read."""
    cities, city_ix = [], {}
    for c in (localize(x, lang) for x in load_clinics() if x["active"]):
        c["phones"] = split_phones(c["phone"])
        hours = c.get("er_hours") or ""
        if hours == "24":
            c["hours_text"] = "24 小時" if lang == "zh" else "24 hours"
        elif isinstance(hours, list):
            def hhmm(v):
                return f"{int(v) % 24:02d}:{int(round((v % 1) * 60)):02d}"
            windows = hours if hours and isinstance(hours[0], list) else [hours]
            spans = "、".join(f"{hhmm(a)}–{hhmm(b)}" for a, b in windows)
            c["hours_text"] = (f"急診 {spans}" if lang == "zh" else f"ER {spans}")
        else:
            c["hours_text"] = (f"急診 {hours}" if lang == "zh" else f"ER {hours}")
        off = c.get("er_off_days") or []
        names = WEEKDAYS[lang]
        c["off_text"] = ("、".join(names[d] for d in off) + ("休" if lang == "zh" else " closed")) if off else ""
        if c["city"] not in city_ix:
            city_ix[c["city"]] = {"name": c["city"], "clinics": []}
            cities.append(city_ix[c["city"]])
        city_ix[c["city"]]["clinics"].append(c)
    return cities


@app.route("/route/<lang>")
def route_planner(lang):
    require_lang(lang)
    return render_template("route-planner.html", lang=lang, t=UI_TEXT[lang], maps_key=MAPS_KEY,
                           snake_season=snake_season_now(), cities=text_list_cities(lang))


@app.route("/details/<lang>")
def details(lang):
    require_lang(lang)
    # group city -> district in first-seen order; clinics with the same
    # district merge into one table even if they aren't adjacent in the data
    cities, city_ix = [], {}
    for c in (localize(x, lang) for x in load_clinics() if x["active"]):
        c["phones"] = split_phones(c["phone"])
        if c["city"] not in city_ix:
            city_ix[c["city"]] = {"name": c["city"], "anchor": re.sub(r"\W", "", c["city"]),
                                  "districts": [], "_dix": {}}
            cities.append(city_ix[c["city"]])
        city = city_ix[c["city"]]
        if c["district"] not in city["_dix"]:
            city["_dix"][c["district"]] = {"name": c["district"], "clinics": []}
            city["districts"].append(city["_dix"][c["district"]])
        city["_dix"][c["district"]]["clinics"].append(c)
    no_coverage = [dict(zip(("region", "nearest"), r[lang]),
                        evening=r.get("evening", {}).get(lang))
                   for r in NO_COVERAGE]
    # Schema.org structured data: the clinic list as VeterinaryCare entries,
    # so search engines can read the directory that otherwise lives in tables
    items = []
    for i, c in enumerate((x for x in load_clinics() if x["active"]), 1):
        entry = {"@type": "VeterinaryCare",
                 "name": c["name_zh" if lang == "zh" else "name_en"],
                 "address": {"@type": "PostalAddress",
                             "streetAddress": c["address_zh" if lang == "zh" else "address_en"],
                             "addressLocality": c["city_zh" if lang == "zh" else "city_en"],
                             "addressCountry": "TW"},
                 "telephone": split_phones(c["phone"])[0] if c["phone"] else ""}
        if c.get("lat"):
            entry["geo"] = {"@type": "GeoCoordinates", "latitude": c["lat"], "longitude": c["lng"]}
        items.append({"@type": "ListItem", "position": i, "item": entry})
    jsonld = json.dumps({"@context": "https://schema.org", "@type": "ItemList",
                         "name": UI_TEXT[lang]["seo_details_title"],
                         "numberOfItems": len(items), "itemListElement": items},
                        ensure_ascii=False)
    return render_template("details.html", lang=lang, t=UI_TEXT[lang], cities=cities,
                           no_coverage=no_coverage, jsonld=jsonld)


@app.route("/about/<lang>")
def about(lang):
    require_lang(lang)
    return render_template("about.html", lang=lang, t=UI_TEXT[lang])


@app.route("/contact/<lang>")
def contact(lang):
    require_lang(lang)
    return render_template("contact-form.html", lang=lang, t=UI_TEXT[lang],
                           thankyou_url=url_for("thankyou", _external=True))


@app.route("/companion")
def companion_root():
    return redirect("/companion/zh")


@app.route("/companion/<lang>")
def companion(lang):
    require_lang(lang)
    booking = "https://soulbrush.art/reiki.html" if lang == "zh" else "https://soulbrush.art/en/reiki.html"
    return render_template("companion.html", lang=lang, t=UI_TEXT[lang], booking_url=booking)


@app.route("/wallpapers")
def wallpapers():
    return render_template("wallpapers.html", lang="zh", t=UI_TEXT["zh"])


@app.route("/robots.txt")
def robots():
    return app.response_class(
        "User-agent: *\nAllow: /\nSitemap: https://vetmap.soulbrush.art/sitemap.xml\n",
        mimetype="text/plain")


@app.route("/sitemap.xml")
def sitemap():
    base = "https://vetmap.soulbrush.art"
    lastmod = max((c["last_verified"] or "" for c in load_clinics()), default="") or "2026-07-25"
    urls = []
    def u(path, mod=None):
        urls.append(f"<url><loc>{base}{path}</loc>" +
                    (f"<lastmod>{mod}</lastmod>" if mod else "") + "</url>")
    u("/", lastmod)
    for lang in ("zh", "en"):
        u(f"/route/{lang}", lastmod)
        u(f"/details/{lang}", lastmod)
        u(f"/about/{lang}")
        u(f"/companion/{lang}")
        u(f"/snakebite/{lang}")
        u(f"/contact/{lang}")
    u("/subscribe")
    u("/wallpapers")
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
           + "\n".join(urls) + "\n</urlset>\n")
    return app.response_class(xml, mimetype="application/xml")


@app.route("/thankyou.html")
def thankyou():
    return render_template("thankyou.html")


# ── Snakebite layer (2026-11-16) ─────────────────────────────────────────
# Night ERs on this map that are also TVMA antivenom storage/contact points
# (desk cross-check 2026-11-16 vs tw-tvma.org/serum.php, phones = our verified
# numbers). 弘隼 (Yilan) is listed by owner ruling 2026-11-16: it is Yilan's
# only night serum point — not a map listing. Stock moves; the page tells
# people to call first, every entry, no exceptions.
SNAKEBITE_POINTS = [
    {"region_zh": "台北市", "region_en": "Taipei",
     "name_zh": "布達羊急診動物醫院", "name_en": "Budayang Emergency Animal Hospital",
     "phone": "02-2834-1119", "hours_zh": "24 小時", "hours_en": "24 hours"},
    {"region_zh": "新北市（林口）", "region_en": "New Taipei (Linkou)",
     "name_zh": "上弦動物醫院 林口院區", "name_en": "Shangxian Animal Hospital, Linkou",
     "phone": "02-2609-0119", "hours_zh": "24 小時", "hours_en": "24 hours"},
    {"region_zh": "宜蘭縣", "region_en": "Yilan",
     "name_zh": "弘隼動物醫院", "name_en": "Hongsun Animal Hospital",
     "phone": "03-932-7600", "hours_zh": "時段請電話確認", "hours_en": "call to confirm hours"},
    {"region_zh": "桃園市", "region_en": "Taoyuan",
     "name_zh": "全日動物醫院", "name_en": "Quanri Animal Hospital",
     "phone": "03-271-7530", "hours_zh": "夜間 21:00–09:00", "hours_en": "nights 21:00–09:00"},
    {"region_zh": "新竹市", "region_en": "Hsinchu",
     "name_zh": "全天候動物醫院", "name_en": "All-Day Animal Hospital",
     "phone": "03-668-6356", "hours_zh": "24 小時", "hours_en": "24 hours"},
    {"region_zh": "台中市", "region_en": "Taichung",
     "name_zh": "慈愛動物醫院 台中總院", "name_en": "Ci-Ai Animal Hospital, Taichung HQ",
     "phone": "04-2406-6688", "hours_zh": "24 小時", "hours_en": "24 hours"},
    {"region_zh": "台中市", "region_en": "Taichung",
     "name_zh": "全國動物醫院 台中總院", "name_en": "Chuan Guo Animal Hospital, Taichung HQ",
     "phone": "04-2371-0496", "hours_zh": "夜間 21:30–08:30", "hours_en": "nights 21:30–08:30"},
    {"region_zh": "嘉義市", "region_en": "Chiayi",
     "name_zh": "高醫動物醫院", "name_en": "Kao-Yi Animal Hospital",
     "phone": "05-235-1339", "hours_zh": "約 20:00–00:30（深夜前）", "hours_en": "approx. 20:00–00:30"},
    {"region_zh": "台南市", "region_en": "Tainan",
     "name_zh": "慈愛動物醫院 台南總院", "name_en": "Ci-Ai Animal Hospital, Tainan HQ",
     "phone": "06-220-3166", "hours_zh": "24 小時", "hours_en": "24 hours"},
    # 宏力: owner ruling 2026-11-16 — Kaohsiung's only night serum point,
    # listed by the same logic as 弘隼 (serum access first; not a map listing)
    {"region_zh": "高雄市", "region_en": "Kaohsiung",
     "name_zh": "宏力動物醫院", "name_en": "Hongli Animal Hospital",
     "phone": "07-310-2819", "hours_zh": "24 小時緊急電話", "hours_en": "24h emergency line"},
]
SNAKEBITE_CHECKED = "2026-11"  # desk-verification stamp shown on the page


def snake_season_now():
    # Taiwan's snake-activity season, roughly April through October
    return 4 <= datetime.now(timezone(timedelta(hours=8))).month <= 10


@app.route("/subscribe")
def subscribe():
    # newsletter signup lives on its own page so the third-party form script
    # (MailerLite + reCAPTCHA) never loads on the emergency paths
    return render_template("subscribe.html", lang="zh", t=UI_TEXT["zh"])


@app.route("/snakebite")
def snakebite_root():
    return redirect("/snakebite/zh")


@app.route("/snakebite/<lang>")
def snakebite(lang):
    require_lang(lang)
    return render_template("snakebite.html", lang=lang, t=UI_TEXT[lang],
                           points=SNAKEBITE_POINTS, checked=SNAKEBITE_CHECKED)


# regions verified (2026-07) to have no night/24h emergency vet at all;
# shown on the details page so rural users don't search in vain
NO_COVERAGE = [
    {"zh": ("宜蘭縣", "最近的急診在大台北地區（雪隧車程約 1 小時）"),
     "en": ("Yilan County", "Nearest emergency care is in greater Taipei (~1 hr via Hsuehshan Tunnel)"),
     "evening": {"zh": "凱亞動物醫院（宜蘭市）門診至 21:00、週四週日休・03-932-5670；維倫斯動物醫院（宜蘭市）每日門診至 21:00，非門診時段急診採加價收費、收治與否請先電洽・03-935-3550（皆查證 2026-10）",
                 "en": "Kai Ya Animal Hospital (Yilan City) until 9PM, closed Thu & Sun · 03-932-5670; Wei Lun Si Animal Hospital (Yilan City) daily until 9PM, off-hours emergencies at surcharge — call first · 03-935-3550 (both verified Oct 2026)"}},
    {"zh": ("苗栗縣", "最近的急診在新竹市區或台中市區"),
     "en": ("Miaoli County", "Nearest emergency care is in Hsinchu City or Taichung City"),
     "evening": {"zh": "聖心動物醫院（竹南）週一至六門診至 21:00・037-461-332；銅鑼元宏獸醫診所（銅鑼）門診至 21:00、週三休，急症請先電話確認・037-981-328（皆查證 2026-10）",
                 "en": "Sheng Xin Animal Hospital (Zhunan) Mon–Sat until 9PM · 037-461-332; Tongluo Yuanhong Veterinary Clinic (Tongluo) until 9PM, closed Wed — call first for urgent cases · 037-981-328 (both verified Oct 2026)"}},
    {"zh": ("南投縣", "最近的急診在台中市區"),
     "en": ("Nantou County", "Nearest emergency care is in Taichung City"),
     "evening": {"zh": "慧光動物醫院（埔里）門診至 21:00，無固定公休（院方：除開會或上課外不休息，前往前請先電話確認）・049-290-1187（查證 2026-10）",
                 "en": "Hui Guang Animal Hospital (Puli) until 9PM, no fixed day off (closed only for meetings/training — call before heading over) · 049-290-1187 (verified Oct 2026)"}},
    {"zh": ("嘉義縣市（深夜時段）", "高醫至凌晨00:30、班尼夜間急診至02:00（週三休）、菁禾（2026-09 新開）每日至02:00——凌晨02:00前嘉義已無空窗日；之後最近的急診在台南市區"),
     "en": ("Chiayi (late night)", "Kao Yi until 12:30AM; Benny night ER until 2AM (closed Wed); Jing He (opened Sep 2026) daily until 2AM — Chiayi now has no uncovered night before 2AM; after that, the nearest emergency care is in Tainan City")},
    {"zh": ("台東縣", "最近的急診在花蓮市區或高雄市區（車程皆遠，請務必先電話聯絡）"),
     "en": ("Taitung County", "Nearest emergency care is in Hualien City or Kaohsiung City (both far — call ahead)")},
    {"zh": ("澎湖縣", "無夜間急診；緊急時請先電話聯絡當地日間診所"),
     "en": ("Penghu County", "No night emergency care; call a local daytime clinic first"),
     "evening": {"zh": "湖光動物醫院澎湖分院（馬公・預約制）僅週三、四門診至 21:00・06-926-9691（查證 2026-10）",
                 "en": "Hu Kuang Animal Hospital Penghu Branch (Magong, by appointment) Wed & Thu only, until 9PM · 06-926-9691 (verified Oct 2026)"}},
    {"zh": ("金門・馬祖", "金門無夜間急診，緊急時請先電話聯絡當地日間診所；馬祖島上目前沒有獸醫院"),
     "en": ("Kinmen / Matsu", "Kinmen has no night emergency care — call a local daytime clinic first; Matsu currently has no veterinary clinic at all")},
]


# legacy URLs (bookmarks, search engines)
LEGACY = {
    "/route-en": "/route/en", "/route-zh": "/route/zh",
    "/detail-en": "/details/en", "/detail-zh": "/details/zh",
    "/contact": "/contact/en", "/contact-zh": "/contact/zh",
}
for old, new in LEGACY.items():
    app.add_url_rule(old, f"legacy_{old.strip('/')}",
                     lambda new=new: redirect(new, 301))


if __name__ == "__main__":
    app.run(debug=True)
