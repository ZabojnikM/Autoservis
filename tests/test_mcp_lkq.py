"""Nástroje LKQ pro boty (#258) – síť se nevolá, LKQ je smyšlené (`FalesneLkq` z testů API LKQ)."""
from datetime import datetime

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from app.api import lkq as api_lkq
from app.models import LkqDodaciList, LkqPolozka, PolozkaCeniku, Zakazka
from app.services import api_klice, nastaveni
from tests.test_lkq_api import PRISTUP, lkq  # noqa: F401 – fixture smyšleného LKQ
from tests.test_mcp import _volej


@pytest.fixture
def klice(session):
    api_klice.nastav_zapnuto(session, True)
    _, prijem = api_klice.vytvor(session, "Luigi", ["prijem"])
    _, sklad = api_klice.vytvor(session, "Sklad", ["sklad"])
    _, vozidla = api_klice.vytvor(session, "Jen vozidla", ["vozidla"])
    return {"prijem": prijem, "sklad": sklad, "vozidla": vozidla}


@pytest.fixture
def napojeno(session):
    nastaveni.uloz(session, dict(PRISTUP))


def test_nastroje_lkq_jsou_v_mcp():
    import asyncio
    from app.mcp_server import server
    nazvy = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert {"lkq_ceny", "lkq_dodaci_listy"} <= nazvy
    assert "LKQ" in server.POKYNY


def test_ceny_lkq_podle_kodu_i_s_jinym_zapisem(session, klice, napojeno, lkq):
    v = _volej(klice["prijem"], "lkq_ceny", kody=["ufi  25.011.00", "UFI 99.999.99"])
    assert v["nenalezeno"] == ["UFI 99.999.99"]
    (c,) = v["ceny"]
    assert (c["kod"], c["nakup_bez_dph"], c["nakup_s_dph"], c["prodej_bez_dph"], c["prodej_s_dph"]) == (
        "UFI 25.011.00", "131.34", "158.92", "199", "240.79")
    assert (c["sklad_pobocka"], c["sklad_celkem"]) == (2, 32)


def test_dodaci_listy_stahnou_nove_a_hledaji_bez_diakritiky(session, klice, napojeno, lkq):
    ted = datetime(2026, 12, 7, 12)
    v = api_lkq.dodaci_listy(session, dni=7, ted=ted)
    assert v["stazeno"].startswith("Staženo nových dodacích listů: 2") and not v["upozorneni"]
    assert [l["cislo"] for l in v["listy"]] == ["9000000002", "9000000001"]  # nejnovější nahoře
    assert v["listy"][0]["cas"] == "07.12.2026 00:30"  # místní čas
    # jen dnes (7. 12.)
    dnes = api_lkq.dodaci_listy(session, dni=1, ted=ted)
    assert [l["cislo"] for l in dnes["listy"]] == ["9000000002"] and dnes["od"] == "07.12.2026"
    # hledání v názvu bez diakritiky a v kódu bez teček a mezer
    filtr = api_lkq.dodaci_listy(session, dni=7, hledat="olejovy", ted=ted)
    assert [(l["cislo"], [p["kod"] for p in l["polozky"]]) for l in filtr["listy"]] == [
        ("9000000001", ["UFI 25.011.00"])]
    assert filtr["listy"][0]["polozky"][0]["nakup_bez_dph_za_kus"] == "131.3400"
    assert api_lkq.dodaci_listy(session, dni=7, hledat="ufi2501100", ted=ted)["listu"] == 1
    assert api_lkq.dodaci_listy(session, dni=7, hledat="zrcátko", ted=ted) | {"stazeno": ""} == {
        "od": "01.12.2026", "hledat": "zrcátko", "stazeno": "", "upozorneni": "", "listu": 0, "listy": []}


def test_dodaci_listy_pres_mcp_nic_nemeni_v_ceniku_ani_zakazkach(session, klice, napojeno, lkq):
    from sqlmodel import func, select
    pred = [session.exec(select(func.count()).select_from(t)).one() for t in (PolozkaCeniku, Zakazka)]
    v = _volej(klice["prijem"], "lkq_dodaci_listy", dni=120)
    assert v["listu"] == 2
    assert [session.exec(select(func.count()).select_from(t)).one() for t in (PolozkaCeniku, Zakazka)] == pred
    assert session.exec(select(func.count()).select_from(LkqPolozka)).one() == 3


def test_vypadek_lkq_vrati_ulozene_listy_s_upozornenim(session, klice, napojeno, lkq, monkeypatch):
    import urllib.error
    from app.services import lkq_api
    session.add(LkqDodaciList(cislo="9000000005", cas=datetime(2026, 12, 7, 8, 0)))
    session.add(LkqPolozka(cislo_listu="9000000005", poradi=0, kod="DEP 1", nazev="Kryt zrcátka L",
                           mnozstvi=1, nakup=100))
    session.commit()

    def vypadek(pozadavek):
        raise urllib.error.URLError("dns")
    monkeypatch.setattr(lkq_api, "_otevri", vypadek)
    v = api_lkq.dodaci_listy(session, dni=1, hledat="zrcatk", ted=datetime(2026, 12, 7, 12))
    assert "nepodařilo stáhnout" in v["upozorneni"] and v["listu"] == 1
    assert v["listy"][0]["polozky"][0]["nazev"] == "Kryt zrcátka L"


def test_opravneni_a_chyby(session, klice, lkq):
    with pytest.raises(ToolError, match="není nastavené"):
        _volej(klice["sklad"], "lkq_ceny", kody=["UFI 25.011.00"])
    with pytest.raises(ToolError, match="nemá oprávnění"):
        _volej(klice["vozidla"], "lkq_dodaci_listy")
    nastaveni.uloz(session, dict(PRISTUP))
    with pytest.raises(ToolError, match="aspoň jeden kód"):
        _volej(klice["prijem"], "lkq_ceny", kody=[" "])
    with pytest.raises(ToolError, match="od 1 do 120"):
        _volej(klice["prijem"], "lkq_dodaci_listy", dni=0)
    assert lkq.dotazy == []  # chybné zadání se na LKQ neptá
