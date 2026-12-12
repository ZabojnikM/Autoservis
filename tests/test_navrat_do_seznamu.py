"""Návrat z detailu do filtrovaného seznamu (#271)."""
import re
from html import unescape
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import faktury, polozky, zakazky
from app.web import sablony, spolecne


def _odkaz_zpet(detail):
    akce = detail.split('<aside class="akce', 1)[1].split("</aside>", 1)[0]
    return unescape(re.search(r'<a href="([^"]+)" role="button" class="zpet[^"]*">', akce)[1])


@pytest.mark.parametrize(("seznam", "razeni"), [
    ("zakazky", "cislo"),
    ("vozidla", "-spz"),
    ("zakaznici", "nazev"),
    ("faktury", "-vystaveno"),
])
def test_navrat_z_detailu_zachova_hledani_razeni_a_filtry(session, seznam, razeni):
    jmeno = "Test Šípek & syn"
    spz = "1AB2222"
    z = zakazky.prijem(session, zakazka={"pozadavek": jmeno}, vozidlo={"spz": spz}, zakaznik={"nazev": jmeno})
    parametry = {"q": jmeno, "razeni": razeni}
    if seznam == "zakazky":
        zakazky.zmen_stav(session, z.id, "zavrena", bez_dokladu=True)
        parametry |= {"stav": "vse", "rok": "vse"}
    if seznam == "vozidla":
        parametry["q"] = spz
    if seznam == "faktury":
        polozky.pridej_rucne(session, z.id, {"typ": "prace", "nazev": "Diagnostika", "cena": "500", "mnozstvi": "1"})
        faktury.vystav(session, z.id, {"typ": "vyuctovani", "odb_nazev": jmeno})
        parametry |= {"rok": "vse", "typ": "vyuctovani"}
    klient = TestClient(app)
    url = f"/{seznam}"
    html = klient.get(url, params=parametry).text
    radek = re.search(r'data-otevrit="([^"]+)" id="(radek-\d+)"[^>]*>\s*<td[^>]*><a href="([^"]+)"', html)
    cil = unescape(radek[1])
    assert cil == unescape(radek[3])
    zpet = _odkaz_zpet(klient.get(cil).text)
    query = parse_qs(urlsplit(zpet).query)
    if seznam == "faktury":
        assert query.pop("filtr") == ["vyuctovani"]  # platí i při jiné volbě v cookie v další kartě
    assert query.pop("vybrat") == [radek[2].removeprefix("radek-")]
    assert query == {k: [v] for k, v in parametry.items()}
    assert urlsplit(zpet).path == url
    klient.cookies.set("doklady", "faktury")
    assert f'id="{radek[2]}"' in klient.get(zpet).text
    detail = urlsplit(cil).path
    assert _odkaz_zpet(klient.get(detail).text) == url
    for spatny_navrat in ("//example.org", "/nastaveni", "https://example.org"):
        assert _odkaz_zpet(klient.get(detail, params={"zpet": spatny_navrat}).text) == url


def test_vozidlo_a_zakazka_zachovaji_cestu_i_zalozku_historie(session):
    z = zakazky.prijem(session, zakazka={"pozadavek": "Test navigace"}, vozidlo={"spz": "1AB2222"}, zakaznik={})
    polozky.pridej_rucne(session, z.id, {"typ": "material", "nazev": "TEST filtr", "cena": "250", "mnozstvi": "1"})
    klient = TestClient(app)
    adresa = f"/zakazky/{z.id}?zpet=/zakazky%3Fstav%3Dvse"
    html = klient.get(adresa).text
    vozidlo = re.search(r'href="(/vozidla/\d+\?zpet=[^"]+)"', html)[1]
    karta = klient.get(unescape(vozidlo)).text
    cesta = urlsplit(_odkaz_zpet(karta))
    assert cesta.path == f"/zakazky/{z.id}"
    assert parse_qs(cesta.query) == {"zpet": ["/zakazky?stav=vse"]}
    assert karta.index("Termíny a historie") < karta.index('class="filtr-stavu"')

    historie = unescape(re.search(r'href="([^"]*zalozka=material)"', karta)[1])
    html = klient.get(historie).text
    detail = unescape(re.search(r'data-otevrit="(/zakazky/\d+\?zpet=[^"]+)"', html)[1])
    navrat = urlsplit(_odkaz_zpet(klient.get(detail).text))
    assert navrat.path == urlsplit(historie).path
    assert parse_qs(navrat.query) == parse_qs(urlsplit(historie).query)


def test_navrat_na_radek_nacteny_v_dalsi_davce(monkeypatch, session):
    monkeypatch.setattr(sablony, "VELIKOST_STRANKY", 2)
    monkeypatch.setattr(spolecne, "VELIKOST_STRANKY", 2)
    for i in range(5):
        zakazky.prijem(session, zakazka={"pozadavek": "Test"}, vozidlo={"spz": f"1AB000{i}"}, zakaznik={})
    klient = TestClient(app)
    query = {"razeni": "cislo", "q": "Test"}
    prvni = klient.get("/zakazky", params=query).text
    dalsi = klient.get("/zakazky", params=query | {"od": "2"}).text
    radek = re.search(r'data-otevrit="([^"]+)" id="(radek-\d+)"', dalsi)
    assert f'id="{radek[2]}"' not in prvni
    zpet = _odkaz_zpet(klient.get(unescape(radek[1])).text)
    assert parse_qs(urlsplit(zpet).query) == {
        "razeni": ["cislo"], "q": ["Test"], "nacteno": ["4"],
        "vybrat": [radek[2].removeprefix("radek-")],
    }
    nacteny = klient.get(zpet).text
    assert f'id="{radek[2]}"' in nacteny and "Zobrazeno 4 z 5" in nacteny
