"""API LKQ (#246): dodací listy a aktuální ceny – síť se v testech nevolá, `_otevri` je nahrazené
smyšleným LKQ se smyšlenými čísly zákazníka, listů a cen."""
import html
import json
import re
import urllib.error
from decimal import Decimal

import pytest

from app.services import import_lkq, lkq_api, nastaveni
from tests.web_pomucky import _prijem, client

PRISTUP = {"lkq_klic": "testovaci-klic", "lkq_tajemstvi": "testovaci-tajemstvi",
           "lkq_zakaznik": "1234", "lkq_pobocka": "77"}

LISTY = [{"number": "9000000001", "createDate": "2026-12-04T10:39:23Z", "currency": "CZK",
          "totalAmount": 2000.5, "totalAmountInclVat": 2420.61},
         {"number": "9000000002", "createDate": "2026-12-06T23:30:00Z", "currency": "CZK",
          "totalAmount": 100, "totalAmountInclVat": 121}]
DETAIL = {"number": "9000000001", "createDate": "2026-12-04T10:39:23Z", "lines": [
    # ceny v řádku jsou za celý řádek (2 ks), ne za kus
    {"productId": {"type": "ISAK", "id": "UFI 25.011.00"}, "quantity": 2, "netPrice": 262.68, "grossPrice": 317.84,
     "description": "Olejový  filtr UFI"},
    {"productId": {"type": "ISAK", "id": ""}, "quantity": 1, "netPrice": 230, "grossPrice": 278.3,
     "description": "Olověná přirážka"},
    {"productId": {"type": "ISAK", "id": "TST 1"}, "quantity": 1, "netPrice": 100, "grossPrice": 121,
     "description": "Testovací díl bez MOC"}]}
DETAIL_2 = {"number": "9000000002", "lines": [
    {"productId": {"type": "ISAK", "id": "TST 2"}, "quantity": 1, "netPrice": 100, "grossPrice": 121, "description": "Druhý díl"},
    {"productId": {"type": "ISAK", "id": "TST 9"}, "quantity": -1, "netPrice": -50, "grossPrice": -60.5, "description": "Vráceno"}]}
PRODUKTY = {"UFI 25.011.00": {"productId": {"type": "ISAK", "id": "UFI 25.011.00"},
                              "prices": [{"type": "Net", "value": 131.34}, {"type": "Gross", "value": 158.92},
                                         {"type": "NetRetail", "value": 199}],
                              "stocks": [{"warehouseId": "77", "quantity": 2}, {"warehouseId": "12", "quantity": 30}],
                              "totalStock": 32},
            "TST 1": {"productId": {"type": "ISAK", "id": "TST 1"}, "prices": [{"type": "Net", "value": 100}],
                      "stocks": [], "totalStock": 0}}


class FalesneLkq:
    """Odpovídá jako LKQ a pamatuje si dotazy (bez tajných údajů v testovaných výstupech)."""

    def __init__(self):
        self.dotazy, self.tokeny, self.odmitnout_token = [], 0, False

    def __call__(self, pozadavek):
        url = pozadavek.full_url
        if url == lkq_api.TOKEN_URL:
            self.tokeny += 1
            if self.odmitnout_token:
                raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)
            return json.dumps({"access_token": f"token-{self.tokeny}", "expires_in": 3599}).encode()
        telo = json.loads(pozadavek.data)
        self.dotazy.append((url.removeprefix(lkq_api.API_URL), telo, pozadavek.get_header("Authorization")))
        cesta = url.removeprefix(lkq_api.API_URL)
        if cesta == "/delivery-notes":
            data = LISTY[telo["offset"]:telo["offset"] + telo["limit"]]
            return json.dumps({"response": {"total": len(LISTY), "data": data}, "metadata": {"errors": []}}).encode()
        if cesta == "/delivery-notes/9000000001":
            return json.dumps({"response": DETAIL, "metadata": {"errors": []}}).encode()
        if cesta == "/delivery-notes/9000000002":  # vrácené zboží: záporné množství se nenabízí
            return json.dumps({"response": DETAIL_2, "metadata": {"errors": []}}).encode()
        if cesta == "/products":
            data = [PRODUKTY[i["id"]] for i in telo["ids"] if i["id"] in PRODUKTY]
            return json.dumps({"response": {"data": data}, "metadata": {"errors": []}}).encode()
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)


