"""Běžné ovládání po dokončení návrhů z #271."""
import re

from fastapi.testclient import TestClient

from app.main import app
from app.services import cenik, zakazky, zakaznici


def test_nastaveni_ma_ctyri_sekce_a_windows_instalator():
    klient = TestClient(app)
    html = klient.get("/nastaveni").text
    for sekce in ("servis-doklady", "propojeni", "zalohy-aktualizace", "sprava-zabezpeceni"):
        assert f'href="#{sekce}"' in html and f'id="{sekce}"' in html
    assert 'id="zastupce"' in html and 'action="/nastaveni/zastupce"' in html
    assert re.search(r'<input[^>]*form="formular-nastaveni"[^>]*name="nazev_servisu"', html)
    assert 'hx-get="/nastaveni/zalohy"' in html and 'hx-get="/nastaveni/aktualizace"' in html
    assert 'action="/katalogy"' in html and 'action="/nastaveni/pin"' in html


def test_formular_zakazky_ukazuje_vsechny_udaje_bez_rozbalovani(session):
    z = zakazky.prijem(session, zakazka={"pozadavek": "Test"}, vozidlo={"spz": "1AB2200"},
                       zakaznik={"nazev": "Test Novák"})
    klient = TestClient(app)
    chyba = klient.post("/zakazky/nova", data={"spz": "1AB2299", "v_rok_vyroby": "xxx", "tachometr": "xxx"})
    assert chyba.status_code == 422
    for odpoved in (klient.get("/zakazky/nova"), klient.get(f"/zakazky/{z.id}/upravit"), chyba):
        formular = odpoved.text.split('id="formular-prijmu"', 1)[1].split("</form>", 1)[0]
        assert "<details" not in formular
        for pole in ("v_rok_vyroby", "v_termin_stk", "k_ulice", "k_dic", "pozadavek", "poznamka"):
            assert f'name="{pole}"' in formular

    aktualni = klient.get("/zakazky/nova/vozidlo", params={"spz": "1AB2200"}).text
    assert "<details" not in aktualni and 'name="v_rok_vyroby"' in aktualni
    assert "Pokračovat v otevřené zakázce" in aktualni
    zakaznik = klient.get("/zakazky/nova/zakaznik", params={"vybrat_id": z.zakaznik_id}).text
    assert "<details" not in zakaznik and 'name="k_dic"' in zakaznik


def test_hledani_na_vlastni_strance_a_jedna_akce_pridat_vozidlo(session):
    k = zakaznici.vytvor(session, {"nazev": "Test Novák"})
    klient = TestClient(app)
    hledani = klient.get("/hledat", params={"q": "Test Novák"}).text
    assert '<form method="get" action="/hledat"' in hledani
    assert 'type="search" name="q" value="Test Novák"' in hledani
    assert f'href="/zakaznici/{k.id}"' in hledani
    detail = klient.get(f"/zakaznici/{k.id}").text
    assert detail.count(">Přidat vozidlo</a>") == 1
    assert "Žádná vozidla." in detail


def test_volitelne_sloupce_a_aktualni_katalog(session):
    zakazky.prijem(session, zakazka={"pozadavek": "Test"}, vozidlo={"spz": "1AB2300"}, zakaznik={})
    cenik.vytvor(session, {"typ": "material", "kod": "TEST", "nazev": "Test díl", "cena": "50"})
    cenik.vytvor(session, {"typ": "prace", "kod": "TEST-P", "nazev": "Test práce", "cena": "90"})
    klient = TestClient(app)
    for url in ("vozidla", "cenik", "prace"):
        html = klient.get(f"/{url}").text
        assert f'data-volba-sloupcu="{url}"' in html and "volitelny-sloupec" in html
    assert 'class="aktualni-katalog"' in klient.get("/cenik").text
