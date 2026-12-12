"""Očíslované změny SQLite nad rámec doplňování tabulek a sloupců."""
from pathlib import Path

from sqlalchemy import Connection, Engine

from app.zaznam import log

SOUBOR_VERZE = "app/verze_db.txt"
VERZE_DB = int(Path(__file__).with_name("verze_db.txt").read_text(encoding="utf-8"))


def m002_stavy_zakazek(conn: Connection) -> None:
    """#266: převod stavu zakázky i stavu uchovaného u vystaveného dokladu."""
    stavy = {"prijato": "otevrena", "v_oprave": "otevrena", "hotovo": "otevrena", "predano": "zavrena"}
    for stary, novy in stavy.items():
        conn.exec_driver_sql("UPDATE zakazka SET stav = ? WHERE stav = ?", (novy, stary))
        conn.exec_driver_sql("UPDATE faktura SET stav_zakazky_pred = ? WHERE stav_zakazky_pred = ?", (novy, stary))


MIGRACE = {2: m002_stavy_zakazek}


def over_verzi(eng: Engine) -> int:
    with eng.connect() as conn:
        verze = conn.exec_driver_sql("PRAGMA user_version").scalar_one()
    if verze > VERZE_DB:
        zprava = (f"Databáze je ve verzi {verze}, ale tento program umí nejvýše verzi {VERZE_DB}. "
                  "Spusťte novější program nebo obnovte odpovídající zálohu databáze.")
        log.error(zprava)
        raise RuntimeError(zprava)
    return verze


def proved(eng: Engine, zalohuj) -> None:
    if sorted(MIGRACE) != list(range(2, VERZE_DB + 1)):
        raise RuntimeError("Seznam migrací neodpovídá číslu verze databáze.")
    verze = over_verzi(eng)
    if verze == VERZE_DB:
        return
    with eng.begin() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        if conn.exec_driver_sql("PRAGMA user_version").scalar_one() == 0:
            conn.exec_driver_sql("PRAGMA user_version = 1")
    zaloha = zalohuj() if zalohuj else None
    for cislo in range(max(verze + 1, 2), VERZE_DB + 1):
        uprava = MIGRACE[cislo]
        try:
            with eng.begin() as conn:
                conn.exec_driver_sql("BEGIN IMMEDIATE")
                aktualni = conn.exec_driver_sql("PRAGMA user_version").scalar_one()
                if aktualni >= cislo:
                    continue
                uprava(conn)
                conn.exec_driver_sql(f"PRAGMA user_version = {cislo}")
        except Exception as e:
            zprava = f"Migrace databáze {cislo} ({uprava.__name__}) selhala."
            if zaloha:
                zprava += f" Stav před migrací je v záloze {zaloha.name}."
            log.exception(zprava)
            raise RuntimeError(zprava) from e
        log.info("Migrace databáze %d (%s) dokončena", cislo, uprava.__name__)
