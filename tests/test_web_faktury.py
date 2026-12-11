"""Testy webu – doklady a tisk (rozděleno z test_web.py, #233)."""
import re
from decimal import Decimal

from fastapi.testclient import TestClient
from app.main import app
from app.models import Uhrada
from app.services import faktury
from tests.web_pomucky import client, _prijem, _zakazka_s_polozkou, _je_okno
from tests.web_pomucky import ucet_pro_vyuctovani  # noqa: F401 – fixtury (autouse)


def _doklad_z(r):
    """Adresa právě vystaveného dokladu. Návrh 11 (#263): stránka Vystavit vrací na detail zakázky,
    doklad je tam v levém sloupci (a v seznamu dokladů zakázky)."""
    assert r.status_code == 303, r.text[:300]
    loc = r.headers["location"].split("?")[0]
    if loc.startswith("/faktury/"):
        return loc
    assert re.fullmatch(r"/zakazky/\d+", loc), loc
    return max(re.findall(r'href="(/faktury/\d+)"', client.get(loc).text), key=lambda a: int(a.rsplit("/", 1)[1]))


def test_faktura_cely_tok():
    client.post("/nastaveni", data={"nazev_servisu": "Autoservis Test", "ico": "12345678", "dic": "CZ12345678", "mesto": "Brno",
                                    "cislo_uctu": "19-2000145399/0800", "platce_dph": "1",
                                    "vychozi_dph": "21",
                                    "rada_faktura": "FV{RRRR}", "rada_vyuctovani": "VY{RRRR}"})
    loc = _zakazka_s_polozkou(spz="1FV6060", v_vin="TMBJJ7NE8J0606060")
    detail_zakazky = client.get(loc).text
    akce = detail_zakazky.split('<aside class="akce', 1)[1].split("</aside>", 1)[0]
    tlacitka = re.findall(r'<a [^>]*role="button"[^>]*>([^<]+)</a>', akce)
    assert tlacitka == [
        "Zpět", "Faktura", "Vyúčtování",
        "Z ceníku", "Nový materiál",
        "Z ceníku", "Nová práce", "Upravit zakázku", "Tisk / PDF",
    ]  # #268: V detailu otevřené zakázky není Nová zakázka
    assert 'class="zmena-stavu neni-tisk" role="group" aria-label="Stav zakázky"' in akce
    assert 'data-potvrdit-ano="Zavřít bez dokladu"' in akce
    assert 'class="stav-zakazky-detail"' in detail_zakazky and 'class="stav-zakazky-detail"' not in akce
    formular = client.get(f"{loc}/vystavit?typ=faktura")
    assert formular.status_code == 200 and "Jana Dvořáková" in formular.text

    r = client.post(f"{loc}/vystavit", data={"typ": "faktura", "odb_nazev": "Jana Dvořáková",
                                             "forma_uhrady": "prevod"}, follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == loc  # Návrh 11 (#263): zpět na zakázku
    detail = client.get(_doklad_z(r))
    assert "1\u00a0210,00" in detail.text and "<svg" in detail.text  # QR
    assert "Historie úhrad" not in detail.text and "Neuhrazeno" not in detail.text
    assert "Zapsat úhradu" not in detail.text and "<dt>Splatnost</dt>" in detail.text
    fid = _doklad_z(r).rsplit("/", 1)[1]

    tisk = client.get(f"/faktury/{fid}/tisk").text
    assert "Faktura – daňový doklad" in tisk and "Autoservis Test" in tisk and "CZ6508000000192000145399" in tisk
    # #60: vozidlo po řádcích (SPZ + značka a model / VIN / km), číslo zakázky jen vpravo nahoře
    assert "<dt>Zakázka</dt>" not in tisk and 'class="cislo-zakazky">zakázka 20' in tisk
    assert re.search(r"<dt>Vozidlo</dt><dd>1FV6060 &nbsp;Škoda Fabia</dd>", tisk)
    assert '<dt>VIN</dt><dd class="vin">TMBJJ7NE8J0606060</dd>' in tisk
    assert re.search(r"<dt>Stav tachometru</dt><dd>98\W000 km</dd>", tisk)
    # #59: QR se škáluje přes viewBox (bez pevné šířky), takže se v tisku neořízne
    assert '<svg viewBox="0 0 ' in tisk and '<svg width=' not in tisk

    prehled = TestClient(app).get("/faktury").text  # bez dřívější volby je výchozí Vyúčtování
    assert 'aria-current="true">Vyúčtování' in prehled and f"/faktury/{fid}" not in prehled
    vse = client.get("/faktury", params={"filtr": "vse"}).text
    assert re.search(rf'<td class="hlavni doklad-faktura"><a href="/faktury/{fid}\?zpet=[^"]*">FV', vse)  # faktura fialově (#57)
    zakazka = client.get(loc).text
    assert f'href="{loc}/vystavit?typ=faktura"' not in zakazka and "vyúčtovaná" in zakazka
    assert "data-insert-sekce" not in zakazka and 'role="group" aria-label="Stav zakázky"' not in zakazka

    assert f"/faktury/{fid}" in client.get("/faktury", params={"filtr": "faktury"}).text
    assert f"/faktury/{fid}" not in client.get("/faktury", params={"filtr": "vyuctovani"}).text

    # zakázka s dokladem nejde smazat a doklad je vidět v detailu zakázky
    detail = client.get(loc).text
    assert "Doklady" in detail and f"/faktury/{fid}" in detail and "nejde smazat" in detail
    r = client.post(f"{loc}/smazat", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == loc
    # zákazník s doklady nejde smazat – hláška, ne chyba 500
    zid = re.search(r'href="/zakaznici/(\d+)"', detail).group(1)
    r = client.post(f"/zakaznici/{zid}/smazat", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/zakaznici/{zid}"
    # smazání dokladu (#15) znovu otevře zakázku
    doklad = client.get(f"/faktury/{fid}").text
    assert "Smazat fakturu" in doklad and "úhrady se smažou s ním" not in doklad and "Stornovat" not in doklad
    r = client.post(f"/faktury/{fid}/smazat", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == loc
    assert client.get(f"/faktury/{fid}").status_code == 404
    assert f'href="{loc}/vystavit?typ=faktura"' in client.get(loc).text


def test_vystaveni_chyba_a_prazdna_zakazka():
    loc = _prijem().headers["location"].split("?")[0]
    r = client.post(f"{loc}/vystavit", data={"typ": "faktura", "odb_nazev": "X"})
    assert r.status_code == 422 and "není co fakturovat" in r.text
    loc = _zakazka_s_polozkou()
    r = client.post(f"{loc}/vystavit", data={"typ": "faktura", "odb_nazev": ""})
    assert r.status_code == 422 and "Vyplňte odběratele" in r.text



def test_filtry_a_odebrane_doklady():
    loc = _zakazka_s_polozkou()
    vystaveni = client.get(f"{loc}/vystavit?typ=faktura").text
    assert "Kartou" not in vystaveni and "Převodem" in vystaveni and "Hotově" in vystaveni
    assert "Další doklad" not in client.get(loc).text
    client.post(f"{loc}/vystavit", data={"typ": "vyuctovani", "odb_nazev": "Jana", "forma_uhrady": "hotove",
                                         "uhrazeno_ihned": "1"})
    for filtr in ["vyuctovani", "faktury", "stornovane", "vse", "neuhrazene"]:  # starší odkazy dál fungují
        assert client.get("/faktury", params={"filtr": filtr, "rok": "2026"}).status_code == 200
    # #175: jen tlačítka Vyúčtování / Faktury (bez Všechny), výchozí Vyúčtování; rok se při přepnutí drží
    client.cookies.delete("doklady")  # #183: bez zapamatované volby
    prehled = client.get("/faktury").text
    prepinac = prehled.split('aria-label="Typ dokladu"', 1)[1].split("</nav>", 1)[0]
    assert re.findall(r'filtr=(\w+)', prepinac) == ["vyuctovani", "faktury"] and "Všechny" not in prepinac
    assert re.search(r'class="secondary volba katalog-tlacitko aktivni"\s+aria-current="true">Vyúčtování', prepinac)
    assert "<select name=\"filtr\"" not in prehled
    roky = client.get("/faktury", params={"filtr": "faktury", "rok": "2026", "q": "Jana"}).text
    assert "filtr=vyuctovani&amp;q=Jana&amp;rok=2026" in roky
    assert 'name="typ"' not in prehled and "faktury i vyúčtování" not in prehled
    assert "Neuhrazené" not in prehled and "Po splatnosti</a>" not in prehled
    assert "Export CSV" not in client.get("/faktury").text
    assert client.get("/faktury/export.csv").status_code in (404, 422)
    assert client.get("/dodaci-listy/fakturovat").status_code == 404


def test_polozka_a_vystaveni_v_okne():
    loc = _zakazka_s_polozkou()
    pid = re.search(r"/polozky/(\d+)/upravit", client.get(loc).text).group(1)
    _je_okno(client.get(f"/polozky/{pid}/upravit", params={"okno": "1"}), f"/polozky/{pid}/upravit")
    r = client.post(f"/polozky/{pid}/upravit", data={"typ": "prace", "nazev": "Diagnostika", "mnozstvi": "2",
                                                     "cena": "1000", "okno": "1"})
    assert r.status_code == 204 and r.headers["HX-Refresh"] == "true"

    _je_okno(client.get(f"{loc}/vystavit", params={"typ": "vyuctovani", "okno": "1"}), f"{loc}/vystavit")
    r = client.post(f"{loc}/vystavit", data={"typ": "faktura", "odb_nazev": "", "okno": "1"})
    assert r.status_code == 200 and 'class="chyba"' in r.text and "<html" not in r.text
    r = client.post(f"{loc}/vystavit", data={"typ": "vyuctovani", "forma_uhrady": "hotove", "okno": "1"})
    assert r.status_code == 204 and r.headers["HX-Redirect"].startswith("/faktury/")
    # vyúčtovaná zakázka: položky už nejdou měnit (žádné akce řádků ani přidávání)
    detail = client.get(loc).text
    assert "data-odebrat=" not in detail and f"{loc}/cenik" not in detail
    # zakázka už má doklad → okno vystavení rovnou přejde na doklad
    r = client.get(f"{loc}/vystavit", params={"okno": "1"}, follow_redirects=False)
    assert r.status_code == 204 and r.headers["HX-Redirect"].startswith("/faktury/")


def test_material_pred_praci_v_tisku_a_dokladu():
    loc = _zakazka_s_polozkou()  # práce Diagnostika
    client.post(f"{loc}/polozky", data={"typ": "material", "nazev": "Olejový filtr", "mnozstvi": "1", "cena": "300"})
    tisk = client.get(f"{loc}/tisk").text
    assert tisk.index("Olejový filtr") < tisk.index("Diagnostika")
    assert tisk.index("<dt>Materiál</dt>") < tisk.index("<dt>Práce</dt>")
    r = client.post(f"{loc}/vystavit", data={"typ": "vyuctovani", "odb_nazev": "Jana", "forma_uhrady": "hotove"},
                    follow_redirects=False)
    doklad = _doklad_z(r)
    for adresa in (doklad, f"{doklad}/tisk"):
        text = client.get(adresa).text
        assert text.index("Olejový filtr") < text.index("Diagnostika"), adresa
        assert text.index("<dt>Materiál</dt>") < text.index("<dt>Práce</dt>"), adresa


# ---------------------------------------------------------------- #55: vystavení bez přepínače, vyúčtování

def test_vyuctovani_bez_evidence_uhrad_zachova_qr(session):
    client.post("/nastaveni", data={"nazev_servisu": "Autoservis Test", "ico": "12345678", "dic": "CZ12345678", "mesto": "Brno",
                                    "cislo_uctu": "19-2000145399/0800", "ucet_vyuctovani": "", "platce_dph": "1",
                                    "zaokrouhlit_hotovost": "1", "vychozi_dph": "21",
                                    "rada_faktura": "FV{RRRR}", "rada_vyuctovani": "VY{RRRR}"})
    loc = _zakazka_s_polozkou()
    faktura = client.get(f"{loc}/vystavit?typ=faktura").text
    assert 'type="radio" name="typ"' not in faktura and 'name="typ" value="faktura"' in faktura
    assert 'name="forma_uhrady"' in faktura
    # #256: bez účtu pro vyúčtování formulář na účet neupozorňuje a tlačítko Vystavit není zakázané
    formular = client.get(f"{loc}/vystavit?typ=vyuctovani").text
    assert "Vystavit vyúčtování" in formular and 'type="radio" name="typ"' not in formular
    assert 'name="forma_uhrady"' not in formular and "QR platbu" not in formular
    assert "nejde vystavit" not in formular and "Nejdřív doplňte" not in formular
    r = client.post("/nastaveni", data={"ucet_vyuctovani": "nesmysl", "platce_dph": "1", "zaokrouhlit_hotovost": "1",
                                        "rada_faktura": "FV{RRRR}", "rada_vyuctovani": "VY{RRRR}"})
    assert r.status_code == 422 and "Účet pro QR platbu" in r.text
    client.post("/nastaveni", data={"ucet_vyuctovani": "2001234567/2010", "platce_dph": "1", "zaokrouhlit_hotovost": "1",
                                    "rada_faktura": "FV{RRRR}", "rada_vyuctovani": "VY{RRRR}"})
    formular = client.get(f"{loc}/vystavit?typ=vyuctovani").text
    assert 'name="uhrazeno_ihned"' not in formular

    # Při vystavení se už úhrada nezapisuje.
    r = client.post(f"{loc}/vystavit", data={"typ": "vyuctovani", "odb_nazev": "Jana Dvořáková"}, follow_redirects=False)
    assert r.status_code == 303
    doklad = _doklad_z(r)
    detail = client.get(doklad).text
    zaznam = faktury.ziskej(session, int(doklad.rsplit("/", 1)[1]))
    assert not zaznam.uhrady
    assert "Historie úhrad" not in detail
    assert "Neuhrazeno" not in detail and f'action="{doklad}/uhrazeno"' not in detail
    assert "Způsob platby" not in detail
    assert "Zapsat úhradu" not in detail
    assert f'href="{doklad}/tisk?tisk=1" target="_blank"' in detail
    assert 'class="secondary outline tlacitko-tisk">Tisk / PDF</a>' in detail
    seznam = client.get("/faktury", params={"filtr": "vyuctovani"}).text
    assert doklad in seznam and ">Celkem" in seznam
    assert "Zbývá" not in seznam and "Neuhrazeno" not in seznam and "Uhrazeno</span>" not in seznam

    # tisk: QR z účtu pro vyúčtování na celou částku, bez formy a stavu úhrady
    tisk = client.get(f"{doklad}/tisk").text
    assert "CZ4720100000002001234567" in tisk and "2001234567/2010" in tisk and "<svg" in tisk
    assert "19-2000145399/0800" not in tisk and "CZ6508000000192000145399" not in tisk
    assert "Způsob platby" not in tisk and "neplaťte" not in tisk and "Hotově" not in tisk


def test_vyuctovani_bez_uctu_vystavi_bez_qr():
    """#256: bez účtu pro QR platbu se vyúčtování vystaví – v detailu ani tisku není QR ani účet pro faktury."""
    client.post("/nastaveni", data={"nazev_servisu": "Autoservis Test", "ico": "12345678", "dic": "CZ12345678", "mesto": "Brno",
                                    "cislo_uctu": "19-2000145399/0800", "ucet_vyuctovani": "", "platce_dph": "1",
                                    "zaokrouhlit_hotovost": "1", "vychozi_dph": "21",
                                    "rada_faktura": "FV{RRRR}", "rada_vyuctovani": "VY{RRRR}"})
    loc = _zakazka_s_polozkou()
    r = client.post(f"{loc}/vystavit", data={"typ": "vyuctovani", "odb_nazev": "Jana Dvořáková", "uhrazeno_ihned": "1"},
                    follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == loc  # Návrh 11 (#263): zpět na zakázku
    doklad = _doklad_z(r)
    for adresa in (doklad, f"{doklad}/tisk"):
        text = client.get(adresa).text
        assert "Vyúčtování" in text, adresa
        assert "QR platba" not in text and 'class="qr"' not in text, adresa
        assert "19-2000145399/0800" not in text and "CZ6508000000192000145399" not in text, adresa


def test_faktura_hotove_tisk_bez_qr():
    client.post("/nastaveni", data={"nazev_servisu": "Autoservis Test", "ico": "12345678", "dic": "CZ12345678", "mesto": "Brno",
                                    "cislo_uctu": "19-2000145399/0800", "platce_dph": "1", "vychozi_dph": "21",
                                    "rada_faktura": "FV{RRRR}", "rada_vyuctovani": "VY{RRRR}"})
    loc = _zakazka_s_polozkou()
    r = client.post(f"{loc}/vystavit", data={"typ": "faktura", "odb_nazev": "Jana Dvořáková", "forma_uhrady": "hotove"},
                    follow_redirects=False)
    tisk = client.get(f"{_doklad_z(r)}/tisk").text
    assert "Hotově" in tisk and "<svg" not in tisk


def test_splatnost_jen_u_faktury():
    """#58: vyúčtování nemá splatnost v okně vystavení, detailu ani tisku; faktura ano."""
    client.post("/nastaveni", data={"nazev_servisu": "Autoservis Test", "ico": "12345678", "dic": "CZ12345678", "mesto": "Brno",
                                    "cislo_uctu": "19-2000145399/0800", "ucet_vyuctovani": "2001234567/2010",
                                    "platce_dph": "1", "rada_faktura": "FV{RRRR}", "rada_vyuctovani": "VY{RRRR}"})
    loc = _zakazka_s_polozkou()
    assert 'name="datum_splatnosti"' not in client.get(f"{loc}/vystavit?typ=vyuctovani").text
    assert 'name="datum_splatnosti"' in client.get(f"{loc}/vystavit?typ=faktura").text
    r = client.post(f"{loc}/vystavit", data={"typ": "vyuctovani", "uhrazeno_ihned": "1"}, follow_redirects=False)
    doklad = _doklad_z(r)
    assert "<dt>Splatnost</dt>" not in client.get(doklad).text
    assert "splatnosti" not in client.get(f"{doklad}/tisk").text
    client.post(f"{doklad}/smazat")
    r = client.post(f"{loc}/vystavit", data={"typ": "faktura", "odb_nazev": "Jana", "forma_uhrady": "prevod"},
                    follow_redirects=False)
    doklad = _doklad_z(r)
    assert "<dt>Splatnost</dt>" in client.get(doklad).text
    assert "Datum splatnosti" in client.get(f"{doklad}/tisk").text


def test_cislo_dokladu_predpona_v_jednom_poli():
    """#106: předpona řady je uvnitř rámečku pole s pořadovým číslem."""
    css = client.get("/static/app.css").text
    assert ".cislo-dokladu-pole { display: inline-flex;" in css and "border: 0 !important" in css


def test_tisk_dokladu_sloupce_kod_a_s_dph_bez_poznamky_importu():
    """#127: kód ve vlastním sloupci, u položky cena s DPH; poznámka importu se netiskne, vlastní ano."""
    client.post("/nastaveni", data={"nazev_servisu": "Autoservis Test", "ico": "12345678", "dic": "CZ12345678", "mesto": "Brno",
                                    "cislo_uctu": "19-2000145399/0800", "platce_dph": "1", "vychozi_dph": "21",
                                    "rada_faktura": "FV{RRRR}", "rada_vyuctovani": "VY{RRRR}"})
    loc = _prijem().headers["location"].split("?")[0]
    client.post(f"{loc}/polozky", data={"typ": "material", "kod": "OPT FAF10128", "nazev": "Vzduchový filtr",
                                        "mnozstvi": "4.5", "cena": "350"})
    r = client.post(f"{loc}/vystavit", data={"typ": "faktura", "odb_nazev": "Jana", "forma_uhrady": "prevod",
                                             "poznamka": "Importováno ze starého systému\nDěkujeme za návštěvu."},
                    follow_redirects=False)
    doklad = _doklad_z(r)
    tisk = client.get(f"{doklad}/tisk").text
    assert "<th>Kód</th>" in tisk and '<td class="kod-polozky">OPT FAF10128</td>' in tisk and "(kód" not in tisk
    assert '<th class="cislo">S DPH</th>' in tisk
    cisla = re.sub(r"[\s\u00a0\u202f]|&nbsp;", "", tisk)
    assert "1575,00" in cisla and "1905,75" in cisla  # 4,5 × 350 = 1 575,00 bez DPH, s 21 % DPH 1 905,75
    assert "Importováno ze starého systému" not in tisk and "Děkujeme za návštěvu." in tisk
    assert "Importováno ze starého systému" in client.get(doklad).text  # detail poznámku ukazuje dál


def test_tisk_dokladu_neplatce_bez_sloupce_s_dph():
    client.post("/nastaveni", data={"nazev_servisu": "Autoservis Test", "mesto": "Brno", "platce_dph": "0",
                                    "rada_faktura": "FV{RRRR}", "rada_vyuctovani": "VY{RRRR}"})
    loc = _zakazka_s_polozkou()
    r = client.post(f"{loc}/vystavit", data={"typ": "vyuctovani", "uhrazeno_ihned": "1"}, follow_redirects=False)
    tisk = client.get(f"{_doklad_z(r)}/tisk").text
    assert "<th>Kód</th>" in tisk and "S DPH</th>" not in tisk


def test_tisk_bez_evidence_a_dotazu(session):
    loc = _zakazka_s_polozkou(spz="1TI1670")
    doklad = _doklad_z(client.post(f"{loc}/vystavit", data={"typ": "vyuctovani"}, follow_redirects=False))
    zaznam = faktury.ziskej(session, int(doklad.rsplit("/", 1)[1]))
    zaznam.vytisteno = True  # dřívější stav se v rozhraní nezobrazuje
    session.commit()
    seznam = client.get("/faktury", params={"filtr": "vyuctovani", "rok": "vse"}).text
    detail = client.get(doklad).text
    assert doklad in seznam and "<th>Tisk</th>" not in seznam
    for html in (seznam, detail):
        assert "Vytištěno" not in html and "Nevytištěno" not in html
        assert "Označit jako vytištěné" not in html and "Zrušit označení tisku" not in html
    assert f'href="{doklad}/tisk?tisk=1"' in detail and f'href="{doklad}/pdf"' in detail
    tisk = client.get(f"{doklad}/tisk", params={"tisk": "1"}).text
    assert "Vytiskl se" not in tisk and "/vytisteno" not in tisk
    assert 'window.addEventListener("afterprint", () => window.close()' in tisk and "window.print()" in tisk
    assert client.post(f"{doklad}/vytisteno", data={"vytisteno": "0"}).status_code == 404
    session.refresh(zaznam)
    assert zaznam.vytisteno


def test_tisk_dokladu_mensi_pismo_polozek():
    """#177: položky na tištěném dokladu 8 pt, zakázkový list beze změny."""
    loc = _zakazka_s_polozkou(spz="1PI1770")
    r = client.post(f"{loc}/vystavit", data={"typ": "vyuctovani", "uhrazeno_ihned": "1"}, follow_redirects=False)
    tisk = client.get(f"{_doklad_z(r)}/tisk").text
    assert "table.polozky td { font-size: 8pt;" in tisk
    # #179: číselné sloupce na šířku obsahu, Kód pevně 38 mm – zbytek pro Položku
    assert "table.polozky th.cislo, table.polozky td.cislo { width: 1%; }" in tisk and "width: 38mm" in tisk
    assert "table.polozky td { font-size: 8pt;" not in client.get(f"{loc}/tisk").text


def test_drivejsi_uhrady_nejsou_videt_a_nelze_je_menit(session):
    loc = _zakazka_s_polozkou(spz="1NP1810")
    doklad = _doklad_z(client.post(f"{loc}/vystavit", data={"typ": "vyuctovani"}, follow_redirects=False))
    zaznam = faktury.ziskej(session, int(doklad.rsplit("/", 1)[1]))
    uhrada = Uhrada(faktura_id=zaznam.id, castka=Decimal("10"), poznamka="Starý zápis platby")
    session.add(uhrada)
    session.commit()
    for url in (doklad, f"{doklad}/tisk", loc, f"/zakaznici/{zaznam.zakaznik_id}"):
        odpoved = client.get(url)
        assert odpoved.status_code == 200 and "Starý zápis platby" not in odpoved.text
        assert "Historie úhrad" not in odpoved.text and "úhrady se smažou s ním" not in odpoved.text
    assert client.get(f"{doklad}/uhrady/nova").status_code == 404
    assert client.post(f"{doklad}/uhrady", data={"castka": "1"}).status_code == 404
    assert client.post(f"{doklad}/uhrazeno", data={"uhrazeno": "0"}).status_code == 404
    assert client.post(f"/uhrady/{uhrada.id}/smazat").status_code == 404
    session.refresh(zaznam)
    assert zaznam.uhrady == [uhrada] and uhrada.zruseno is None


def test_prehled_faktur_pamatuje_typ_dokladu():
    """#183: přehled Faktury z menu ukáže naposledy zvolené Vyúčtování / Faktury."""
    c = TestClient(app)
    assert 'aria-current="true">Vyúčtování' in c.get("/faktury").text  # výchozí
    c.get("/faktury", params={"filtr": "faktury"})
    assert 'aria-current="true">Faktury' in c.get("/faktury").text
    c.get("/faktury", params={"filtr": "vyuctovani"})
    assert 'aria-current="true">Vyúčtování' in c.get("/faktury").text
    c.cookies.set("doklady", "nesmysl")
    assert 'aria-current="true">Vyúčtování' in c.get("/faktury").text
