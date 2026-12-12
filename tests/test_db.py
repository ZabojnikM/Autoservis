import sqlite3
from contextlib import closing

import pytest
from sqlalchemy import text
from sqlmodel import create_engine

from app import migrace
from app.db import doplnit_sloupce, init_db, vytvor_engine
from app.models import Faktura
from sqlmodel import Session


def test_doplneni_chybejiciho_sloupce(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'stara.db'}")
    with eng.begin() as c:  # „stará“ tabulka nastavení bez sloupce hodnota
        c.execute(text("CREATE TABLE nastaveni (klic VARCHAR PRIMARY KEY)"))
        c.execute(text("INSERT INTO nastaveni (klic) VALUES ('x')"))
    assert doplnit_sloupce(eng) == ["nastaveni.hodnota"]
    assert doplnit_sloupce(eng) == []
    with eng.begin() as c:
        assert c.execute(text("SELECT hodnota FROM nastaveni")).scalar() == ""
    eng.dispose()


@pytest.fixture
def stara_db(tmp_path):
    soubor = tmp_path / "stara.db"
    eng = vytvor_engine(f"sqlite:///{soubor}")
    init_db(eng)
    with eng.begin() as conn:
        conn.exec_driver_sql("PRAGMA user_version=0")
        for i, stav in enumerate(("prijato", "v_oprave", "hotovo", "predano"), 1):
            conn.exec_driver_sql("INSERT INTO zakazka (cislo, stav, datum_prijeti, pozadavek) VALUES (?, ?, ?, '')",
                                 (f"2026-000{i}", stav, "2026-01-01 08:00:00"))
    with Session(eng) as session:
        session.add(Faktura(cislo="TEST-1", zakazka_id=4, stav_zakazky_pred="v_oprave"))
        session.commit()
    yield eng
    eng.dispose()


def test_prevod_stavu_a_verze_pri_startu(stara_db, tmp_path):
    pred = set((tmp_path / "backups").glob("pred-migraci-*.db"))
    init_db(stara_db)
    with stara_db.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA user_version").scalar_one() == migrace.VERZE_DB
        assert conn.exec_driver_sql("SELECT stav FROM zakazka ORDER BY id").scalars().all() == [
            "otevrena", "otevrena", "otevrena", "zavrena"]
        assert conn.exec_driver_sql("SELECT stav_zakazky_pred, zakazka_id FROM faktura").one() == ("otevrena", 4)
    zaloha, = set((tmp_path / "backups").glob("pred-migraci-*.db")) - pred
    with closing(sqlite3.connect(zaloha)) as conn:
        assert conn.execute("SELECT stav FROM zakazka ORDER BY id").fetchall() == [
            ("prijato",), ("v_oprave",), ("hotovo",), ("predano",)]
    init_db(stara_db)
    assert set((tmp_path / "backups").glob("pred-migraci-*.db")) == pred | {zaloha}


def test_neuspesny_prevod_neulozi_data_ani_verzi(stara_db, tmp_path, monkeypatch):
    pred = set((tmp_path / "backups").glob("pred-migraci-*.db"))

    def selze(conn):
        migrace.m002_stavy_zakazek(conn)
        raise RuntimeError("nepodařilo se dokončit převod")

    monkeypatch.setitem(migrace.MIGRACE, 2, selze)
    with pytest.raises(RuntimeError, match="Migrace databáze 2.*záloze"):
        init_db(stara_db)
    with stara_db.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA user_version").scalar_one() == 1
        assert conn.exec_driver_sql("SELECT stav FROM zakazka ORDER BY id").scalars().all() == [
            "prijato", "v_oprave", "hotovo", "predano"]
        assert conn.exec_driver_sql("SELECT stav_zakazky_pred FROM faktura").scalar_one() == "v_oprave"
    assert len(set((tmp_path / "backups").glob("pred-migraci-*.db")) - pred) == 1


def test_program_odmitne_neznamou_verzi_databaze(stara_db):
    with stara_db.begin() as conn:
        conn.exec_driver_sql(f"PRAGMA user_version = {migrace.VERZE_DB + 1}")
    with pytest.raises(RuntimeError, match="novější program nebo obnovte"):
        init_db(stara_db)
