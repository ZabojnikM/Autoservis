"""Aktualizace z gitu – nad dočasnými repozitáři (origin → server), bez sítě."""
import json
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.db import init_db, vytvor_engine
from app.services import aktualizace as akt

client = TestClient(app)


def _git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def _commit(repo, soubor, obsah, zprava, tag=None):
    (repo / soubor).write_text(obsah, encoding="utf-8")
    _git(repo, "add", soubor)
    _git(repo, "commit", "-q", "-m", zprava)
    if tag:
        _git(repo, "tag", tag)
    _git(repo, "push", "-q", "--tags", "origin", "main")


@pytest.fixture
def repa(tmp_path, monkeypatch):
    """vyvoj → origin (bare) → server (klon na v0.1.0)."""
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{k}_EMAIL", "test@example.com")
    monkeypatch.delenv("AUTOSERVIS_AKTUALIZACE", raising=False)
    origin, vyvoj, server = tmp_path / "origin.git", tmp_path / "vyvoj", tmp_path / "server"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "clone", "-q", str(origin), str(vyvoj))
    _git(vyvoj, "checkout", "-q", "-b", "main")
    _commit(vyvoj, "requirements.txt", "fastapi\n", "Základ")
    _commit(vyvoj, "app.py", "verze = 1\n", "Verze 1", tag="v0.1.0")
    _git(tmp_path, "clone", "-q", str(origin), str(server))
    _git(server, "checkout", "-q", "--detach", "v0.1.0")
    db = tmp_path / "autoservis.db"
    eng = vytvor_engine(f"sqlite:///{db}")
    init_db(eng)
    eng.dispose()
    with closing(sqlite3.connect(db)) as c, c:
        c.execute("PRAGMA user_version=0")
        c.execute("INSERT INTO nastaveni (klic, hodnota) VALUES ('test', 'před aktualizací')")
    return {"vyvoj": vyvoj, "server": server, "db": db, "zalohy": tmp_path / "backups"}


class Pip:
    def __init__(self, selze=False):
        self.volani, self.selze = 0, selze

    def __call__(self, repo):
        self.volani += 1
        if self.selze:
            raise akt.ChybaAktualizace("pip selhal")


def _instaluj(r, pip=None):
    return akt.nainstaluj(r["server"], db_path=r["db"], zalohy=r["zalohy"], pip=pip or Pip())


def test_stav_bez_kontroly(repa):
    s = akt.stav(repa["server"], zalohy=repa["zalohy"])
    assert s.git and s.popis == "v0.1.0" and not s.zkontrolovano and s.kanal is None


def test_kontrola_najde_nove_vydani_ne_rozpracovany_main(repa, monkeypatch):
    monkeypatch.setenv("AUTOSERVIS_AKTUALIZACE", "vydani")
    _commit(repa["vyvoj"], "app.py", "verze = 2\n", "Verze 2", tag="v0.2.0")
    _commit(repa["vyvoj"], "app.py", "verze = 3\n", "Rozpracováno")
    s = akt.stav(repa["server"], zkontrolovat=True, zalohy=repa["zalohy"])
    assert s.cil == "v0.2.0" and [p for _, p in s.nove_commity] == ["Verze 2"]


def test_kanal_main_bere_posledni_commit(repa, monkeypatch):
    monkeypatch.setenv("AUTOSERVIS_AKTUALIZACE", "main")
    _commit(repa["vyvoj"], "app.py", "verze = 3\n", "Rozpracováno")
    s = akt.stav(repa["server"], zkontrolovat=True, zalohy=repa["zalohy"])
    assert s.cil == "origin/main" and [p for _, p in s.nove_commity] == ["Rozpracováno"]


def test_instalace_zalohuje_db_a_prepne_kod(repa, monkeypatch):
    monkeypatch.setenv("AUTOSERVIS_AKTUALIZACE", "vydani")
    _commit(repa["vyvoj"], "app.py", "verze = 2\n", "Verze 2", tag="v0.2.0")
    pip = Pip()
    z = _instaluj(repa, pip)
    assert (repa["server"] / "app.py").read_text() == "verze = 2\n"
    assert pip.volani == 0 and z["zavislosti"] is False  # requirements.txt se nezměnil
    with closing(sqlite3.connect(z["zaloha_db"])) as c:
        assert c.execute("SELECT hodnota FROM nastaveni WHERE klic='test'").fetchone() == ("před aktualizací",)
    zaznam = json.loads((repa["zalohy"] / akt.ZAZNAM).read_text(encoding="utf-8"))
    assert zaznam["cil"] == "v0.2.0" and zaznam["nova"] == _git(repa["server"], "rev-parse", "HEAD")
    with pytest.raises(akt.ChybaAktualizace, match="aktuální"):
        _instaluj(repa)


