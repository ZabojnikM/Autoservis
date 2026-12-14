"""Návrh 11, etapa 3 (#263): přidávání do zakázky a formuláře z detailu zakázky jsou stránky, ne okna.
Po uložení se zobrazí hláška nahoře; Esc a Zpět vracejí na zakázku.
Etapa 4 (#264): seznamy mají vlevo hlavní akci, filtry a klávesy (bez hlavy nad tabulkou);
detaily „Zpět na …“ nahoře.
Etapa 5 (#265): nápověda kláves podle tlačítek, tmavý režim a seznamy na obrazovce 1366×768."""
import re
from pathlib import Path
from urllib.parse import unquote

from fastapi.testclient import TestClient
from tinycss2 import parse_blocks_contents, parse_stylesheet, serialize

from app.main import app
from app.services import cenik, nastaveni, polozky, vozidla, zakazky


def _zakazka(session, spz="1NS1111"):
    return zakazky.prijem(session, zakazka={"pozadavek": "x"}, vozidlo={"spz": spz},
                          zakaznik={"nazev": "Zákazník TEST"})


def _zprava(r):
    return unquote(r.cookies.get("zprava", "")).strip('"')


def _akce(html):
    return html.split('<aside class="akce', 1)[1].split("</aside>", 1)[0]


def test_detail_zakazky_bez_oken(session):
    """Odkazy na přidávání, úpravy řádků, Upravit zakázku a vystavení dokladu otevírají stránku."""
    z = _zakazka(session)
    polozky.pridej_rucne(session, z.id, {"typ": "prace", "nazev": "Diagnostika", "cena": "500", "mnozstvi": "1"})
    detail = TestClient(app).get(f"/zakazky/{z.id}").text
    assert "data-okno" not in detail
    for adresa in (f"/zakazky/{z.id}/cenik?typ=material", f"/zakazky/{z.id}/cenik?typ=prace",
                   f"/zakazky/{z.id}/upravit?zpet=/zakazky/{z.id}"):
        assert f'href="{adresa}"' in _akce(detail), adresa
    for typ, popisek in (("material", "Nový materiál"), ("prace", "Nová práce")):
        novy = f"/zakazky/{z.id}/polozky/nova?typ={typ}"
        assert novy not in _akce(detail) and popisek not in _akce(detail)
        vyber = TestClient(app).get(f"/zakazky/{z.id}/cenik", params={"typ": typ}).text
        assert f'href="{novy}"' in _akce(vyber) and popisek in _akce(vyber)
    # #267: historie vozidla a dodací listy LKQ jsou jen v přepínači Odkud na stránce přidání materiálu
    for adresa in (f"/zakazky/{z.id}/historie", f"/cenik/import?zakazka_id={z.id}"):
        assert f'href="{adresa}"' not in detail, adresa


def test_detail_zakazky_skupina_uzavrit(session):
    z = _zakazka(session)
    klient = TestClient(app)
    bez_polozek = _akce(klient.get(f"/zakazky/{z.id}").text)
    assert ">Uzavřít zakázku<" in bez_polozek and ">Bez dokladu<" in bez_polozek
    assert ">Faktura<" not in bez_polozek and ">Vyúčtování<" not in bez_polozek

    polozky.pridej_rucne(session, z.id, {"typ": "prace", "nazev": "Diagnostika", "cena": "500", "mnozstvi": "1"})
    akce = _akce(klient.get(f"/zakazky/{z.id}").text)
    zpet = akce.index('href="/zakazky" role="button" class="zpet">Zpět</a>')
    nadpis = akce.index(">Uzavřít zakázku<")
    faktura = akce.index(f'href="/zakazky/{z.id}/vystavit?typ=faktura" role="button" class="secondary">Faktura</a>')
    vyuctovani = akce.index(f'href="/zakazky/{z.id}/vystavit?typ=vyuctovani" role="button" class="secondary">Vyúčtování</a>')
    material = akce.index(">Materiál<")
    prace = akce.index(">Práce<")
    zakazka = akce.index(">Zakázka<")
    upravit = akce.index(">Upravit zakázku<")
    tisk = akce.index(">Tisk<")
    bez_dokladu = akce.index(">Bez dokladu<")
    polozky_nadpis = akce.index(">Položky<")
    assert zpet < zakazka < upravit < tisk < polozky_nadpis < material < prace < nadpis < faktura < vyuctovani < bez_dokladu


