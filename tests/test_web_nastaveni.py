"""Testy webu – nastavení a horní lišta (rozděleno z test_web.py, #233)."""
import re

import pytest
from tests.web_pomucky import client
from tests.web_pomucky import ucet_pro_vyuctovani  # noqa: F401 – fixtury (autouse)


def test_nastaveni_ulozeni():
    r = client.post("/nastaveni", data={"vychozi_dph": "12", "mena": "Kč"}, follow_redirects=True)
    assert "Nastavení uloženo" in r.text
    assert not re.search(r'name="platce_dph" value="1"\s+checked', r.text)  # nezaškrtnuto → neplátce
    assert 'name="vychozi_dph" value="12"' in r.text
    assert "normohodin" not in r.text


@pytest.mark.parametrize(("sekce", "adresa", "uklada"), [
    ("servis-doklady", "/nastaveni", True),
    ("propojeni", "/nastaveni?sekce=propojeni", True),
    ("zalohy-aktualizace", "/nastaveni?sekce=zalohy-aktualizace", False),
    ("sprava-zabezpeceni", "/nastaveni?sekce=sprava-zabezpeceni", True),
])
def test_nastaveni_zobrazuje_jednu_sekci_a_menu_v_levem_sloupci(sekce, adresa, uklada):
    r = client.get(adresa)
    assert r.status_code == 200
    assert re.findall(r'<section class="sekce-nastaveni" id="([^"]+)"', r.text) == [sekce]
    akce = r.text.split('<aside class="akce neni-tisk"', 1)[1].split("</aside>", 1)[0]
    menu = akce.split('aria-label="Sekce nastavení">', 1)[1].split("</nav>", 1)[0]
    assert menu.count("href=") == 4
    assert re.findall(r'<a href="([^"]+)"[^>]+aria-current="page"', menu) == [adresa]
    assert ('form="formular-nastaveni"' in akce) == uklada
    assert ('id="formular-nastaveni"' in r.text) == uklada


def test_ulozeni_nastaveni_se_vrati_do_sekce_a_zachova_ostatni_volby():
    servis = "/nastaveni?sekce=servis-doklady"
    propojeni = "/nastaveni?sekce=propojeni"
    sprava = "/nastaveni?sekce=sprava-zabezpeceni"
    assert client.post(servis, data={"platce_dph": "1", "zaokrouhlit_hotovost": "1"},
                       follow_redirects=False).headers["location"] == "/nastaveni?ulozeno=1"
    r = client.post(sprava, data={"sprava_dat": "1", "statistiky": "1"}, follow_redirects=True)
    assert str(r.url).endswith(f'{sprava}&ulozeno=1') and "Nastavení uloženo" in r.text
    r = client.post(propojeni, data={"lkq_zakaznik": "1234"}, follow_redirects=True)
    assert str(r.url).endswith(f'{propojeni}&ulozeno=1') and 'name="lkq_zakaznik" value="1234"' in r.text
    client.post(servis, data={"platce_dph": "1"})
    sprava_html = client.get(sprava).text
    for pole in ("sprava_dat", "statistiky"):
        assert re.search(fr'name="{pole}" value="1"\s+checked', sprava_html)
    servis_html = client.get("/nastaveni").text
    assert re.search(r'name="platce_dph" value="1"\s+checked', servis_html)
    assert not re.search(r'name="zaokrouhlit_hotovost" value="1"\s+checked', servis_html)


def test_neplatne_nastaveni_zobrazi_stejnou_obrazovku():
    r = client.post("/nastaveni?sekce=servis-doklady", data={"splatnost_dni": "500"})
    assert r.status_code == 422 and "Splatnost musí být" in r.text
    assert 'class="sekce-nastaveni" id="servis-doklady"' in r.text


def test_horni_lista_nazev_firmy_a_logo():
    """Jedna horní lišta: menu vlevo, uprostřed název firmy (z Nastavení), vpravo hledání a ozubené kolo."""
    stranka = client.get("/zakazky").text
    assert 'class="horni-lista jedna-lista"' in stranka and 'aria-label="Nastavení"' in stranka
    assert "<span>Autoservis</span>" in stranka  # nic nevyplněno → výchozí
    client.post("/nastaveni", data={"nazev_servisu": "Servis Novák", "rada_faktura": "FV{RRRR}",
                                    "rada_vyuctovani": "VY{RRRR}"})
    assert "<span>Servis Novák</span>" in client.get("/zakazky").text
    png = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                        "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")
    r = client.post("/nastaveni", data={"nazev_v_liste": "Autoservis Novák", "rada_faktura": "FV{RRRR}",
                                        "rada_vyuctovani": "VY{RRRR}"},
                    files={"logo_soubor": ("logo.png", png, "image/png")}, follow_redirects=False)
    assert r.status_code == 303
    stranka = client.get("/zakazky").text
    assert "<span>Autoservis Novák</span>" in stranka and 'src="data:image/png;base64,' in stranka
    r = client.post("/nastaveni", data={"rada_faktura": "FV{RRRR}", "rada_vyuctovani": "VY{RRRR}"},
                    files={"logo_soubor": ("x.txt", b"text", "text/plain")})
    assert r.status_code == 422 and "Logo musí být obrázek" in r.text
    client.post("/nastaveni", data={"smazat_logo": "1", "rada_faktura": "FV{RRRR}", "rada_vyuctovani": "VY{RRRR}"})
    assert "data:image/png" not in client.get("/zakazky").text


def test_nastaveni_platce_dph_u_dic():
    """#52: zaškrtávátko Plátce DPH je hned u DIČ s nápovědou."""
    text = client.get("/nastaveni").text
    dic, platce, dph = text.index('name="dic"'), text.index('name="platce_dph"'), text.index("<legend>Ceny a DPH")
    assert dic < platce < dph and "DIČ je povinné jen pro plátce DPH" in text


def test_nastaveni_instalator_zastupce():
    """#71: v Nastavení jde stáhnout .bat s vyplněnou adresou serveru a skriptem zástupce."""
    from app.services import zastupce
    stranka = client.get("/nastaveni?sekce=sprava-zabezpeceni").text
    assert 'action="/nastaveni/zastupce"' in stranka and "Windows 10 nebo 11" in stranka
    r = client.get("/nastaveni/zastupce", params={"adresa": "server:8000/"})
    assert r.status_code == 200 and zastupce.NAZEV_SOUBORU in r.headers["content-disposition"]
    obsah = r.content.decode("utf-8")
    assert obsah.startswith("@echo off\r\n") and "-Adresa 'http://server:8000'" in obsah
    assert "\r\n#SKRIPT-AUTOSERVIS\r\n" in obsah and "CreateShortcut" in obsah and "﻿" not in obsah
    assert "--disable-print-preview" in obsah
    kandidati = obsah.split("$kandidati = @(", 1)[1].split("\r\n)", 1)[0]
    assert [radek.split("\\")[-1].rstrip('",') for radek in kandidati.splitlines() if radek.strip()] == [
        "chrome.exe", "chrome.exe", "chrome.exe", "msedge.exe", "msedge.exe",
    ]
    # nebezpečné znaky v adrese (cmd / PowerShell) se odmítnou
    r = client.get("/nastaveni/zastupce", params={"adresa": "http://x'; calc; '"}, follow_redirects=False)
    assert r.status_code == 303