def test_zmena_zavislosti_spusti_pip_a_pri_chybe_vrati_kod(repa, monkeypatch):
    monkeypatch.setenv("AUTOSERVIS_AKTUALIZACE", "vydani")
    _commit(repa["vyvoj"], "requirements.txt", "fastapi\nnovy-balik\n", "Nový balík", tag="v0.2.0")
    puvodni = _git(repa["server"], "rev-parse", "HEAD")
    with pytest.raises(akt.ChybaAktualizace, match="pip"):
        _instaluj(repa, Pip(selze=True))
    assert _git(repa["server"], "rev-parse", "HEAD") == puvodni
    assert akt.nacti_zaznam(repa["zalohy"]) is None
    pip = Pip()
    assert _instaluj(repa, pip)["zavislosti"] is True and pip.volani == 1


def test_vraceni_predchozi_verze(repa, monkeypatch):
    monkeypatch.setenv("AUTOSERVIS_AKTUALIZACE", "vydani")
    _commit(repa["vyvoj"], "app.py", "verze = 2\n", "Verze 2", tag="v0.2.0")
    z = _instaluj(repa)
    with closing(sqlite3.connect(repa["db"])) as c, c:
        c.execute("UPDATE nastaveni SET hodnota='upraveno' WHERE klic='test'")
    _vrat(repa)
    assert _git(repa["server"], "rev-parse", "HEAD") == z["predchozi"]
    assert (repa["server"] / "app.py").read_text() == "verze = 1\n"
    assert akt.nacti_zaznam(repa["zalohy"]) is None
    with closing(sqlite3.connect(repa["db"])) as c:
        assert c.execute("SELECT hodnota FROM nastaveni WHERE klic='test'").fetchone() == ("upraveno",)


def _vrat(r, **volby):
    return akt.vrat(r["server"], zalohy=r["zalohy"], db_path=r["db"], pip=Pip(), **volby)


@pytest.fixture
def po_aktualizaci(repa, monkeypatch):
    monkeypatch.setenv("AUTOSERVIS_AKTUALIZACE", "vydani")
    _commit(repa["vyvoj"], "app.py", "verze = 2\n", "Verze 2", tag="v0.2.0")
    with closing(sqlite3.connect(repa["db"])) as c, c:
        c.execute("INSERT INTO zakazka (cislo, stav, datum_prijeti, pozadavek) VALUES ('TEST', 'hotovo', '2026-01-01', '')")
    zaznam = _instaluj(repa)
    eng = vytvor_engine(f"sqlite:///{repa['db']}")
    init_db(eng)
    eng.dispose()
    with closing(sqlite3.connect(repa["db"])) as c, c:
        c.execute("UPDATE nastaveni SET hodnota='novější data' WHERE klic='test'")
    return repa, zaznam


def test_vraceni_s_databazi_zachova_i_novejsi_stav(po_aktualizaci):
    repa, zaznam = po_aktualizaci
    with pytest.raises(akt.ChybaAktualizace, match="Samotný program nelze vrátit"):
        _vrat(repa)
    with pytest.raises(akt.ChybaAktualizace, match="jiné aktualizaci"):
        _vrat(repa, obnovit_db=True, potvrzena_aktualizace="jiná")
    hotovo = _vrat(repa, obnovit_db=True, potvrzena_aktualizace=zaznam["cas"])
    assert _git(repa["server"], "rev-parse", "HEAD") == zaznam["predchozi"]
    assert akt.nacti_zaznam(repa["zalohy"]) is None
    for db, stav, hodnota, verze in (
        (repa["db"], "hotovo", "před aktualizací", 0),
        (repa["zalohy"] / hotovo["pred_obnovou"], "otevrena", "novější data", 2),
    ):
        with closing(sqlite3.connect(db)) as c:
            assert c.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert c.execute("PRAGMA user_version").fetchone() == (verze,)
            assert c.execute("SELECT stav FROM zakazka").fetchone() == (stav,)
            assert c.execute("SELECT hodnota FROM nastaveni WHERE klic='test'").fetchone() == (hodnota,)


@pytest.mark.parametrize("chyba", ["chybí", "poškozená", "zápis"])
def test_pri_chybe_obnovy_zustane_nova_verze_i_data(po_aktualizaci, monkeypatch, chyba):
    repa, zaznam = po_aktualizaci
    soubor = Path(zaznam["zaloha_db"])
    if chyba == "chybí":
        soubor.unlink()
    elif chyba == "poškozená":
        soubor.write_bytes(b"corrupt")
    else:
        def obnova_selze(*args, **kwargs):
            raise OSError("disk nezapisuje")
        monkeypatch.setattr(akt.sluzba_zaloh, "obnov", obnova_selze)
    with pytest.raises(akt.ChybaAktualizace):
        _vrat(repa, obnovit_db=True, potvrzena_aktualizace=zaznam["cas"])
    assert _git(repa["server"], "rev-parse", "HEAD") == zaznam["nova"]
    assert akt.nacti_zaznam(repa["zalohy"]) == zaznam
    with closing(sqlite3.connect(repa["db"])) as c:
        assert c.execute("SELECT stav FROM zakazka").fetchone() == ("otevrena",)
        assert c.execute("SELECT hodnota FROM nastaveni WHERE klic='test'").fetchone() == ("novější data",)