def test_stranka_z_ceniku_rozlozeni(session):
    """Levý sloupec: Zpět na zakázku → Vložit vybrané (N) → Odkud → Výběr → Nový materiál."""
    cenik.vytvor(session, {"kod": "NS 1", "nazev": "Filtr TEST", "cena": "100"})
    z = _zakazka(session)
    r = TestClient(app).get(f"/zakazky/{z.id}/cenik", params={"typ": "material"})
    assert r.status_code == 200 and "<html" in r.text and "data-zavrit-okno" not in r.text
    akce = _akce(r.text)
    poradi = [akce.index(t) for t in ("Zpět na zakázku", "Vložit vybrané", ">Odkud<", ">Ceník<", ">Historie vozidla<",
                                      ">Dodací listy LKQ<", "Nový materiál")]
    assert poradi == sorted(poradi)
    assert "<kbd>" not in akce
    assert f'href="/zakazky/{z.id}#polozky-material" role="button" class="zpet" data-esc' in akce
    assert 'form="vlozit-vybrane"' in akce and "data-pocet-vybranych" in akce and "data-soucet-vybranych" in akce
    assert "data-oznacit-vse" not in akce and "data-oznacit-tabulku" in r.text
    assert 'aria-current="page">Ceník</a>' in akce
    assert '<h1 class="jen-pro-ctecky">Přidat materiál z ceníku</h1>' in r.text
    assert 'class="str-hlava"' not in r.text and 'class="drobky"' not in r.text
    # výsledky se zaškrtávátky, bez formuláře v řádku
    assert re.search(r'<tr data-vyber [^>]*data-cena="100', r.text)
    assert 'name="vybrano"' in r.text and "radek-pridat" not in r.text
    # práce: bez skupiny Odkud, tlačítko Nová práce
    prace = _akce(TestClient(app).get(f"/zakazky/{z.id}/cenik", params={"typ": "prace"}).text)
    assert ">Odkud<" not in prace and "Nová práce" in prace and "Zpět na zakázku" in prace
    assert f'href="/zakazky/{z.id}#polozky-prace"' in prace