@pytest.fixture
def lkq(monkeypatch):
    falesne = FalesneLkq()
    monkeypatch.setattr(lkq_api, "_otevri", falesne)
    lkq_api._tokeny.clear()
    yield falesne
    lkq_api._tokeny.clear()


@pytest.fixture
def napojeno(session):
    nastaveni.uloz(session, dict(PRISTUP))


def _pristup():
    return lkq_api.Pristup("k", "t", "1234", "77")


def test_dotazy_nesou_zakaznika_pobocku_a_token_se_pouzije_znovu(lkq):
    listy = lkq_api.dodaci_listy(_pristup())
    lkq_api.ceny(_pristup(), ["UFI 25.011.00"])
    assert lkq.tokeny == 1
    for _, telo, autorizace in lkq.dotazy:
        assert telo["credentials"] == {"userId": "1234", "systemName": "ISAK",
                                       "additionalParams": [{"type": "branch", "value": "77"}]}
        assert autorizace == "Bearer token-1"
    # nejnovější nahoře, datum v místním čase (23:30 UTC 6. 12. je v Praze už 7. 12.)
    assert [(l.cislo, l.datum) for l in listy] == [("9000000002", "07.12.2026"), ("9000000001", "04.12.2026")]
    assert listy[1].bez_dph == Decimal("2000.5")


def test_cena_dilu_nakup_moc_a_sklad_na_pobocce(lkq):
    c = lkq_api.cena(_pristup(), " ufi 25.011.00 ".upper())
    assert (c.nakup, c.nakup_s_dph, c.moc, c.sklad_pobocka, c.sklad_celkem) == (
        Decimal("131.34"), Decimal("158.92"), Decimal("199"), 2, 32)
    with pytest.raises(lkq_api.ChybaLkq, match="LKQ nezná"):
        lkq_api.cena(_pristup(), "UFI 99.999.99")


def test_ceny_po_davkach_nejvys_sto_kodu(lkq):
    kody = [f"UFI 25.{i:03d}.00" for i in range(250)]
    vysledek = lkq_api.ceny(_pristup(), kody)
    assert [len(t["ids"]) for c, t, _ in lkq.dotazy if c == "/products"] == [100, 100, 50]
    assert list(vysledek) == ["UFI 25.011.00"]


def test_detail_listu_cena_za_kus_z_ceny_radku(lkq):
    dl = lkq_api.dodaci_list(_pristup(), "9000000001")
    assert (dl.cislo, dl.datum, dl.dodavatel) == ("9000000001", "04.12.2026", "LKQ")
    ufi, tst = dl.dily
    assert (ufi.kod, ufi.nazev, ufi.mnozstvi, ufi.nakup, ufi.moc, ufi.dph) == (
        "UFI 25.011.00", "Olejový filtr UFI", Decimal("2"), Decimal("131.34"), Decimal("199"), Decimal("21"))
    assert tst.moc is None
    # součet jako u LKQ – i s řádkem bez kódu, který se do ceníku nenabízí
    assert (len(dl.dily), dl.bez_dph, dl.s_dph) == (2, Decimal("592.68"), Decimal("717.14"))
    with pytest.raises(lkq_api.ChybaLkq, match="Neplatné"):
        lkq_api.dodaci_list(_pristup(), "../invoices")


def test_odmitnute_prihlaseni_srozumitelna_chyba_bez_tajnych_udaju(lkq, caplog):
    lkq.odmitnout_token = True
    with pytest.raises(lkq_api.ChybaLkq, match="odmítlo přihlášení"):
        lkq_api.dodaci_listy(lkq_api.Pristup("tajny-klic", "tajne-heslo", "1234"))
    assert "tajn" not in caplog.text