@pytest.mark.parametrize("sql, vyzaduje", [("ALTER TABLE zakazka ADD COLUMN nova TEXT", False),
                                           ("ALTER TABLE zakazka RENAME COLUMN pozadavek TO nova", True)])
def test_navrat_porovna_strukturu_databaze(repa, monkeypatch, sql, vyzaduje):
    monkeypatch.setenv("AUTOSERVIS_AKTUALIZACE", "vydani")
    _commit(repa["vyvoj"], "app.py", "verze = 2\n", "Verze 2", tag="v0.2.0")
    _instaluj(repa)
    with closing(sqlite3.connect(repa["db"])) as c, c:
        c.execute(sql)
    n = akt.stav(repa["server"], zalohy=repa["zalohy"], db_path=repa["db"]).navrat
    assert n.zmena_db and n.vyzaduje_obnovu is vyzaduje


def test_odmitne_bez_zapnuti_a_s_upravenymi_soubory(repa, monkeypatch):
    _commit(repa["vyvoj"], "app.py", "verze = 2\n", "Verze 2", tag="v0.2.0")
    with pytest.raises(akt.ChybaAktualizace, match="vypnutá"):
        _instaluj(repa)
    monkeypatch.setenv("AUTOSERVIS_AKTUALIZACE", "vydani")
    (repa["server"] / "app.py").write_text("ručně upraveno\n", encoding="utf-8")
    with pytest.raises(akt.ChybaAktualizace, match="ručně upravené"):
        _instaluj(repa)
    assert (repa["server"] / "app.py").read_text(encoding="utf-8") == "ručně upraveno\n"


def test_bez_git_klonu(tmp_path):
    s = akt.stav(tmp_path, zalohy=tmp_path / "backups")
    assert not s.git and not s.commit


def test_blok_se_zapnutou_aktualizaci(monkeypatch):
    s = akt.Stav(kanal="vydani", git=True, commit="abc1234", popis="v0.2.0", zkontrolovano=True, cil="v0.3.0",
                 cil_commit="def5678", nove_commity=[("def5678", "Nová karta")],
                 predchozi={"predchozi": "1111111aaa", "nova": "abc1234bbb", "cas": "2026-11-19T10:00:00",
                            "zaloha_db": "data/backups/pred-aktualizaci.db"}, verze_db=2,
                 navrat=akt.Navrat(zaloha=Path("data/backups/pred-aktualizaci.db")))
    monkeypatch.setattr(akt, "stav", lambda *a, **k: s)
    monkeypatch.setattr(akt, "spusteny_commit", lambda *a: "abc1234")
    r = client.post("/nastaveni/aktualizace/zkontrolovat").text
    assert "v0.3.0" in r and "Nová karta" in r and 'hx-post="/nastaveni/aktualizace/instalovat"' in r
    assert "Vrátit jen program" in r and "Vrátit program i databázi" in r and "restartujte" not in r
    assert "Verze databáze 2" in r
    assert "<strong>pred-aktualizaci.db</strong> (2026-11-19)" in r
    assert "Cesta k záloze: <code>data/backups/pred-aktualizaci.db</code>" in r
    assert "<details" not in r and 'hx-confirm="Vrátit program i databázi?' in r
    s.navrat.vyzaduje_obnovu = True
    assert "Vrátit jen program" not in client.get("/nastaveni/aktualizace").text
    s.navrat.zaloha = None
    s.navrat.chyba_zalohy = "Záloha chybí."
    assert "Záloha chybí." in client.get("/nastaveni/aktualizace").text
    monkeypatch.setattr(akt, "spusteny_commit", lambda *a: "0000000")  # nainstalováno, čeká na restart
    assert "restartujte aplikaci" in client.get("/nastaveni/aktualizace").text


def test_blok_v_nastaveni(monkeypatch):
    monkeypatch.delenv("AUTOSERVIS_AKTUALIZACE", raising=False)
    assert 'hx-get="/nastaveni/aktualizace"' in client.get("/nastaveni?sekce=zalohy-aktualizace").text
    r = client.get("/nastaveni/aktualizace")
    assert r.status_code == 200 and 'id="aktualizace"' in r.text and "AUTOSERVIS_AKTUALIZACE" in r.text
    assert "Nainstalovat" not in r.text  # na vývojovém počítači vypnuto
    r = client.post("/nastaveni/aktualizace/instalovat")
    assert r.status_code == 200 and "vypnutá" in r.text
    assert "commit" in client.get("/nastaveni/aktualizace/spusteno").json()
