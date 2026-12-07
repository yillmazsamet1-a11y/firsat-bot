from datetime import datetime, timedelta, timezone
import json
import os
import re
import sys
import time
import requests
from playwright.sync_api import sync_playwright

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "9203702774:AAHRD7T3aprg_yOozgQv1I_wBCb7yehq4Ck").strip()
KANAL = os.environ.get("TELEGRAM_CHANNEL_ID", "@anlikiindirim").strip()
TAG = os.environ.get("AMAZON_ASSOCIATE_TAG", "anlikiindirim-21").strip()

MIN_INDIRIM = int(os.environ.get("MIN_INDIRIM", "20"))
MIN_FIYAT = float(os.environ.get("MIN_FIYAT", "50"))
GORSEL_ZORUNLU = os.environ.get("GORSEL_ZORUNLU", "1").strip() != "0"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
GECMIS_DOSYASI = os.path.join(BASE_DIR, "paylasilan_gecmisi.json")
DURUM_DOSYASI = os.path.join(BASE_DIR, "durum.json")
TEKRAR_SURESI_SN = 24 * 3600

TR_TZ = timezone(timedelta(hours=3))
TARAMA_URL = os.environ.get(
    "AMAZON_DEAL_URL",
    "https://www.amazon.com.tr/gp/goldbox",
).strip()


def simdi_tr_str() -> str:
    return datetime.now(TR_TZ).strftime("%Y-%m-%d %H:%M:%S")


def tr_para(tutar: float) -> str:
    return f"{tutar:,.2f} TL".replace(",", "X").replace(".", ",").replace("X", ".")


def istenmeyen_urun_mu(baslik: str) -> bool:
    t = re.sub(r"\s+", " ", (baslik or "")).strip().lower()
    if len(t) < 10:
        return True
    if re.fullmatch(r"%?\s*\d{1,2}\s*(?:%\s*)?indirim", t, flags=re.IGNORECASE):
        return True
    yasakli = [
        r"\bfırsatı\b",
        r"\bfırsatlar\b",
        r"\bkampanyası\b",
        r"\bkampanyalar\b",
        r"\bindirimler\b",
        r"\bgülümseten kasım\b",
        r"\bgünün fırsatı\b",
        r"\bçok satanlar\b",
        r"\bönceki fiyat\b",
        r"\bkalan süre\b",
        r"\blego\b",
        r"\bfigür\b",
        r"\bmaket\b",
        r"\bkoleksiyon\b",
    ]
    return any(re.search(pat, t, flags=re.IGNORECASE) for pat in yasakli)


