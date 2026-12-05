#!/usr/bin/env python3
"""
Magis Real Estate – Noord-Brabant yeni ilan bildirimi botu.

https://magisrealestate.com/for-rent sayfasını kontrol eder; Noord-Brabant'taki
şehirlerde (Eindhoven, Tilburg, 's-Hertogenbosch ...) yeni bir ilan çıkarsa
telefona bildirim gönderir (ntfy ve/veya Telegram).

Kullanım:
    python magis_bot.py            # bir kez kontrol et (GitHub Actions bunu çalıştırır)
    python magis_bot.py --loop 300 # kendi bilgisayarında 5 dakikada bir sürekli kontrol
    python magis_bot.py --test     # sadece deneme bildirimi gönder

Ortam değişkenleri (en az biri gerekli):
    NTFY_TOPIC          ntfy.sh konu adı (ör. sude-magis-brabant-8k2q)
    TELEGRAM_BOT_TOKEN  Telegram bot token'ı   } ikisi birlikte
    TELEGRAM_CHAT_ID    Telegram chat id       }
"""

import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

URL = "https://magisrealestate.com/for-rent"
STATE_FILE = Path(os.environ.get("STATE_FILE", Path(__file__).with_name("state.json")))

# Noord-Brabant şehirleri. Sitede şu an Brabant'tan sadece ilk üçü var,
# diğerleri ileride eklenirse diye listede.
BRABANT_CITIES = [
    "eindhoven", "tilburg", "'s-hertogenbosch", "s-hertogenbosch", "hertogenbosch",
    "den bosch", "breda", "helmond", "oss", "roosendaal", "bergen op zoom",
    "veldhoven", "waalwijk", "oosterhout", "uden", "best", "geldrop", "boxtel",
    "vught", "valkenswaard", "goirle", "dongen", "rosmalen",
]

# Site menüsündeki, ilan olmayan linkler
NAV_PATHS = {
    "", "/", "/for-rent", "/projects", "/about-us", "/faq", "/login", "/register",
    "/jobs", "/terms-and-conditions", "/privacy-policy", "/forgot-password",
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
    ),
    "Accept-Language": "en-GB,en;q=0.9,nl;q=0.8",
}


# ---------------------------------------------------------------- yardımcılar
def log(msg: str) -> None:
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


def is_brabant(text: str) -> bool:
    t = text.lower().replace("’", "'")
    for city in BRABANT_CITIES:
        # "best", "oss" gibi kısa isimler başka kelimelerin içinde eşleşmesin
        if re.search(r"(?<![a-z])" + re.escape(city) + r"(?![a-z])", t):
            return True
    return False


def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text())
        except json.JSONDecodeError:
            pass
    return {"seen": {}, "last_count": 0}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False, sort_keys=True))


# ---------------------------------------------------------------- bildirim
def notify(title: str, body: str, link: str = URL) -> None:
    sent = False

    topic = os.environ.get("NTFY_TOPIC")
    if topic:
        try:
            requests.post(
                f"https://ntfy.sh/{topic}",
                data=body.encode("utf-8"),
                headers={
                    "Title": title.encode("utf-8"),
                    "Click": link,
                    "Priority": "high",
                    "Tags": "house",
                },
                timeout=15,
            ).raise_for_status()
            sent = True
        except requests.RequestException as e:
            log(f"ntfy hatası: {e}")

    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if token and chat:
        try:
            requests.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat, "text": f"{title}\n\n{body}\n\n{link}",
                      "disable_web_page_preview": False},
                timeout=15,
            ).raise_for_status()
            sent = True
        except requests.RequestException as e:
            log(f"Telegram hatası: {e}")

    if not sent:
        log("UYARI: bildirim gönderilmedi (NTFY_TOPIC veya TELEGRAM_* ayarlı değil). Mesaj:")
    log(f"{title} | {body}")


# ---------------------------------------------------------------- sayfa okuma
def fetch_html() -> str:
    r = requests.get(URL, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.text


def parse(html: str):
    """(ilan_sayısı, [ilanlar]) döndürür. ilan = {id, url, text}"""
    soup = BeautifulSoup(html, "html.parser")
    page_text = soup.get_text(" ", strip=True)

    m = re.search(r"(\d+)\s+available residences?", page_text, re.I)
    count = int(m.group(1)) if m else None

    listings = {}
    for a in soup.find_all("a", href=True):
        url = urljoin(URL, a["href"])
        p = urlparse(url)
        if p.netloc and "magisrealestate.com" not in p.netloc:
            continue
        path = p.path.rstrip("/")
        if path in NAV_PATHS or path.startswith(("/build", "/storage", "/img")):
            continue
        if url.startswith(("mailto:", "tel:")):
            continue

        # İlan kartını bul: linkten yukarı çıkıp fiyat (€) veya m² içeren ilk kutu
        card = a
        for _ in range(6):
            if card.parent is None:
                break
            card = card.parent
            txt = card.get_text(" ", strip=True)
            if "€" in txt or "m²" in txt or "m2" in txt:
                break
        text = re.sub(r"\s+", " ", card.get_text(" ", strip=True))[:300]
        if "€" not in text and "m²" not in text and "m2" not in text:
            continue  # ilan kartına benzemiyor
        listings[url] = {"id": url, "url": url, "text": text}

    return count, list(listings.values())


# ---------------------------------------------------------------- ana kontrol
def check_once() -> None:
    state = load_state()
    html = fetch_html()
    count, listings = parse(html)
    log(f"Sayfadaki ilan sayısı: {count} | ayrıştırılan kart: {len(listings)}")

    if count is None and not listings:
        log("Sayfa yapısı değişmiş olabilir: ilan sayısı okunamadı.")
        if not state.get("structure_warned"):
            notify("Magis bot: sayfa okunamadı",
                   "Sitenin yapısı değişmiş olabilir, botu kontrol et.")
            state["structure_warned"] = True
            save_state(state)
        return
    state["structure_warned"] = False

    new_brabant = []
    for l in listings:
        if l["id"] in state["seen"]:
            continue
        state["seen"][l["id"]] = {"first_seen": datetime.now().isoformat(timespec="minutes"),
                                  "text": l["text"]}
        if is_brabant(l["text"]):
            new_brabant.append(l)

    for l in new_brabant:
        notify("🏠 Magis: Noord-Brabant'ta yeni ilan!", l["text"], l["url"])

    # Yedek: sayı arttı ama kartları ayrıştıramadıysak yine de haber ver
    if count and count > state.get("last_count", 0) and not listings:
        notify("🏠 Magis: yeni ilan çıktı",
               f"Sitede şu an {count} ilan var (önceki: {state.get('last_count', 0)}). "
               "Şehri kontrol etmek için sayfaya bak.")

    if count is not None:
        state["last_count"] = count
    save_state(state)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", type=int, metavar="SANİYE",
                    help="sürekli çalış, her N saniyede bir kontrol et")
    ap.add_argument("--test", action="store_true", help="deneme bildirimi gönder")
    args = ap.parse_args()

    if args.test:
        notify("Magis bot test ✅", "Bildirimler çalışıyor.")
        return

    if not args.loop:
        check_once()
        return

    while True:
        try:
            check_once()
        except Exception as e:  # ağ hatası vb. döngüyü durdurmasın
            log(f"Hata: {e}")
        time.sleep(args.loop)


if __name__ == "__main__":
    sys.exit(main())
