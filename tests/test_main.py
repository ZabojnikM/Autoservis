import re
from urllib.parse import urljoin, urlsplit

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_zdravi():
    r = client.get("/api/zdravi")
    assert r.status_code == 200
    assert r.json()["stav"] == "ok"


def test_uvod_je_seznam_zakazek():
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/zakazky"
    r = client.get("/")
    assert r.status_code == 200
    assert "Autoservis" in r.text and "<title>Zakázky" in r.text and 'name="stav"' in r.text


def test_seznamy_bez_hlavy_a_filtry_zakazek():
    # Návrh 11, etapa 4 (#264): seznamy nemají hlavu stránky ani nadpis (Martin ji odebral jako zbytečnou),
    # tabulka začíná hned pod menu, počet je ve stavovém řádku
    for url in ["/zakazky", "/vozidla", "/zakaznici", "/cenik", "/prace", "/faktury", "/prijem"]:
        text = client.get(url).text
        assert "str-hlava" not in text and "<h1" not in text and "pocet-seznamu" not in text, url
    assert "<h1" not in client.get("/nastaveni").text
    zakazky = client.get("/zakazky").text
    assert 'class="lista-filtru-seznamu"' in zakazky
    assert 'name="rok"' in zakazky
    assert 'class="lista-filtru-seznamu"' in client.get("/vozidla").text


def test_hledani_je_v_seznamu_misto_horni_listy():
    html = client.get("/zakazky", params={"q": "Test 269"}).text
    header, main = html.split("</header>", 1)
    assert 'action="/hledat"' not in header and 'type="search"' not in header
    assert 'type="search" name="q" value="Test 269"' in main


def test_styly_a_skripty_se_nacitaji_z_autoservisu():
    stranka = client.get("/zakazky")
    html = stranka.text
    zdroje = re.findall(r'<(?:script|link)\b[^>]+(?:src|href)=["\']([^"\']+)', html)
    adresa = str(stranka.url)
    assert zdroje and all(urlsplit(urljoin(adresa, url)).netloc == urlsplit(adresa).netloc for url in zdroje)
    for nazev in ("pico-2.0.6.min.css", "htmx-2.0.4.min.js"):
        cesta = f"/static/vendor/{nazev}"
        assert cesta in html
        odpoved = client.get(cesta)
        assert odpoved.status_code == 200 and odpoved.content