def test_vypadek_spojeni(lkq, monkeypatch):
    def vypadek(pozadavek):
        raise urllib.error.URLError("dns")
    monkeypatch.setattr(lkq_api, "_otevri", vypadek)
    with pytest.raises(lkq_api.ChybaLkq, match="neodpovídá"):
        lkq_api.cena(_pristup(), "UFI 25.011.00")


def test_bez_nastaveni_hlaska(session):
    with pytest.raises(lkq_api.ChybaLkq, match="Nastavení → LKQ"):
        lkq_api.Pristup.z_nastaveni(nastaveni.nacti(session))


def test_import_listu_bez_moc_necha_prodejni_cenu_a_zapamatuje_cislo(session, lkq):
    from app.models import PolozkaCeniku, TypPolozky
    from app.services import katalogy
    session.add(PolozkaCeniku(kod="TST 1", nazev="Díl", typ=TypPolozky.MATERIAL, cena=Decimal("250"),
                              katalog_id=katalogy.vychozi(session).id))
    session.commit()
    dl = lkq_api.dodaci_list(_pristup(), "9000000001")
    assert import_lkq.nactene_listy(session, ["9000000001"]) == set()
    import_lkq.importuj(session, import_lkq.z_json(import_lkq.do_json(dl)), [0, 1])
    tst = import_lkq.najdi_v_ceniku(session, "TST 1")
    assert (tst.cena, tst.nakupni_cena) == (Decimal("250"), Decimal("100"))
    assert import_lkq.najdi_v_ceniku(session, "UFI 25.011.00").cena == Decimal("199")
    assert import_lkq.nactene_listy(session, ["9000000001", "9000000002"]) == {"9000000001"}


# ---------------------------------------------------------------- web

