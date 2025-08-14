"""
Precise ss.lv scraper -> site/data/listings.json with house-number geocoding.
- Visits list pages, then detail pages to extract street + house number.
- Geocodes via Nominatim (1 req/sec) with cache; optional Google fallback.
- Respects robots.txt / ToS — use responsibly for personal, non-commercial use.

Env:
- NOMINATIM_EMAIL: email used in User-Agent (recommended)
- GOOGLE_MAPS_API_KEY: optional fallback geocoder
"""
import os, re, time, json, random, hashlib, math
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

BASE = "https://www.ss.lv"
LIST_PAGES = [
    "/ru/real-estate/flats/riga/",
    "/ru/real-estate/flats/jurmala/",
    "/ru/real-estate/homes-summer-residences/riga-region/",
    "/ru/real-estate/premises/riga/",
]
MAX_PAGES_PER_SECTION = 3  # be polite

ROOT = os.path.dirname(__file__)
OUT = os.path.join(ROOT, "..", "site", "data", "listings.json")
CACHE_DIR = os.path.join(ROOT, "cache")
GEOCODE_CACHE = os.path.join(CACHE_DIR, "geocode.json")
DETAIL_CACHE = os.path.join(CACHE_DIR, "detail.json")
os.makedirs(CACHE_DIR, exist_ok=True)

