"""Návrh 11, etapa 3 (#263): přidávání do zakázky a formuláře z detailu zakázky jsou stránky, ne okna.
Po uložení zpět na detail zakázky s hláškou nahoře; Esc a Zpět vracejí na zakázku."""
import re
from urllib.parse import unquote

from fastapi.testclient import TestClient

from app.main import app
from app.services import cenik, polozky, zakazky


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
    for adresa in (f"/zakazky/{z.id}/cenik?typ=material", f"/zakazky/{z.id}/historie",
                   f"/cenik/import?zakazka_id={z.id}", f"/zakazky/{z.id}/polozky/nova?typ=material",
                   f"/zakazky/{z.id}/cenik?typ=prace", f"/zakazky/{z.id}/polozky/nova?typ=prace",
                   f"/zakazky/{z.id}/upravit"):
        assert f'href="{adresa}"' in detail, adresa


def test_stranka_z_ceniku_rozlozeni(session):
    """Levý sloupec: Zpět na zakázku → Vložit vybrané (N) → Odkud → Výběr → Nový materiál → zkratky."""
    cenik.vytvor(session, {"kod": "NS 1", "nazev": "Filtr TEST", "cena": "100"})
    z = _zakazka(session)
    r = TestClient(app).get(f"/zakazky/{z.id}/cenik", params={"typ": "material"})
    assert r.status_code == 200 and "<html" in r.text and "data-zavrit-okno" not in r.text
    akce = _akce(r.text)
    poradi = [akce.index(t) for t in ("Zpět na zakázku", "Vložit vybrané", ">Odkud<", ">Ceník<", ">Historie vozidla<",
                                      ">Dodací listy LKQ<", ">Výběr<", "Nový materiál", 'class="tlumene poznamka klavesy"')]
    assert poradi == sorted(poradi)
    assert f'href="/zakazky/{z.id}#polozky-material" role="button" class="zpet" data-esc' in akce
    assert 'form="vlozit-vybrane"' in akce and "data-pocet-vybranych" in akce
    assert 'aria-current="page">Ceník</a>' in akce
    # hlava stránky: drobečky, nadpis se zdrojem, vozidlo · zákazník
    assert 'class="drobky"' in r.text and "Přidat materiál" in r.text and 'class="h1-zdroj">z ceníku' in r.text
    assert "1NS1111" in r.text and "Zákazník TEST" in r.text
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
    assert 'class="h1-zdroj">z historie vozidla' in stranka and "data-vyber" in stranka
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
    assert 'class="h1-zdroj">z dodacího listu LKQ' in r.text


def test_nova_polozka_a_uprava_jako_stranka_vraci_na_zakazku(session):
    z = _zakazka(session)
    klient = TestClient(app)
    formular = klient.get(f"/zakazky/{z.id}/polozky/nova", params={"typ": "prace"}).text
    assert "<html" in formular and "data-zavrit-okno" not in formular
    assert re.search(rf'<a href="/zakazky/{z.id}#polozky-prace" class="zpet" role="button" data-esc data-hlidat-zmeny>Zrušit</a>',
                     formular)
    r = klient.post(f"/zakazky/{z.id}/polozky", data={"typ": "prace", "nazev": "Seřízení TEST", "cena": "300",
                                                      "mnozstvi": "1", "jednotka": "úkon"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/zakazky/{z.id}#polozky-prace"
    assert _zprava(r) == "Přidáno: Seřízení TEST (1 úkon)"


def test_vystaveni_dokladu_stranka_vrati_na_zakazku(session):
    z = _zakazka(session)
    polozky.pridej_rucne(session, z.id, {"typ": "prace", "nazev": "Diagnostika", "cena": "500", "mnozstvi": "1"})
    klient = TestClient(app)
    formular = klient.get(f"/zakazky/{z.id}/vystavit", params={"typ": "vyuctovani"}).text
    assert "<html" in formular and f'href="/zakazky/{z.id}" class="zpet" role="button" data-esc' in formular
    r = klient.post(f"/zakazky/{z.id}/vystavit", data={"typ": "vyuctovani", "uhrazeno_ihned": "1"},
                    follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/zakazky/{z.id}"
    assert _zprava(r).startswith("Vystaven doklad ")
    # starší okno dál vede na doklad
    z2 = _zakazka(session, "1NS2222")
    polozky.pridej_rucne(session, z2.id, {"typ": "prace", "nazev": "Diagnostika", "cena": "500", "mnozstvi": "1"})
    r = klient.post(f"/zakazky/{z2.id}/vystavit", data={"typ": "vyuctovani", "uhrazeno_ihned": "1", "okno": "1"})
    assert r.status_code == 204 and r.headers["HX-Redirect"].startswith("/faktury/")


def test_klavesy_stranek_pridat_v_app_js():
    """Obsluha kláves stránek Přidat je v app.js: ↑ ↓, Mezerník, Enter, ←/→, Tab, Esc; staré okno jen v dialogu."""
    js = TestClient(app).get("/static/app.js").text
    for znacka in ('const strankaPridat = () => document.querySelector(".obsah .stranka-pridat")',
                   'e.key === "ArrowDown" || e.key === "ArrowUp"', 'e.key === " " && !vTextu',
                   "function vlozVybrane(", 'document.querySelector(".akce a[data-esc]")',
                   '"Odejít bez uložení změn?"', 'closest?.("#okno-formular .okno-historie")',
                   'closest?.("#okno-formular .okno-cenik")', "RADKY_NAPOVEDY.pridat",
                   # přepnutí katalogu (Tab) zachová označené řádky
                   "const klicVyberuStranky = () => `vyber-stranky:", ".akce .prepinac-katalogu a[href]"):
        assert znacka in js, znacka