def test_nastaveni_lkq_tajne_udaje_se_nezobrazuji_a_prazdne_pole_je_ponecha(session):
    adresa = "/nastaveni?sekce=propojeni"
    r = client.post(adresa, data=dict(PRISTUP), follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"{adresa}&ulozeno=1"
    stranka = client.get(adresa).text
    assert "testovaci-klic" not in stranka and "testovaci-tajemstvi" not in stranka
    assert 'value="1234"' in stranka and "Ověřit spojení" in stranka
    client.post(adresa, data={"lkq_klic": "", "lkq_tajemstvi": "", "lkq_zakaznik": "1234"})
    session.expire_all()
    assert nastaveni.nacti(session).lkq_tajemstvi == "testovaci-tajemstvi"
    client.post(adresa, data={"lkq_smazat": "1", "lkq_zakaznik": "1234"})
    session.expire_all()
    n = nastaveni.nacti(session)
    assert (n.lkq_klic, n.lkq_tajemstvi, n.lkq_nastaveno) == ("", "", False)


def test_overeni_spojeni_v_nastaveni(napojeno, lkq):
    r = client.post("/nastaveni/lkq/overit")
    assert "Spojení s LKQ funguje" in r.text and "30 dní: 2" in r.text
    lkq_api._tokeny.clear()
    lkq.odmitnout_token = True
    assert "odmítlo přihlášení" in client.post("/nastaveni/lkq/overit").text


def test_bez_nastaveni_se_lkq_v_aplikaci_neukazuje():
    assert "Z LKQ" not in client.get("/cenik/import").text
    assert 'id="lkq-cena"' not in client.get("/cenik/nova").text


def test_cena_lkq_v_karte_materialu(napojeno, lkq):
    """#254: LKQ je řádky Nákup a Prodej v tabulce cen; do načtení pomlčky a Převzít je vypnuté."""
    karta = client.get("/cenik/nova").text
    assert 'id="lkq-cena"' in karta and 'hx-get="/lkq/cena"' in karta and 'hx-params="kod,sazba_dph"' in karta
    tabulka = karta[karta.index('class="tabulka-cen'):karta.index("data-pod-nakupem")]
    assert tabulka.index('name="nakupni_cena"') < tabulka.index('name="cena"') < tabulka.index('id="lkq-cena"')
    lkq = karta[karta.index('id="lkq-cena"'):]
    assert ">Načíst</button>" in lkq and "disabled" in lkq[:lkq.index(">Převzít<")]
    r = client.get("/lkq/cena", params={"kod": "UFI 25.011.00", "sazba_dph": "21"}).text
    assert "131,34" in r and "199" in r and "na pobočce 2 ks" in r and "celkem 32 ks" in r
    assert "240,79" in r  # doporučená prodejní 199 + 21 % DPH
    assert "načteno " in r and ">Načíst znovu</button>" in r
    assert 'data-lkq-prevzit="nakupni_cena:131.34 cena:199' in r
    chyba = client.get("/lkq/cena", params={"kod": ""}).text
    assert "Nejdřív vyplňte kód" in chyba and "disabled" in chyba and ">Načíst znovu</button>" in chyba
    assert "data-lkq-prevzit" in client.get("/static/app.js").text


def test_cena_lkq_s_dph_podle_sazby_karty(napojeno, lkq):
    """#254: prodejní cena LKQ s DPH se počítá podle sazby z karty, neplatná sazba = 21 %."""
    assert "218,90" in client.get("/lkq/cena", params={"kod": "UFI 25.011.00", "sazba_dph": "10"}).text
    assert "240,79" in client.get("/lkq/cena", params={"kod": "UFI 25.011.00", "sazba_dph": "x"}).text


# ---------------------------------------------------------------- uložené položky (#246)

def test_zkontroluj_nove_poprve_stahne_listy_podruhe_jen_nove(session, lkq):
    from datetime import datetime, timezone
    from app.services import lkq_polozky
    ted = datetime(2026, 12, 7, 12, tzinfo=timezone.utc)
    prvni = lkq_polozky.zkontroluj_nove(session, _pristup(), ted)
    assert (prvni.listu, prvni.polozek) == (2, 3)  # TST 9 (vráceno) se neuloží
    detaily = [c for c, _, _ in lkq.dotazy if c.startswith("/delivery-notes/")]
    assert sorted(detaily) == ["/delivery-notes/9000000001", "/delivery-notes/9000000002"]
    lkq.dotazy.clear()
    druha = lkq_polozky.zkontroluj_nove(session, _pristup(), ted)
    assert (druha.listu, druha.text) == (0, "U LKQ nejsou žádné nové dodací listy.")
    assert [c for c, _, _ in lkq.dotazy] == ["/delivery-notes"]  # jen seznam, žádné detaily ani ceny
    radky = lkq_polozky.radky(session)
    assert [(r.p.kod, r.p.cislo_listu, r.je_novy) for r in radky] == [
        ("TST 2", "9000000002", True), ("UFI 25.011.00", "9000000001", True), ("TST 1", "9000000001", True)]
    ufi = radky[1].p
    assert (ufi.nakup, ufi.moc, ufi.mnozstvi) == (Decimal("131.34"), Decimal("199"), Decimal("2"))


def test_poprve_jen_poslednich_30_listu(session, lkq, monkeypatch):
    from datetime import datetime, timezone
    from app.services import lkq_polozky
    monkeypatch.setattr(lkq_polozky, "PRVNI_POCET", 1)
    vysledek = lkq_polozky.zkontroluj_nove(session, _pristup(), datetime(2026, 12, 7, 12, tzinfo=timezone.utc))
    assert vysledek.listu == 1 and [r.p.cislo_listu for r in lkq_polozky.radky(session)] == ["9000000002"]


def test_import_vybranych_polozek_do_zakazky_s_cislem_listu(session, lkq):
    from datetime import datetime, timezone
    from app.services import lkq_polozky
    lkq_polozky.zkontroluj_nove(session, _pristup(), datetime(2026, 12, 7, 12, tzinfo=timezone.utc))
    zid = int(_prijem().headers["location"].rsplit("/", 1)[1])
    ufi = next(r.p for r in lkq_polozky.radky(session) if r.p.kod == "UFI 25.011.00")
    souhrn = lkq_polozky.importuj(session, [ufi.id], zid)
    assert (souhrn.zalozeno, souhrn.vlozeno) == (1, 1)
    radky = {r.p.kod: r for r in lkq_polozky.radky(session)}
    assert radky["UFI 25.011.00"].nacteno and not radky["UFI 25.011.00"].je_novy
    assert not radky["TST 1"].nacteno  # ze stejného listu, ale neimportovaná – značka jen u importované položky
    assert not radky["TST 2"].nacteno
    # list importovaný dřív ze souboru (PDF) označí všechny své položky
    import_lkq._zapis_nacteny(session, "9000000002")
    session.commit()
    assert {r.p.kod: r.nacteno for r in lkq_polozky.radky(session)}["TST 2"]
    with pytest.raises(Exception, match="Není vybraná"):
        lkq_polozky.importuj(session, [])


def test_import_ulozenych_polozek_lkq(napojeno, lkq):
    okno = client.get("/cenik/import").text
    akce = okno.split('<aside class="akce', 1)[1].split("</aside>", 1)[0]
    assert "Zkontrolovat nové" in akce and "Vybrat soubor" in akce and "Zatím nic nestaženo" in okno
    assert lkq.tokeny == 0  # otevření okna se na LKQ neptá
    r = client.post("/cenik/import/lkq/nove").text
    assert "Staženo nových dodacích listů: 2, položek: 3." in r
    assert "UFI 25.011.00" in r and "Olejový filtr UFI" in r and "data-filtr-lkq" in r and "Nová položka" in r
    tabulka = r.split('<table class="striped tabulka-importu">', 1)[1].split("</table>", 1)[0]
    assert "TST 9" not in r and " checked" not in tabulka
    assert "data-oznacit-tabulku" in tabulka and "Cílový katalog" in r
    pocet = len(lkq.dotazy)
    okno = client.get("/cenik/import").text
    assert "UFI 25.011.00" in okno and len(lkq.dotazy) == pocet  # podruhé z uložených, bez LKQ
    ident = re.search(r'name="lkq_vybrano" value="(\d+)" id="lkq-\d+" aria-label="Importovat UFI 25.011.00"', okno).group(1)
    r = client.post("/cenik/import/lkq", data={"lkq_vybrano": [ident]}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/cenik"
    assert "už načteno" in client.get("/cenik/import").text
    assert "Není vybraná" in client.post("/cenik/import/lkq").text
    assert "U LKQ nejsou žádné nové" in client.post("/cenik/import/lkq/nove").text


def test_kontrola_novych_chyba_srozumitelne(napojeno, lkq):
    lkq.odmitnout_token = True
    assert "odmítlo přihlášení" in client.post("/cenik/import/lkq/nove").text


def test_hledani_v_polozkach_lkq_ve_skriptu():
    js = client.get("/static/app.js").text
    assert "[data-filtr-lkq]" in js and 'e.key === "Enter" && e.target.matches?.("[data-filtr-lkq]")' in js


def test_rucni_polozka_ma_kartu_materialu_s_lkq_jen_pro_cenik(napojeno, lkq):
    """#254: ruční položka zakázky má stejnou kartu; Nákup a LKQ jsou jen pro ceník (data-jen-cenik)."""
    loc = _prijem().headers["location"].split("?")[0]
    okno = client.get(f"{loc}/polozky/nova").text
    assert "s-kartou-materialu polozka-rucni" in okno
    assert 'data-dvojice="nakupni_cena" data-jen-cenik' in okno
    assert '<div data-jen-cenik><div id="lkq-cena"' in okno.replace("\n", "").replace("  ", "")


def test_skript_aplikace_ma_adresu_podle_zmeny_souboru():
    """#254: app.js má v adrese čas změny souboru, prohlížeč po aktualizaci nepoužije starý skript z cache."""
    assert re.search(r'/static/app\.js\?v=\d{9,}"', client.get("/cenik").text)
