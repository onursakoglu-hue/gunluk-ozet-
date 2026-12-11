import json
import os
import re
import smtplib
import ssl
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from email.mime.text import MIMEText

MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.1-flash-lite")
API_KEY = os.environ["GEMINI_API_KEY"]
GMAIL = os.environ["GMAIL_ADDRESS"]
GMAIL_PASS = os.environ["GMAIL_APP_PASSWORD"]
ALICI = os.environ.get("ALICI_EPOSTA") or GMAIL

TOPICS = [
    ("Türkiye sağlık politikaları",
     "Sağlık Bakanlığı OR sağlık politikası OR SGK OR sağlık reformu", "tr", "TR", 3),
    ("Türkiye sağlık yönetimi",
     "sağlık yönetimi OR hastane yönetimi OR şehir hastanesi", "tr", "TR", 7),
    ("Dünya sağlık politikaları",
     "health policy OR WHO OR public health policy", "en", "US", 3),
    ("Dünyada sağlık yönetimi politikaları ve makaleleri",
     "health management policy OR healthcare management OR hospital management", "en", "US", 7),
    ("Kocaeli sağlık politikaları", "Kocaeli sağlık", "tr", "TR", 7),
    ("Kocaelispor sağlık haberleri",
     "Kocaelispor sakatlık OR Kocaelispor sağlık OR Kocaelispor doktor", "tr", "TR", 7),
    ("Dünyada futbol kulüplerinin sağlık politikaları",
     "football club player health policy OR medical department", "en", "US", 7),
    ("Ekonomi ve borsa", "borsa OR ekonomi OR Borsa İstanbul", "tr", "TR", 1),
]


def fetch_news(query, lang, country, days, limit=12):
    params = urllib.parse.urlencode({
        "q": f"{query} when:{days}d",
        "hl": lang,
        "gl": country,
        "ceid": f"{country}:{lang}",
    })
    url = f"https://news.google.com/rss/search?{params}"
    with urllib.request.urlopen(url, timeout=30) as r:
        root = ET.fromstring(r.read())
    items = []
    for item in root.iter("item"):
        items.append({
            "baslik": item.findtext("title", ""),
            "link": item.findtext("link", ""),
        })
        if len(items) >= limit:
            break
    return items


def ask_gemini(prompt):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode()
    req = urllib.request.Request(
        url, data=body,
        headers={"Content-Type": "application/json", "x-goog-api-key": API_KEY},
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        data = json.load(r)
    return data["candidates"][0]["content"]["parts"][0]["text"]


def konusma_metni(t):
    t = re.sub(r"\(?\s*https?://\S+\)?", "", t)
    t = re.sub(r"[*#_`>\[\]]", "", t)
    return re.sub(r"[ \t]+\n", "\n", t).strip()


def main():
    bolumler = []
    kayit = []
    for baslik, sorgu, dil, ulke, gun in TOPICS:
        try:
            haberler = fetch_news(sorgu, dil, ulke, gun)
        except Exception as e:
            bolumler.append(f"## {baslik}\nHaberler alınamadı: {e}\n")
            continue
        if not haberler:
            bolumler.append(f"## {baslik}\nBu dönemde yeni haber bulunamadı.\n")
            continue
        liste = "\n".join(f"- {h['baslik']} ({h['link']})" for h in haberler)
        prompt = (
            f"Aşağıda '{baslik}' konusuyla ilgili haber başlıkları var. "
            "Türkçe olarak en önemli gelişmeleri 5-7 madde halinde özetle. "
            "Her madde 2 cümle olsun: ne olduğunu ve neden önemli olduğunu anlat. "
            "Yorumun yalnızca başlıklardan çıkarılabilen bilgiyle sınırlı olsun, bilgi uydurma. "
            "Haber kaynağının adını belirt. Başlıklar başka dilde olsa da özeti Türkçe yaz. "
            "Her maddenin sonuna ilgili linki ekle.\n\n" + liste
        )
        try:
            ozet = ask_gemini(prompt)
            kayit.append({"baslik": baslik, "ozet": konusma_metni(ozet)})
        except Exception as e:
            ozet = f"Özet oluşturulamadı ({e}). Ham başlıklar:\n{liste}"
        bolumler.append(f"## {baslik}\n{ozet}\n")
        time.sleep(3)

    tarih = datetime.now().strftime("%d.%m.%Y")

    with open("ozet.json", "w", encoding="utf-8") as f:
        json.dump({"tarih": tarih, "bolumler": kayit}, f, ensure_ascii=False, indent=1)

    govde = f"Günaydın! İşte {tarih} özetin:\n\n" + "\n".join(bolumler)
    msg = MIMEText(govde, "plain", "utf-8")
    msg["Subject"] = f"Günlük özet - {tarih}"
    msg["From"] = GMAIL
    msg["To"] = ALICI
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context()) as s:
        s.login(GMAIL, GMAIL_PASS)
        s.send_message(msg)
    print("Gönderildi.")


if __name__ == "__main__":
    main()