def baslik_temizle(ham_baslik: str) -> str:
    s = re.sub(r"\s+", " ", (ham_baslik or "")).strip()
    s = re.split(
        r"(?:\s*[-–—|]?\s*%?\s*\d{1,2}\s*%\s*indirim|\s*%\s*\d{1,2}\s*indirim|\s*\d+\s*günün\s*en\s*düşük\s*fiyat[ıi]|\s*önceki\s*fiyat|\s*kalan\s*süre|\s*\d{1,3}(?:\.\d{3})*,\d{2}\s*(?:TL|₺))",
        s,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    s = re.sub(r"\s*[-–—:,;|]+\s*$", "", s).strip()
    if len(s) > 85:
        kisa = s[:85].rsplit(" ", 1)[0].strip()
        s = kisa if len(kisa) >= 20 else s[:85].strip()
    s = re.sub(r"\s*[-–—:,;|]+\s*$", "", s).strip()
    if istenmeyen_urun_mu(s):
        return ""
    return s


def baslik_normalize(baslik: str) -> str:
    t = re.sub(r"[^\w\sçğıöşü]", " ", (baslik or "").lower(), flags=re.UNICODE)
    return re.sub(r"\s+", " ", t).strip()


def anahtar_uret(baslik: str, fiyat) -> str | None:
    if not baslik or fiyat is None:
        return None
    try:
        fiyat_norm = round(float(fiyat), 2)
    except (TypeError, ValueError):
        return None
    norm_b = baslik_normalize(baslik)
    if len(norm_b) < 8:
        return None
    return f"{norm_b}|{fiyat_norm}"


def gecmis_yukle() -> dict:
    simdi = time.time()
    try:
        with open(GECMIS_DOSYASI, "r", encoding="utf-8") as f:
            kayitlar = json.load(f)
        if not isinstance(kayitlar, dict):
            kayitlar = {}
    except Exception:
        kayitlar = {}
    return {
        k: v
        for k, v in kayitlar.items()
        if isinstance(v, (int, float)) and (simdi - v) < TEKRAR_SURESI_SN
    }


def daha_once_paylasildi_mi(baslik: str, fiyat) -> bool:
    anahtar = anahtar_uret(baslik, fiyat)
    if not anahtar:
        return True
    return anahtar in gecmis_yukle()


def paylasim_kaydet(baslik: str, fiyat) -> None:
    anahtar = anahtar_uret(baslik, fiyat)
    if not anahtar:
        return
    kayitlar = gecmis_yukle()
    kayitlar[anahtar] = time.time()
    with open(GECMIS_DOSYASI, "w", encoding="utf-8") as f:
        json.dump(kayitlar, f, ensure_ascii=False, indent=2)


def fiyat_sayiya_cevir(metin: str) -> float | None:
    if not metin:
        return None
    norm = re.sub(r"(\d{1,3}(?:\.\d{3})*)\s+(\d{2})\s*(TL|₺)", r"\1,\2", str(metin), flags=re.IGNORECASE)
    temiz = re.sub(r"[^\d,\.]", "", norm).strip()
    if not temiz:
        return None
    if "," in temiz:
        temiz = temiz.replace(".", "").replace(",", ".")
    elif temiz.count(".") > 1:
        temiz = temiz.replace(".", "")
    try:
        val = float(temiz)
        return val if 1.0 <= val <= 500000.0 else None
    except ValueError:
        return None


def asin_ve_link_ayarla(girdi: str) -> tuple[str, str]:
    s = (girdi or "").strip()
    m = re.search(r"/dp/([A-Z0-9]{10})", s, flags=re.IGNORECASE)
    if not m and re.fullmatch(r"[A-Z0-9]{10}", s, flags=re.IGNORECASE):
        m = re.match(r"([A-Z0-9]{10})", s, flags=re.IGNORECASE)
    if m:
        asin = m.group(1).upper()
        return asin, f"https://www.amazon.com.tr/dp/{asin}?tag={TAG}"
    if "tag=" in s:
        link = re.sub(r"tag=[^&]+", f"tag={TAG}", s)
    elif "?" in s:
        link = f"{s}&tag={TAG}"
    else:
        link = f"{s}?tag={TAG}"
    return "", link


def gorsel_url_temizle(raw_img: str) -> str:
    s = (raw_img or "").strip()
    if not s or s.startswith("data:image"):
        return ""
    if " " in s and ("http" in s or "m.media-amazon.com" in s):
        parcalar = [p.strip().split(" ")[0] for p in s.split(",") if p.strip()]
        if parcalar:
            s = parcalar[-1]
    if s.startswith("//"):
        s = "https:" + s
    return s if s.startswith("http") else ""


def firsatlari_cek(url: str, limit: int = 20) -> list[dict]:
    aday_url_listesi = [url]
    if "goldbox" not in url:
        aday_url_listesi.append("https://www.amazon.com.tr/gp/goldbox")

    ham_liste = []
    with sync_playwright() as p:
        b = p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled"],
        )
        ctx = b.new_context(
            locale="tr-TR",
            viewport={"width": 1366, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
        )
        ctx.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined});")
        pg = ctx.new_page()

        for hedef_url in aday_url_listesi:
            pg.goto(hedef_url, wait_until="domcontentloaded", timeout=45000)
            pg.wait_for_timeout(3500)

            for _ in range(7):
                pg.mouse.wheel(0, 1600)
                pg.wait_for_timeout(1100)

            sayfa_basligi = pg.title()
            dp_link_sayisi = pg.locator('a[href*="/dp/"]').count()
            print(f"URL: {hedef_url} | Title: {sayfa_basligi} | /dp/ link: {dp_link_sayisi}", flush=True)

            eval_sonuc = pg.evaluate(
                r"""(maxItems) => {
                    const seenAsin = new Set();
                    const out = [];
                    const stats = {
                        totalNodes: 0,
                        uniqueAsin: 0,
                        hasTitle: 0,
                        hasPrice: 0,
                        hasImg: 0,
                        sampleMissingPrice: []
                    };

                    const candidates = Array.from(
                        document.querySelectorAll('[data-asin], [data-testid*="deal"], .a-carousel-card, a[href*="/dp/"]')
                    );
                    stats.totalNodes = candidates.length;

                    for (const el of candidates) {
                        let asin = (el.getAttribute('data-asin') || '').trim();
                        let linkEl = null;

                        if (!/^[A-Z0-9]{10}$/i.test(asin)) {
                            linkEl = el.matches('a[href*="/dp/"]') ? el : el.querySelector('a[href*="/dp/"]');
                            if (!linkEl) continue;
                            const href = linkEl.getAttribute('href') || '';
                            const m = href.match(/\/dp\/([A-Z0-9]{10})/i);
                            if (!m) continue;
                            asin = m[1].toUpperCase();
                        } else {
                            linkEl = el.querySelector('a[href*="/dp/"]') || el;
                        }

                        if (!asin || seenAsin.has(asin)) continue;
                        seenAsin.add(asin);
                        stats.uniqueAsin++;

                        let card = el;
                        for (let i = 0; i < 5 && card && card.parentElement; i++) {
                            const parent = card.parentElement;
                            const otherAsins = new Set();
                            for (const sub of parent.querySelectorAll('[data-asin], a[href*="/dp/"]')) {
                                const da = (sub.getAttribute('data-asin') || '').
