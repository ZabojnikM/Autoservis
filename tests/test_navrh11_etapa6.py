"""Návrh 11, etapa 6 (#268): formuláře jsou stránky místo oken.
Odkazy a řádky s data-formular otevřou stránku formuláře; parametr `zpet` určí, kam se vrátí Zrušit (Esc)
a u úprav i Uložit. Tlačítko Nová zakázka chybí v detailu otevřené zakázky."""
import re
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.models import StavZakazky
from app.services import cenik, vozidla, zakazky

JS = (Path(__file__).resolve().parents[1] / "app" / "web" / "static" / "app.js").read_text(encoding="utf-8")


def _zakazka(session, spz="1NS6001"):
    return zakazky.prijem(session, zakazka={"pozadavek": "x"}, vozidlo={"spz": spz},
                          zakaznik={"nazev": "Zákazník TEST"})


def _akce(html):
    return html.split('<aside class="akce', 1)[1].split("</aside>", 1)[0]


def _zrusit(html):
    return re.search(r'<a href="([^"]*)" class="zrusit" role="button" data-esc data-hlidat-zmeny>Zrušit</a>', _akce(html)).group(1)


def test_seznamy_a_karty_otviraji_formulare_jako_stranky(session):
    z = _zakazka(session)
    c = TestClient(app)
    p = cenik.vytvor(session, {"nazev": "Díl TEST", "cena": "10"})
    vid, kid = z.vozidlo_id, z.zakaznik_id
    stranky = {
        "/zakazky": ['href="/zakazky/nova" role="button" data-formular data-insert'],
        "/vozidla": ['href="/vozidla/nove" role="button" data-formular data-insert'],
        "/zakaznici": ['href="/zakaznici/novy" role="button" data-formular data-insert'],
        "/cenik": ['href="/cenik/nova" role="button" data-formular data-insert', 'href="/cenik/import" role="button"',
                   f'data-upravit="/cenik/{p.id}/upravit" data-formular'],
        "/prace": ['href="/prace/nova" role="button" data-formular data-insert'],
        f"/vozidla/{vid}": [f'href="/zakazky/nova?vozidlo_id={vid}" role="button" data-formular>Nová zakázka</a>',
                            f'href="/vozidla/{vid}/upravit" role="button" class="secondary" data-formular'],
        f"/zakaznici/{kid}": [f'href="/zakazky/nova?zakaznik_id={kid}" role="button" data-formular>Nová zakázka</a>',
                              f'href="/zakaznici/{kid}/upravit" role="button" class="secondary" data-formular',
                              f'href="/vozidla/nove?zakaznik_id={kid}" role="button" class="secondary outline" data-formular',
                              f'href="/zakazky/nova?vozidlo_id={vid}" class="maly" data-formular>+ zakázka</a>'],
    }
    for adresa, ocekavane in stranky.items():
        html = c.get(adresa).text
        assert "data-okno" not in html, adresa
        for kus in ocekavane:
            assert kus in html, (adresa, kus)
    assert 'data-formular' in c.get("/cenik").text.split('href="/cenik/import"', 1)[1].split(">", 1)[0]


def test_nova_zakazka_chybi_v_detailu_otevrene_zakazky(session):
    z = _zakazka(session)
    detail = f"/zakazky/{z.id}"
    c = TestClient(app)
    assert 'href="/zakazky/nova" role="button" data-formular data-insert' in _akce(c.get("/zakazky").text)
    assert 'href="/zakazky/nova' not in _akce(c.get(detail).text)
    zakazky.zmen_stav(session, z.id, StavZakazky.ZAVRENA, bez_dokladu=True)
    assert 'href="/zakazky/nova" role="button" class="secondary outline" data-formular>Nová zakázka' in _akce(c.get(detail).text)


