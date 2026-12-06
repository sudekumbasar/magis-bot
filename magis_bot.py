#!/usr/bin/env python3
"""
Plaza (plaza.newnewnew.space) – Noord-Brabant yeni ilan bildirimi botu.

Sitenin herkese açık ilan listesini (JSON) okur; bölgesi "Nederland - Noord-Brabant"
olan yeni bir ilan çıkarsa ntfy ve/veya Telegram ile telefona bildirim gönderir.

Kullanım:
    python magis_bot.py            # bir kez kontrol et (GitHub Actions bunu çalıştırır)
    python magis_bot.py --loop 300 # kendi bilgisayarında 5 dakikada bir
    python magis_bot.py --test     # deneme bildirimi
    python magis_bot.py --list     # şu anki Brabant ilanlarını yazdır (bildirim yok)

Ortam değişkenleri:
    NTFY_TOPIC                          ntfy.sh konu adı
    TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID  (opsiyonel)
    REGION_KEYWORD                      varsayılan "Noord-Brabant"
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

BASE = "https://plaza.newnewnew.space"
API = f"{BASE}/portal/object/frontend/getallobjects/format/json"
DETAIL = f"{BASE}/en/availables-places/living-place/details/{{key}}"
LIST_PAGE = f"{BASE}/en/availables-places/living-place"
REGION_KEYWORD = os.environ.get("REGION_KEYWORD", "Noord-Brabant").lower()
STATE_FILE = Path(os.environ.get("STATE_FILE", Path(__file__).with_name("state.json")))

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "X-Requested-With": "XMLHttpRequest",
    "Referer": LIST_PAGE,
}


def log(msg):
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}", flush=True)


def name(v):
    """Hexia alanları bazen {"name": ...}, bazen düz metin olabiliyor."""
    if isinstance(v, dict):
        return v.get("name") or v.get("localizedName") or ""
    return v or ""


def load_state():
    if STATE_FILE.exists():
        try:
            s = json.loads(STATE_FILE.read_text())
            if "plaza_seen" in s:
                return s
        except json.JSONDecodeError:
            pass
    return {"plaza_seen": {}, "initialized": False}


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False, sort_keys=True))


def notify(title, body, link=LIST_PAGE):
    sent = False
    topic = os.environ.get("NTFY_TOPIC")
    if topic:
        try:
            requests.post(f"https://ntfy.sh/{topic}", data=body.encode("utf-8"),
                          headers={"Title": title.encode("utf-8"), "Click": link,
                                   "Priority": "high", "Tags": "house"},
                          timeout=15).raise_for_status()
            sent = True
        except requests.RequestException as e:
            log(f"ntfy hatası: {e}")
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if token and chat:
        try:
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          json={"chat_id": chat, "text": f"{title}\n\n{body}\n\n{link}"},
                          timeout=15).raise_for_status()
            sent = True
        except requests.RequestException as e:
            log(f"Telegram hatası: {e}")
    if not sent:
        log("UYARI: bildirim gönderilmedi (NTFY_TOPIC / TELEGRAM_* yok).")
    log(f"{title} | {body}")


def fetch_listings():
    r = requests.post(API, headers=HEADERS, timeout=30)
    if r.status_code >= 400 or not r.text.strip().startswith(("{", "[")):
        r = requests.get(API, headers=HEADERS, timeout=30)
    r.raise_for_status()
    data = r.json()
    if isinstance(data, dict):
        return data.get("result") or data.get("data") or []
    return data


def describe(o):
    addr = f"{o.get('street', '')} {o.get('houseNumber', '')}{(' ' + o['houseNumberAddition']) if o.get('houseNumberAddition') else ''}".strip()
    city = name(o.get("city"))
    rent = o.get("totalRent") or o.get("netRent")
    rent_s = f"€{float(rent):,.2f} p/m" if rent not in (None, "") else ""
    typ = name(o.get("dwellingType"))
    area = o.get("areaDwelling") or o.get("sizeDwelling") or ""
    parts = [f"{addr}, {city}", typ, rent_s, f"{area} m²" if area else ""]
    closing = o.get("closingDate")
    if closing:
        parts.append(f"son başvuru: {closing[:16]}")
    return " · ".join(p for p in parts if p)


def link_for(o):
    key = o.get("urlKey")
    return DETAIL.format(key=key) if key else LIST_PAGE


def is_target(o):
    return REGION_KEYWORD in name(o.get("regio")).lower()


def check_once(list_only=False):
    state = load_state()
    items = fetch_listings()
    targets = [o for o in items if is_target(o)]
    log(f"Toplam ilan: {len(items)} | {REGION_KEYWORD}: {len(targets)}")

    if list_only:
        for o in targets:
            print(" -", describe(o), "→", link_for(o))
        return

    if not items:
        log("Liste boş geldi; site yapısı değişmiş olabilir.")
        return

    first_run = not state["initialized"]
    new = [o for o in targets if str(o.get("id")) not in state["plaza_seen"]]
    for o in new:
        state["plaza_seen"][str(o.get("id"))] = {
            "first_seen": datetime.now().isoformat(timespec="minutes"),
            "text": describe(o)}

    if first_run:
        # İlk çalıştırmada mevcut ilanları tek bir özet bildirimle gönder
        if targets:
            body = "\n".join("• " + describe(o) for o in targets[:10])
            if len(targets) > 10:
                body += f"\n… ve {len(targets) - 10} ilan daha"
            notify(f"Bot hazır ✅ Şu an Noord-Brabant'ta {len(targets)} ilan var", body, LIST_PAGE)
        else:
            notify("Bot hazır ✅", "Şu an Noord-Brabant'ta ilan yok, yeni ilan çıkınca haber vereceğim.")
        state["initialized"] = True
    else:
        for o in new:
            notify("🏠 Noord-Brabant'ta yeni ilan!", describe(o), link_for(o))

    save_state(state)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", type=int, metavar="SANİYE")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.test:
        notify("Bot test ✅", "Bildirimler çalışıyor.")
        return
    if a.list or not a.loop:
        check_once(list_only=a.list)
        return
    while True:
        try:
            check_once()
        except Exception as e:
            log(f"Hata: {e}")
        time.sleep(a.loop)


if __name__ == "__main__":
    sys.exit(main())