def load_cache(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return {}

def save_cache(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)

GEO = load_cache(GEOCODE_CACHE)
DET = load_cache(DETAIL_CACHE)

UA_EMAIL = os.getenv("NOMINATIM_EMAIL", "your-email@example.com")
HEADERS = {
    "User-Agent": f"Mozilla/5.0 (educational, non-commercial map; {UA_EMAIL})"
}

def clean_text(s):
    if not s: return ""
    return re.sub(r"\s+", " ", s).strip()

def parse_price_eur(text):
    if not text: return None
    m = re.search(r"([\d\s,\.]+)\s*€", text.replace("\xa0"," "))
    if not m: return None
    num = m.group(1).replace(" ", "").replace(",", "")
    try: return int(float(num))
    except: return None

def get_soup(url):
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return BeautifulSoup(r.text, "html.parser")

def scrape_list(url):
    items = []
    for page in range(1, MAX_PAGES_PER_SECTION+1):
        list_url = url if page==1 else url.rstrip("/") + f"/page{page}.html"
        print("List:", list_url)
        soup = get_soup(list_url)
        rows = soup.select("table#filter_frm ~ table tr")
        for tr in rows:
            a = tr.select_one("a[href*='/real-estate/']")
            if not a: continue
            href = urljoin(BASE, a.get("href"))
            title = clean_text(a.get_text())
            cols = [clean_text(td.get_text()) for td in tr.select("td")]
            text = " ".join(cols)
            price = parse_price_eur(text)
            thumb = None
            img = tr.select_one("img[src]")
            if img:
                thumb = urljoin(BASE, img.get("src"))
            items.append({"url": href, "title": title, "price_eur": price, "thumb": thumb})
        # be polite
        time.sleep(random.uniform(2.0, 3.0))
    # de-dupe by URL
    seen = {}
    for it in items:
        seen[it["url"]] = it
    return list(seen.values())

FIELD_ALIASES = {
    "Адрес": "address", "Adrese": "address",
    "Город": "city", "Pilsēta": "city",
    "Район": "district", "Rajons": "district",
    "Улица": "street", "Iela": "street",
    "Дом": "house", "Māja": "house",
    "Комнат": "rooms", "Istabas": "rooms",
    "Площадь": "size_m2", "Platība": "size_m2",
    "Серия": "series",
}

def parse_detail(url):
    if url in DET:
        return DET[url]
    print("Detail:", url)
    soup = get_soup(url)
    # title
    title = clean_text(soup.select_one("h2") and soup.select_one("h2").get_text()) or None
    # key-value table
    kv = {}
    for tr in soup.select("table#page_main tr"):
        tds = tr.select("td")
        if len(tds) == 2:
            k = clean_text(tds[0].get_text().strip(":"))
            v = clean_text(tds[1].get_text())
            if k in FIELD_ALIASES:
                kv[FIELD_ALIASES[k]] = v
            # direct address line sometimes appears as "Адрес:" in a different block
    # Try to find address from labeled spans/divs too
    address = kv.get("address")
    if not address:
        cand = soup.find(text=re.compile(r"Адрес|Adrese", re.I))
        if cand and cand.parent and cand.parent.next_sibling:
            address = clean_text(cand.parent.next_sibling.get_text())
    # Compose full address
    parts = []
    for key in ["street", "house", "address"]:
        if kv.get(key): parts.append(kv[key])
    if not parts and address:
        parts = [address]
    city = kv.get("city")
    district = kv.get("district")
    # Type guess
    typ = None
    u = url.lower()
    if "/flats/" in u: typ = "Квартира"
    elif "/homes-summer-residences/" in u: typ = "Дом"
    elif "/premises/" in u: typ = "Коммерческая"
    elif "/land-plots/" in u: typ = "Земля"
    elif "/garages/" in u: typ = "Гараж"
    # Thumb
    thumb = None
    img = soup.select_one("img[src*='/images/']")
    if img:
        thumb = urljoin(BASE, img.get("src"))
    out = {
        "title": title,
        "address_line": ", ".join([p for p in parts if p]),
        "city": city or district or "",
        "region": city or district or "",
        "type": typ,
        "rooms": re.findall(r"\d+", kv.get("rooms",""))[0] if kv.get("rooms") and re.findall(r"\d+", kv.get("rooms","")) else None,
        "size_m2": re.findall(r"[\d\.]+", kv.get("size_m2",""))[0] if kv.get("size_m2") and re.findall(r"[\d\.]+", kv.get("size_m2","")) else None,
        "thumb": thumb
    }
    DET[url] = out
    save_cache(DETAIL_CACHE, DET)
    time.sleep(random.uniform(1.5, 2.5))
    return out

def geocode(addr, city=None):
    if not addr: return None
    q = addr if not city else f"{addr}, {city}, Latvia"
    if q in GEO:
        return GEO[q]
    # Nominatim
    nom_email = os.getenv("NOMINATIM_EMAIL", "your-email@example.com")
    params = {"q": q, "format": "json", "addressdetails": 0, "limit": 1}
    try:
        r = requests.get("https://nominatim.openstreetmap.org/search", params=params,
                         headers={"User-Agent": f"geo/1.0 ({nom_email})"}, timeout=25)
        if r.status_code == 200:
            js = r.json()
            if js:
                lat = float(js[0]["lat"]); lon = float(js[0]["lon"])
                GEO[q] = [lat, lon]
                save_cache(GEOCODE_CACHE, GEO)
                time.sleep(1.1)  # 1 req/sec
                return GEO[q]
    except Exception as e:
        pass
    # Google fallback
    gkey = os.getenv("GOOGLE_MAPS_API_KEY")
    if gkey:
        try:
            r = requests.get("https://maps.googleapis.com/maps/api/geocode/json",
                             params={"address": q, "key": gkey}, timeout=25)
            js = r.json()
            if js.get("results"):
                loc = js["results"][0]["geometry"]["location"]
                GEO[q] = [loc["lat"], loc["lng"]]
                save_cache(GEOCODE_CACHE, GEO)
                time.sleep(0.5)
                return GEO[q]
        except Exception as e:
            pass
    return None

def main():
    listings = []
    # 1) list pages
    for path in LIST_PAGES:
        try:
            listings.extend(scrape_list(urljoin(BASE, path)))
        except Exception as e:
            print("List error:", path, e)
    # dedupe
    by_url = {}
    for it in listings: by_url[it["url"]] = it
    listings = list(by_url.values())
    # 2) details + geocode
    enriched = []
    for it in listings:
        try:
            d = parse_detail(it["url"])
            address = d.get("address_line") or d.get("city") or ""
            coords = geocode(address, d.get("city"))
            enriched.append({
                "id": re.sub(r"[^a-z0-9]+","-", (it.get("title") or it["url"]).lower()).strip("-")[:80],
                "title": d.get("title") or it.get("title") or "Объявление",
                "type": d.get("type"),
                "region": d.get("city") or "",
                "city": d.get("city") or "",
                "address": address,
                "price_eur": it.get("price_eur"),
                "size_m2": d.get("size_m2"),
                "rooms": d.get("rooms"),
                "coords": coords,
                "url": it["url"],
                "thumb": d.get("thumb") or it.get("thumb")
            })
        except Exception as e:
            print("Detail error:", it["url"], e)
    # filter only with coordinates
    enriched = [x for x in enriched if x.get("coords")]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(enriched, f, ensure_ascii=False, indent=2)
    print("Saved", OUT, len(enriched), "items")

if __name__ == "__main__":
    main()