def test_stare_odkazy_otviraji_uplne_stranky(session):
    z = _zakazka(session)
    zakazka = f"/zakazky/{z.id}"
    adresy = ("/zakazky/nova", f"{zakazka}/upravit", f"{zakazka}/cenik", f"{zakazka}/historie",
              f"{zakazka}/polozky/nova", f"{zakazka}/vystavit", "/vozidla/nove", f"/vozidla/{z.vozidlo_id}/upravit",
              "/zakaznici/novy", f"/zakaznici/{z.zakaznik_id}/upravit", "/cenik/nova", "/prace/nova",
              "/cenik/import", "/pin")
    klient = TestClient(app)
    for adresa in adresy:
        odpoved = klient.get(adresa, params={"okno": "1"})
        assert odpoved.status_code == 200 and "<html" in odpoved.text, adresa
        assert 'id="okno-formular"' not in odpoved.text, adresa


def test_z_vozidla_bez_historie_lze_otevrit_prijem(session):
    v = vozidla.vytvor(session, {"spz": "1NS6002"})
    html = TestClient(app).get(f"/vozidla/{v.id}").text
    assert f'href="/zakazky/nova?vozidlo_id={v.id}" data-formular>Přijmout vozidlo</a>' in html


def test_zrusit_vraci_odkud_formular_otevren(session):
    z = _zakazka(session)
    c = TestClient(app)
    vid, kid = z.vozidlo_id, z.zakaznik_id
    # bez `zpet` výchozí návrat jako dřív
    assert _zrusit(c.get(f"/zakazky/nova?vozidlo_id={vid}").text) == "/zakazky"
    # se `zpet` Zrušit vrátí tam, odkud se formulář otevřel; odeslání si návrat podrží
    for formular, zpet in [(f"/zakazky/nova?vozidlo_id={vid}", f"/vozidla/{vid}"),
                           (f"/zakazky/nova?zakaznik_id={kid}", f"/zakaznici/{kid}"),
                           (f"/vozidla/nove?zakaznik_id={kid}", f"/zakaznici/{kid}"),
                           (f"/vozidla/{vid}/upravit", f"/vozidla/{vid}"),
                           (f"/zakaznici/{kid}/upravit", f"/zakaznici/{kid}"),
                           ("/cenik/nova", "/cenik?q=filtr&razeni=nazev"),
                           ("/prace/nova", "/prace?q=x"),
                           ("/zakazky/nova?spz=1XY9999", "/hledat?q=1XY9999")]:
        sep = "&" if "?" in formular else "?"
        html = c.get(f"{formular}{sep}zpet={zpet.replace('&', '%26').replace('?', '%3F')}").text
        assert _zrusit(html).replace("&amp;", "&") == zpet, formular
        assert re.search(r'<form method="post" action="[^"]*zpet=', html), formular


def test_zpet_jen_uvnitr_aplikace(session):
    c = TestClient(app)
    for zle in ["https://example.com/", "//example.com/x", "/\\example.com", "javascript:alert(1)", ""]:
        html = c.get("/vozidla/nove", params={"zpet": zle}).text
        assert _zrusit(html) == "/vozidla", zle
        assert "example.com" not in _akce(html)


