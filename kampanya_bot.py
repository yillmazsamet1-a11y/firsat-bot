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
            print(f"URL: {hedef_url} | Title: {sayfa_basligi} | /dp/ link: {dp_link_sayisi}")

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
                                const da = (sub.getAttribute('data-asin') || '').trim().toUpperCase();
                                if (/^[A-Z0-9]{10}$/.test(da) && da !== asin) otherAsins.add(da);
                                const sh = sub.getAttribute('href') || '';
                                const sm = sh.match(/\/dp\/([A-Z0-9]{10})/i);
                                if (sm && sm[1].toUpperCase() !== asin) otherAsins.add(sm[1].toUpperCase());
                            }
                            if (otherAsins.size > 0) break;
                            card = parent;
                        }

                        const text = card ? (card.innerText || '') : (el.innerText || '');
                        const lines = text.split('\n').map(x => x.trim()).filter(Boolean);

                        const imgs = card ? Array.from(card.querySelectorAll('img')) : Array.from(el.querySelectorAll('img'));
                        let img = '';
                        let imgAlt = '';
                        for (const im of imgs) {
                            const cand = im.getAttribute('data-old-hires')
                                || im.getAttribute('data-src')
                                || im.getAttribute('srcset')
                                || im.getAttribute('src')
                                || '';
                            if (cand && !cand.startsWith('data:image')) {
                                img = cand;
                                imgAlt = (im.getAttribute('alt') || '').trim();
                                break;
                            }
                        }
                        if (img) stats.hasImg++;

                        const isBadLine = (l) =>
                            !l ||
                            l.length < 10 ||
                            /^%?\s*\d{1,2}\s*(?:%\s*)?indirim$/i.test(l) ||
                            /TL|₺|%\s*\d|günün en düşük|önceki fiyat|kalan süre|sepete ekle|fırsatı\b/i.test(l);

                        let rawTitle = (linkEl && linkEl.getAttribute('aria-label') ? linkEl.getAttribute('aria-label') : '').trim();
                        if (isBadLine(rawTitle)) rawTitle = '';
                        if (!rawTitle && !isBadLine(imgAlt)) {
                            rawTitle = imgAlt;
                        }
                        if (!rawTitle) {
                            rawTitle = lines.find(l => !isBadLine(l)) || '';
                        }
                        if (rawTitle) stats.hasTitle++;

                        let priceMatches = text.match(/(\d{1,3}(?:\.\d{3})*,\d{2}|\d+,\d{2}|\d{1,3}(?:\.\d{3})*)\s*(?:TL|₺)?/g) || [];
                        priceMatches = priceMatches.filter(p => {
                            const num = p.replace(/[^\d,]/g, '').replace(',', '.');
                            const val = parseFloat(num);
                            return !Number.isNaN(val) && val >= 50 && val <= 500000;
                        });
                        if (priceMatches.length > 0) stats.hasPrice++;
                        else if (rawTitle && stats.sampleMissingPrice.length < 3) {
                            stats.sampleMissingPrice.push({ asin, title: rawTitle.slice(0, 40), lines: lines.slice(0, 5) });
                        }

                        const discMatch = text.match(/%\s*(\d{1,2})\b/);

                        if (rawTitle && priceMatches.length > 0) {
                            out.push({
                                asin,
                                rawTitle,
                                img,
                                prices: priceMatches.slice(0, 4),
                                discount: discMatch ? parseInt(discMatch[1], 10) : null
                            });
                        }
                        if (out.length >= maxItems) break;
                    }
                    return { out, stats };
                }""",
                120,
            )

            ham_liste = (eval_sonuc or {}).get("out") or []
            print("DOM Stats:", json.dumps((eval_sonuc or {}).get("stats") or {}, ensure_ascii=False))
            if ham_liste:
                break

        b.close()

    sonuc = []
    gorulen_anahtarlar = set()
    elenen = {"baslik": 0, "fiyat": 0, "mukerrer": 0, "indirim": 0, "gorsel": 0}

    for item in ham_liste or []:
        title = baslik_temizle(item.get("rawTitle") or "")
        if not title:
            elenen["baslik"] += 1
            continue

        fiyat_sayilari = []
        for pm in item.get("prices") or []:
            v = fiyat_sayiya_cevir(pm)
            if v is not None and v not in fiyat_sayilari:
                fiyat_sayilari.append(v)
        if not fiyat_sayilari:
            elenen["fiyat"] += 1
            continue

        satis = fiyat_sayilari[0]
        if satis < MIN_FIYAT:
            elenen["fiyat"] += 1
            continue

        anahtar = anahtar_uret(title, satis)
        if not anahtar or anahtar in gorulen_anahtarlar:
            elenen["mukerrer"] += 1
            continue

        buyukler = [x for x in fiyat_sayilari[1:] if x > satis]
        eski = min(buyukler) if buyukler else None
        ind = item.get("discount")
        if ind is None and eski and eski > satis:
            ind = round(((eski - satis) / eski) * 100)

        if (ind or 0) < MIN_INDIRIM:
            elenen["indirim"] += 1
            continue

        img = gorsel_url_temizle(item.get("img") or "")
        if GORSEL_ZORUNLU and not img:
            elenen["gorsel"] += 1
            continue

        gorulen_anahtarlar.add(anahtar)
        link = f"https://www.amazon.com.tr/dp/{item['asin']}?tag={TAG}"
        fiyat_satiri = tr_para(satis)
        ek = [f"%{ind} indirim"]
        if eski:
            ek.append(f"(Eski: {tr_para(eski)})")
        fiyat_satiri = f"{fiyat_satiri} — {' '.join(ek)}"

        mesaj = "\n\n".join(
            [
                title,
                fiyat_satiri,
                link,
                "#tanitim #reklam #işbirliği",
            ]
        )

        sonuc.append(
            {
                "asin": item["asin"],
                "title": title,
                "img": img,
                "satis": satis,
                "eski": eski,
                "ind": ind or 0,
                "link": link,
                "mesaj": mesaj,
            }
        )

    print("Filtre Elenenler:", elenen, "| Geçen aday:", len(sonuc))
    sonuc.sort(key=lambda x: x.get("ind") or 0, reverse=True)
    return sonuc[:limit]