def test_stranka_z_ceniku_vlozi_vybrane_a_vrati_na_zakazku(session):
    a = cenik.vytvor(session, {"kod": "NS 2", "nazev": "Svíčka TEST", "cena": "80", "jednotka": "ks"})
    b = cenik.vytvor(session, {"kod": "NS 3", "nazev": "Kabel TEST", "cena": "40", "jednotka": "ks"})
    z = _zakazka(session)
    klient = TestClient(app)
    r = klient.post(f"/zakazky/{z.id}/polozky/vlozit",
                    data={"typ_okna": "material", "q": "", "vybrano": [str(a.id)], f"mnozstvi_{a.id}": "4"},
                    follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/zakazky/{z.id}#polozky-material"
    assert _zprava(r) == "Přidáno: Svíčka TEST (4 ks)"
    r = klient.post(f"/zakazky/{z.id}/polozky/vlozit",
                    data={"typ_okna": "material", "vybrano": [str(a.id), str(b.id)]}, follow_redirects=False)
    assert r.status_code == 303 and _zprava(r) == "Přidáno položek: 2."
    session.refresh(z)
    assert sorted((p.kod, p.mnozstvi) for p in z.polozky) == [("NS 2", 1), ("NS 2", 4), ("NS 3", 1)]


def test_stranka_z_ceniku_chyba_zachova_vyber(session):
    a = cenik.vytvor(session, {"kod": "NS 4", "nazev": "Těsnění TEST", "cena": "20"})
    z = _zakazka(session)
    klient = TestClient(app)
    r = klient.post(f"/zakazky/{z.id}/polozky/vlozit", data={"typ_okna": "material", "q": "NS 4"})
    assert r.status_code == 422 and "Označte aspoň jeden řádek" in r.text and "<html" in r.text
    r = klient.post(f"/zakazky/{z.id}/polozky/vlozit",
                    data={"typ_okna": "material", "q": "NS 4", "vybrano": [str(a.id)], f"mnozstvi_{a.id}": "abc"})
    assert r.status_code == 422 and 'class="chyba"' in r.text
    # označený řádek i napsané množství zůstanou
    assert re.search(rf'name="vybrano" value="{a.id}"[^>]*checked', r.text)
    assert f'name="mnozstvi_{a.id}"' in r.text and 'value="abc"' in r.text
    session.refresh(z)
    assert not z.polozky


def test_stranka_z_historie_vlozi_a_vrati_na_zakazku(session):
    dil = cenik.vytvor(session, {"kod": "NS 5", "nazev": "Olejový filtr TEST", "cena": "150", "jednotka": "ks"})
    stara = _zakazka(session, "1NS5555")
    r_dil = polozky.pridej_z_ceniku(session, stara.id, dil.id, "1")
    nova = _zakazka(session, "1NS5555")
    klient = TestClient(app)
    stranka = klient.get(f"/zakazky/{nova.id}/historie").text
    akce = _akce(stranka)
    assert "Zpět na zakázku" in akce and 'form="vlozit-historii"' in akce
    assert 'aria-current="page">Historie vozidla</a>' in akce and "data-zavrit-okno" not in stranka
    assert '<h1 class="jen-pro-ctecky">Přidat materiál z historie vozidla</h1>' in stranka
    assert 'class="str-hlava"' not in stranka and "data-vyber" in stranka
    r = klient.post(f"/zakazky/{nova.id}/historie/vlozit", data={}, follow_redirects=False)
    assert r.status_code == 422 and "Označte aspoň jeden řádek" in r.text
    r = klient.post(f"/zakazky/{nova.id}/historie/vlozit",
                    data={"vybrano": [str(r_dil.id)], f"mnozstvi_{r_dil.id}": "2"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/zakazky/{nova.id}#polozky-material"
    assert _zprava(r) == "Přidáno: Olejový filtr TEST (2 ks)"


def test_stranka_lkq_ma_rozlozeni_pridat(session):
    z = _zakazka(session)
    r = TestClient(app).get("/cenik/import", params={"zakazka_id": z.id})
    akce = _akce(r.text)
    assert "Zpět na zakázku" in akce and 'aria-current="page">Dodací listy LKQ</a>' in akce
    assert ">Dodací listy<" in akce and "Vybrat soubor" in akce and "Nový materiál" in akce
    assert '<h1 class="jen-pro-ctecky">Přidat materiál z dodacího listu LKQ</h1>' in r.text
    assert 'class="str-hlava"' not in r.text


def test_nova_polozka_a_uprava_jako_stranka_vraci_na_zakazku(session):
    z = _zakazka(session)
    klient = TestClient(app)
    formular = klient.get(f"/zakazky/{z.id}/polozky/nova", params={"typ": "prace"}).text
    assert "<html" in formular and "data-zavrit-okno" not in formular
    assert re.search(rf'<a href="/zakazky/{z.id}#polozky-prace" class="zrusit" role="button" data-esc data-hlidat-zmeny>Zrušit</a>',
                     formular)
    r = klient.post(f"/zakazky/{z.id}/polozky", data={"typ": "prace", "nazev": "Seřízení TEST", "cena": "300",
                                                      "mnozstvi": "1", "jednotka": "úkon"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/zakazky/{z.id}#polozky-prace"
    assert _zprava(r) == "Přidáno: Seřízení TEST (1 úkon)"


def test_vystaveni_dokladu_stranka_otevre_vyuctovani(session):
    z = _zakazka(session)
    polozky.pridej_rucne(session, z.id, {"typ": "prace", "nazev": "Diagnostika", "cena": "500", "mnozstvi": "1"})
    klient = TestClient(app)
    formular = klient.get(f"/zakazky/{z.id}/vystavit", params={"typ": "vyuctovani"}).text
    assert "<html" in formular and f'href="/zakazky/{z.id}" class="zrusit" role="button" data-esc data-hlidat-zmeny>Zrušit</a>' in formular
    r = klient.post(f"/zakazky/{z.id}/vystavit", data={"typ": "vyuctovani", "uhrazeno_ihned": "1"},
                    follow_redirects=False)
    assert r.status_code == 303 and re.fullmatch(r"/faktury/\d+", r.headers["location"])
    doklad = klient.get(r.headers["location"]).text
    assert "<h1>Vyúčtování " in doklad and "/zakazky/" in doklad
    assert _zprava(r).startswith("Vystaven doklad ")


def test_klavesy_stranek_pridat_v_app_js():
    """Obsluha kláves stránek Přidat je v app.js: ↑ ↓, Mezerník, Enter, ←/→, Tab, Esc."""
    js = TestClient(app).get("/static/app.js").text
    for znacka in ('const strankaPridat = () => document.querySelector(".obsah .stranka-pridat")',
                   'e.key === "ArrowDown" || e.key === "ArrowUp"', 'e.key === " " && !vTextu',
                   "function vlozVybrane(", 'document.querySelector(".akce a[data-esc]")',
                   '"Odejít bez uložení změn?"', "RADKY_NAPOVEDY.pridat",
                   # přepnutí katalogu (Tab) zachová označené řádky
                   "autoservis-rozpracovany-vyber", ".akce .prepinac-katalogu a[href]"):
        assert znacka in js, znacka


# ---- body z porovnání s předlohou (Design Critic): LKQ, MJ u prací, Zaměnitelný díl, hlava formulářů

def _lkq_polozky(session):
    from datetime import datetime
    from app.models import LkqDodaciList, LkqPolozka
    from app.services import nastaveni
    nastaveni.uloz(session, {"lkq_klic": "testovaci-klic", "lkq_tajemstvi": "testovaci-tajemstvi",
                             "lkq_zakaznik": "1234", "lkq_pobocka": "77"})
    session.add(LkqDodaciList(cislo="9000000263", cas=datetime(2026, 12, 9, 8, 0)))
    a = LkqPolozka(cislo_listu="9000000263", poradi=0, kod="NS LKQ 1", nazev="Brzdový kotouč TEST",
                   mnozstvi=2, nakup=905, moc=1340, sazba_dph=21)
    b = LkqPolozka(cislo_listu="9000000263", poradi=1, kod="NS LKQ 2", nazev="Olejový filtr TEST",
                   mnozstvi=1, nakup=121, moc=None, sazba_dph=21)
    session.add_all([a, b])
    session.commit()
    return a, b


def test_stranka_lkq_sloupce_jako_predloha_a_mnozstvi_z_listu(session):
    """Kód, Název, Dodací list, Stav, Nákup, Cena bez / s DPH, Množství; množství předvyplněné z listu
    a upravitelné, řádek nese prodejní cenu pro součet ve spodní liště."""
    a, b = _lkq_polozky(session)
    z = _zakazka(session)
    r = TestClient(app).get("/cenik/import", params={"zakazka_id": z.id})
    hlavicka = r.text.split("<thead>", 1)[1].split("</thead>", 1)[0]
    sloupce = re.findall(r"<th[^>]*>([^<]*)</th>", hlavicka)
    assert "data-oznacit-tabulku" in hlavicka
    assert sloupce == ["Kód", "Název", "Dodací list", "Stav", "Nákup bez DPH", "Cena bez DPH", "Cena s DPH",
                       "Množství"]
    assert re.search(rf'<tr data-vyber data-kod="NS LKQ 1" data-cena="1340', r.text)
    assert f'name="mnozstvi_{a.id}" value="2"' in r.text and re.search(r"1.621,40", r.text)
    assert f'name="mnozstvi_{b.id}" value="1"' in r.text
    # spodní lišta: počet a součet bez DPH, nápověda o množství z listu
    assert "data-soucet-vybranych" in r.text and "Množství je předvyplněné z dodacího listu." in r.text


def test_stranka_lkq_vlozi_upravene_mnozstvi(session):
    a, b = _lkq_polozky(session)
    z = _zakazka(session)
    r = TestClient(app).post("/cenik/import/lkq", data={"zakazka_id": z.id, "lkq_vybrano": [str(a.id), str(b.id)],
                                                        f"mnozstvi_{a.id}": "1", f"mnozstvi_{b.id}": ""},
                             follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/zakazky/{z.id}#polozky-material"
    session.refresh(z)
    # upravené množství přednost, prázdné = z dodacího listu
    assert sorted((p.kod, p.mnozstvi) for p in z.polozky) == [("NS LKQ 1", 1), ("NS LKQ 2", 1)]


def test_stranka_lkq_soubor_vlozi_upravene_mnozstvi(session):
    import html
    from tests.test_import_lkq import CSV
    z = _zakazka(session)
    klient = TestClient(app)
    nahled = klient.post("/cenik/import/nahled", data={"zakazka_id": z.id},
                         files={"soubor": ("list.csv", CSV.encode())}).text
    assert 'name="mnozstvi_1" value="2"' in nahled and "data-soucet-vybranych" in nahled
    data = re.search(r'name="data_listu" value="([^"]+)"', nahled).group(1)
    r = klient.post("/cenik/import", data={"zakazka_id": z.id, "data_listu": html.unescape(data),
                                           "vybrano": ["1"], "mnozstvi_1": "3"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/zakazky/{z.id}#polozky-material"
    session.refresh(z)
    assert [(p.kod, p.mnozstvi) for p in z.polozky] == [("OPT FAF10128", 3)]


def test_stranka_cenik_prace_ma_mj_a_material_zamenitelny_dil(session):
    cenik.vytvor(session, {"kod": "NSP 1", "nazev": "Seřízení TEST", "cena": "800", "typ": "prace", "jednotka": "hod"})
    cenik.vytvor(session, {"kod": "NS 6", "nazev": "Filtr bez náhrady TEST", "cena": "90"})
    z = _zakazka(session)
    klient = TestClient(app)
    prace = klient.get(f"/zakazky/{z.id}/cenik", params={"typ": "prace"}).text
    hlavicka = re.findall(r"<th[^>]*>([^<]*)</th>", prace.split("<thead>", 1)[1].split("</thead>", 1)[0])
    assert hlavicka[0:4] == ["Kód", "Název", "MJ", "Cena bez DPH"]
    assert '<td class="tlumene">hod</td>' in prace and "/ hod" not in prace
    # materiál: sloupec Zaměnitelný díl na stránce vždy (i když ho žádný díl nemá), v okně jen s vyplněným
    material = klient.get(f"/zakazky/{z.id}/cenik", params={"typ": "material"}).text
    assert "<th>Zaměnitelný díl</th>" in material and "<th>MJ</th>" not in material


def test_formulare_u_zakazky_bez_viditelne_hlavicky(session):
    z = _zakazka(session, "1NS7777")
    polozky.pridej_rucne(session, z.id, {"typ": "prace", "nazev": "Diagnostika", "cena": "500", "mnozstvi": "1"})
    dil = cenik.vytvor(session, {"kod": "NS 7", "nazev": "Žárovka TEST", "cena": "50"})
    r_dil = polozky.pridej_z_ceniku(session, z.id, dil.id, "1")
    rucni = [p for p in z.polozky if p.nazev == "Diagnostika"][0]
    klient = TestClient(app)
    for adresa, nadpis in ((f"/zakazky/{z.id}/polozky/nova?typ=material", "Nový materiál"),
                           (f"/zakazky/{z.id}/polozky/nova?typ=prace", "Nová práce"),
                           (f"/polozky/{rucni.id}/upravit", "Upravit práci – ruční položka"),
                           (f"/polozky/{r_dil.id}/upravit", "Upravit materiál"),
                           (f"/zakazky/{z.id}/upravit", "Upravit zakázku"),
                           (f"/zakazky/{z.id}/vystavit?typ=faktura", "Vystavit fakturu")):
        html = klient.get(adresa).text
        assert 'class="str-hlava"' not in html and 'class="drobky"' not in html, adresa
        assert f'<h1 class="jen-pro-ctecky">{nadpis}</h1>' in html, adresa
    doklad = klient.get(f"/zakazky/{z.id}/vystavit", params={"typ": "faktura"}).text
    assert 'class="panel prehled-vystaveni"' in doklad
    assert "data-prehled-dokladu" in doklad and "data-prehled-vozidla" in doklad and "<dt>Celkem</dt>" in doklad
    assert doklad.index('class="panel prehled-vystaveni"') < doklad.index("<legend>Doklad</legend>")
    # v okně dál starý nadpis
    assert "str-hlava" not in klient.get(f"/zakazky/{z.id}/upravit").text


# --- Etapa 4 (#264) ---

def test_seznamy_levy_sloupec_akce_a_filtry(session):
    """Vlevo je hlavní akce a filtry. Vyhledávání je nad tabulkou."""
    _zakazka(session, "1NS3333")
    klient = TestClient(app)
    for adresa, nova in (("/zakazky", "/zakazky/nova"),
                         ("/vozidla", "/vozidla/nove"),
                         ("/zakaznici", "/zakaznici/novy"),
                         ("/prace", "/prace/nova"),
                         ("/cenik", "/cenik/nova")):
        html = klient.get(adresa).text
        akce = _akce(html)
        assert f'href="{nova}"' in akce and "data-insert" in akce, adresa
        assert "<kbd>" not in akce and 'id="tlacitko-napoveda"' in html, adresa
        obsah = html.split('<main class="obsah">', 1)[1].split("</main>", 1)[0]
        assert 'name="q"' not in akce and 'name="q"' in obsah and "str-hlava" not in obsah, adresa
        assert "↑↓ výběr · Enter otevřít" not in html, adresa  # stará nápověda ve stavovém řádku
    zak = _akce(klient.get("/zakazky").text)  # výchozí jsou otevřené
    assert zak.index("data-insert") < zak.index("Zobrazit") < zak.index(">Všechny<") < zak.index('name="rok"')
    assert 'form="filtr-zakazek"' in zak and re.search(r'class="secondary volba katalog-tlacitko aktivni"[^>]*>Otevřené', zak)
    assert 'name="neaktivni" value="1" form="filtr-praci"' in _akce(klient.get("/prace").text)
    cen = _akce(klient.get("/cenik").text)
    assert "Katalog" in cen and 'name="neaktivni" value="1" form="filtr-materialu"' in cen
    fak = _akce(klient.get("/faktury").text)
    assert "Doklady" in fak and 'form="filtr-dokladu">' in fak and 'name="rok"' in fak and "data-insert" not in fak


def test_seznamy_pocet_jen_ve_stavovem_radku(session):
    """Hlavu nad tabulkou Martin odebral; počet záznamů zůstává ve stavovém řádku pod tabulkou."""
    vozidla.vytvor(session, {"spz": "1NS4444"})
    html = TestClient(app).get("/vozidla").text
    obsah = html.split('<main class="obsah">', 1)[1].split("</main>", 1)[0]
    assert obsah.lstrip().startswith('<div class="lista-filtru-seznamu">')  # hned hledání, žádná hlava
    assert "<span>Zobrazeno 1 z 1" in obsah


def test_prace_ma_odkaz_na_upravu_primo_v_nazvu(session):
    prace = cenik.vytvor(session, {"kod": "NSP 2", "nazev": "Kontrola TEST", "cena": "800", "typ": "prace"})
    klient = TestClient(app)
    seznam = klient.get("/prace", params={"q": "Kontrola"}).text
    assert f'href="/prace/{prace.id}/upravit" data-formular>Kontrola TEST</a>' in seznam


def test_detaily_maji_zpet_nahore_bez_prehledu_klaves(session):
    v = vozidla.vytvor(session, {"spz": "1NS5555"})
    akce = _akce(TestClient(app).get(f"/vozidla/{v.id}").text)
    assert akce.lstrip().startswith('neni-tisk" aria-label="Akce"><a href="/vozidla" role="button" class="zpet">')
    assert "Zpět na vozidla" in akce and "<kbd>" not in akce
    sablony = Path("app/web/templates")
    for soubor, kam in (("zakaznik_detail.html", "zákazníky"), ("faktura_detail.html", "faktury"),
                        ("prijem_detail.html", "příjem")):
        text = (sablony / soubor).read_text(encoding="utf-8")
        assert f"Zpět na {kam}'" in text and "<kbd>" not in text, soubor


def test_statistiky_hledani_sprava_maji_hlavu(session):
    nastaveni.uloz(session, {"statistiky": "1", "sprava_dat": "1"})
    klient = TestClient(app)
    stat = klient.get("/statistiky").text
    assert 'name="rok"' in _akce(stat) and '<div class="str-hlava">' in stat and "Částky bez DPH" in stat
    hledat = klient.get("/hledat", params={"q": "1NS"}).text
    assert '<div class="str-hlava">' in hledat and "Zpět</a>" in _akce(hledat)
    assert '<div class="str-hlava">' in klient.get("/sprava-dat").text


def test_formular_a_prijem_bez_prehledu_klaves_vlevo(session):
    z = _zakazka(session)
    klient = TestClient(app)
    for adresa in ("/prijem", f"/zakazky/{z.id}/polozky/nova?typ=material"):
        html = klient.get(adresa).text
        assert "<kbd>" not in _akce(html)
        assert 'id="tlacitko-napoveda"' in html


def test_app_js_etapa4():
    js = Path("app/web/static/app.js").read_text(encoding="utf-8")
    assert js.count(".akce [data-insert]") >= 3  # Insert, Ctrl+N i otevření hledají akci vlevo
    assert "function obnovAkciPrijmu" in js and ".obsah table.klik-vybere" in js
    assert "(zakazky|vozidla|zakaznici|faktury)" in js and "prijem" in js


def _radky_napovedy(js, klic):
    return js.split("const RADKY_NAPOVEDY = {", 1)[1].split(f"  {klic}: [", 1)[1].split("  ],", 1)[0]


def test_napoveda_klaves_odpovida_tlacitkum():
    """#265: Insert na zakázce otevře stránku Přidat z ceníku; Esc na zakázce a kartě nemluví o okně."""
    js = Path("app/web/static/app.js").read_text(encoding="utf-8")
    zakazka = _radky_napovedy(js, "zakazka")
    assert '["Insert", "otevře stránku Přidat z ceníku pro oddíl vybraného řádku' in zakazka
    assert '["Esc", "zpět na seznam zakázek (tlačítko Zpět vlevo nahoře); z pole nejdřív vyskočí"]' in zakazka
    assert '["Esc", "zpět na seznam (tlačítko Zpět vlevo nahoře); z pole nejdřív vyskočí"]' in _radky_napovedy(js, "karta")
    for klic in ("zakazka", "karta", "pridat", "formularStranka"):
        assert "okno" not in _radky_napovedy(js, klic), klic
    assert '["Esc", "zpět na zakázku"]' in _radky_napovedy(js, "pridat")
    assert '["Esc", "zruší a vrátí tam, odkud jste přišli; při změnách se zeptá"]' in _radky_napovedy(js, "formularStranka")


def test_seznam_zakazek_vozidlo_a_zakaznik_zkracene_s_bublinou(session):
    """#265: na užší obrazovce se vozidlo a zákazník zkrátí; celý text zůstane v bublině."""
    _zakazka(session, "1NS5555")
    html = TestClient(app).get("/zakazky").text
    assert re.search(r'<td class="sl-vozidlo" title="1NS5555[^"]*">', html)
    assert '<td class="sl-zakaznik" title="Zákazník TEST">Zákazník TEST</td>' in html


def test_css_etapa5_tmavy_rezim_a_mensi_obrazovky():
    css = Path("app/web/static/app.css").read_text(encoding="utf-8")
    etapa = css.split("Návrh 11, etapa 5 (#265)", 1)[1]
    assert ".qr .tlumene { color: #4b5563; }" in etapa  # popisek na bílém poli QR čitelný i v tmavém režimu
    uzke = etapa.split("@media screen and (max-width: 1500px) {", 1)[1]
    assert "table.prijem-seznam) thead th" in uzke and "table.prijem-seznam td.stav-prijmu { white-space: normal; }" in uzke
    for pravidlo in ("thead th {\n    white-space: normal; }", "td.sl-stk { white-space: normal; }",
                     "td.sl-vozidlo { max-width: 16rem;", "td.sl-zakaznik { max-width: 10rem;"):
        assert pravidlo in uzke, pravidlo


def test_ledovec_ma_svetlou_a_tmavou_paletu_jen_pro_obrazovku():
    css = Path("app/web/static/app.css").read_text(encoding="utf-8")
    palety = {}
    for pravidlo in parse_stylesheet(css, skip_comments=True, skip_whitespace=True):
        if pravidlo.content is None or "--v-horni:" not in serialize(pravidlo.content):
            continue
        assert pravidlo.type == "at-rule" and pravidlo.lower_at_keyword == "media"
        assert serialize(pravidlo.prelude).strip() == "screen"
        for blok in parse_blocks_contents(pravidlo.content, skip_comments=True, skip_whitespace=True):
            if blok.type != "qualified-rule":
                continue
            hodnoty = {
                d.name: serialize(d.value).strip()
                for d in parse_blocks_contents(blok.content, skip_comments=True, skip_whitespace=True)
                if d.type == "declaration"
            }
            if "--v-horni" in hodnoty:
                palety[serialize(blok.prelude).strip()] = (
                    hodnoty["--plocha"], hodnoty["--v-horni"], hodnoty["--hlavni-akce"],
                    hodnoty["--pico-font-family"],
                )
    pismo = '"Segoe UI", system-ui, "Liberation Sans", sans-serif'
    assert palety == {
        ':root[data-theme="light"]': ("#dcebf0", "#daeef6", "#0d687a", pismo),
        ':root[data-theme="light"][data-vzhled="dark"]': ("#101d29", "#142c3d", "#82dcea", pismo),
    }