def test_ulozeni_uprav_vrati_zpet(session):
    z = _zakazka(session)
    c = TestClient(app)
    vid, kid = z.vozidlo_id, z.zakaznik_id
    r = c.post(f"/vozidla/{vid}/upravit", params={"zpet": f"/zakaznici/{kid}"},
               data={"spz": "1NS6001", "zakaznik_id": str(kid)}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/zakaznici/{kid}"
    r = c.post(f"/vozidla/{vid}/upravit", data={"spz": "1NS6001", "zakaznik_id": str(kid)}, follow_redirects=False)
    assert r.headers["location"] == f"/vozidla/{vid}"  # bez návratu jako dřív
    r = c.post(f"/zakaznici/{kid}/upravit", params={"zpet": f"/vozidla/{vid}"},
               data={"nazev": "Zákazník TEST"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/vozidla/{vid}"
    # nebezpečný návrat se ignoruje
    r = c.post(f"/zakaznici/{kid}/upravit", params={"zpet": "//example.com"},
               data={"nazev": "Zákazník TEST"}, follow_redirects=False)
    assert r.headers["location"] == f"/zakaznici/{kid}"


def test_uprava_materialu_vrati_do_seznamu_se_zvyraznenim(session):
    p = cenik.vytvor(session, {"nazev": "Řemen TEST", "cena": "100"})
    c = TestClient(app)
    data = {"typ": "material", "nazev": "Řemen TEST", "jednotka": "ks", "sazba_dph": "21", "cena": "100",
            "aktivni": "1"}
    r = c.post(f"/cenik/{p.id}/upravit", params={"zpet": "/cenik?q=remen&razeni=-cena"}, data=data,
               follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/cenik?q=remen&razeni=-cena&zvyraznit={p.id}"
    # návrat jinam než do seznamu: bez zvýraznění
    r = c.post(f"/cenik/{p.id}/upravit", params={"zpet": "/vozidla"}, data=data, follow_redirects=False)
    assert r.headers["location"] == "/vozidla"
    # chyba ve formuláři návrat podrží
    r = c.post(f"/cenik/{p.id}/upravit", params={"zpet": "/cenik?q=remen"}, data=data | {"nazev": ""})
    assert r.status_code == 422 and _zrusit(r.text).replace("&amp;", "&") == "/cenik?q=remen"


def test_smazani_ze_stranky_upravy_vrati_do_seznamu(session):
    c = TestClient(app)
    for typ, seznam in (("material", "/cenik"), ("prace", "/prace")):
        p = cenik.vytvor(session, {"typ": typ, "nazev": f"Smazat TEST {typ}", "cena": "100"})
        # skryté pole `zpet` nese adresu stránky úpravy (ta po smazání neexistuje) -> její vlastní návrat
        pk = p.id
        session.expunge(p)
        upravit = f"{seznam}/{pk}/upravit?zpet=%2F{seznam[1:]}%3Fq%3DTEST"
        r = c.post(f"{seznam}/{pk}/smazat", data={"zpet": upravit}, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == f"{seznam}?q=TEST"
        assert c.get(r.headers["location"]).status_code == 200
    # stránka úpravy bez návratu i cizí adresa -> seznam
    for zpet in ("/cenik/1/upravit", "/vozidla", "//example.com", ""):
        p = cenik.vytvor(session, {"nazev": "Smazat TEST 2", "cena": "1"})
        pk = p.id
        session.expunge(p)
        r = c.post(f"/cenik/{pk}/smazat", data={"zpet": zpet}, follow_redirects=False)
        assert r.headers["location"] == "/cenik"


def test_pin_a_import_lkq_zpet_klavesou_esc():
    c = TestClient(app)
    pin = _akce(c.get("/pin", params={"zpet": "/vozidla"}).text)
    assert '<a href="/vozidla" class="zpet" role="button" data-esc>Zpět</a>' in pin and "Esc = zpět" not in pin
    assert 'href="/zakazky" class="zpet" role="button" data-esc>Zpět' in _akce(c.get("/pin").text)
    assert '<a href="/cenik" class="zpet" role="button" data-esc>Zpět</a>' in _akce(c.get("/cenik/import").text)


def test_app_js_etapa6():
    # odkaz a řádek s data-formular → stránka s návratem; žádné okno
    assert "function sNavratem(url)" in JS and 'closest("a[data-formular]")' in JS
    assert 'tr.hasAttribute("data-formular") ? sNavratem(cil) : cil' in JS
    assert 'odkaz.toggleAttribute("data-formular", tr.dataset.akceFormular === "1")' in JS  # Příjem
    assert "okno-formular" not in JS
    napoveda = JS.split("formularStranka: [", 1)[1].split("],\n  ],", 1)[0]
    for klavesa, text in [("Enter", "další pole"), ("Tab / Shift+Tab", "další a předchozí pole"),
                          ("Ctrl+Enter", "uloží a vrátí zpět"), ("Esc", "zruší a vrátí tam, odkud jste přišli")]:
        assert f'["{klavesa}", "{text}' in napoveda, klavesa
    assert '["Insert", "otevře stránku nového záznamu"]' in JS
    assert 'e.key !== "F1"' in JS and 'ukazNapovedu()' in JS
    assert 'p === "/pin") return RADKY_NAPOVEDY.pin' in JS
    assert 'document.querySelector(".obsah [data-import-do-ceniku]")) return RADKY_NAPOVEDY.importLkq' in JS
