"""Aktualizace aplikace z gitu (sekce Aktualizace v Nastavení).

Aplikace musí běžet z git klonu repozitáře. Instalace se zapíná proměnnou prostředí
AUTOSERVIS_AKTUALIZACE na serveru:
  vydani – poslední vydání (tag vX.Y.Z), pro ostrý provoz
  main   – poslední stav větve main, pro testovací server
Bez ní stránka jen ukáže verzi – na vývojovém počítači se tak nic nepřepne.

Instalace: git fetch → záloha databáze → git checkout --detach <cíl> → při změně
requirements.txt pip install (při chybě návrat na původní verzi) → záznam pro návrat
→ restart. Restart umí jen aplikace pod správcem služeb (systemd s Restart=always):
aplikace se ukončí a systemd ji spustí znovu už s novým kódem.
"""
from __future__ import annotations

import json
import os
import re
import signal
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app import config
from app.migrace import SOUBOR_VERZE
from app.services import zalohy as sluzba_zaloh
from app.zaznam import log

KANALY = {"vydani": "poslední vydání (tag vX.Y.Z)", "main": "větev main"}
ZALOHY = config.DATA_DIR / "backups"
ZAZNAM = "aktualizace.json"  # v adresáři záloh (data/backups je mimo git)
_zamek = threading.Lock()


class ChybaAktualizace(Exception):
    """Aktualizaci nejde provést – text je pro uživatele."""


@dataclass
class Navrat:
    zaloha: Path | None = None
    chyba_zalohy: str = ""
    zmena_db: str = ""
    vyzaduje_obnovu: bool = False
    nedostupny: str = ""


@dataclass
class Stav:
    kanal: str | None
    git: bool
    commit: str = ""          # zkrácený HEAD (kód na disku)
    popis: str = ""           # git describe, např. v0.2.0-5-gabc1234
    neulozene_zmeny: list[str] = field(default_factory=list)
    predchozi: dict | None = None   # záznam poslední aktualizace (pro návrat)
    navrat: Navrat | None = None
    verze_db: int | None = None
    zkontrolovano: bool = False
    cil: str = ""             # tag nebo origin/main
    cil_commit: str = ""
    nove_commity: list[tuple[str, str]] = field(default_factory=list)


def kanal() -> str | None:
    hodnota = os.environ.get("AUTOSERVIS_AKTUALIZACE", "").strip().lower()
    return hodnota if hodnota in KANALY else None


def _git(repo: Path, *args: str, timeout: int = 60) -> str:
    try:
        r = subprocess.run(
            ["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
    except FileNotFoundError:
        raise ChybaAktualizace("Na serveru není nainstalovaný git.") from None
    except subprocess.TimeoutExpired:
        raise ChybaAktualizace(f"git {args[0]}: vypršel časový limit (je server připojený k internetu?).") from None
    if r.returncode != 0:
        raise ChybaAktualizace(f"git {args[0]} selhal: {(r.stderr or r.stdout).strip()[-500:]}")
    return r.stdout.strip()


def je_git_klon(repo: Path) -> bool:
    return (repo / ".git").exists()


def spusteny_commit(repo: Path = config.BASE_DIR) -> str:
    """Commit, se kterým tento proces startoval (po instalaci se liší od HEAD až do restartu)."""
    return _SPUSTENY.get(str(repo), "")


def _zjisti_commit(repo: Path) -> str:
    try:
        return _git(repo, "rev-parse", "--short", "HEAD") if je_git_klon(repo) else ""
    except ChybaAktualizace:
        return ""


_SPUSTENY = {str(config.BASE_DIR): _zjisti_commit(config.BASE_DIR)}


def _cil(repo: Path, kanal_: str) -> str:
    if kanal_ == "main":
        return "origin/main"
    tagy = [t for t in _git(repo, "tag", "-l", "v*", "--sort=-v:refname").splitlines()
            if re.fullmatch(r"v\d+(\.\d+)*", t)]
    if not tagy:
        raise ChybaAktualizace("V repozitáři zatím není žádné vydání (tag vX.Y.Z).")
    return tagy[0]


def stav(repo: Path = config.BASE_DIR, zkontrolovat: bool = False, zalohy: Path = ZALOHY,
         *, db_path: Path = config.DB_PATH, overit_navrat: bool = True) -> Stav:
    """Stav kódu na disku; `zkontrolovat=True` navíc stáhne z GitHubu, co je nového (git fetch)."""
    s = Stav(kanal=kanal(), git=je_git_klon(repo))
    if not s.git:
        return s
    s.commit = _git(repo, "rev-parse", "--short", "HEAD")
    s.popis = _git(repo, "describe", "--tags", "--always")
    s.neulozene_zmeny = [r.strip() for r in _git(repo, "status", "--porcelain", "--untracked-files=no").splitlines()
                         if r.strip()]
    s.predchozi = nacti_zaznam(zalohy)
    if overit_navrat:
        try:
            s.verze_db = _verze_databaze(db_path) if db_path.is_file() else None
        except sqlite3.Error:
            log.warning("Aktualizace: verzi databáze nelze přečíst")
        if s.kanal and s.predchozi:
            s.navrat = _navrat(repo, db_path, zalohy, s.predchozi, s.commit, s.verze_db)
    if zkontrolovat:
        _git(repo, "fetch", "--tags", "--prune", "--force", "origin", timeout=120)
        s.cil = _cil(repo, s.kanal or "vydani")
        s.cil_commit = _git(repo, "rev-parse", "--short", f"{s.cil}^{{commit}}")
        log = _git(repo, "log", "--format=%h%x09%s", "-n", "50", f"HEAD..{s.cil}")
        s.nove_commity = [tuple(r.split("\t", 1)) for r in log.splitlines() if "\t" in r]
        s.zkontrolovano = True
    return s


def zalohuj_db(db_path: Path, zalohy: Path, oznaceni: str) -> Path | None:
    """Kopie databáze přes SQLite backup (bezpečné i za běhu aplikace)."""
    db_path = Path(db_path)
    if not db_path.exists():
        return None
    try:
        return sluzba_zaloh.vytvor(db_path, zalohy, f"pred-aktualizaci-{oznaceni}-")
    except (sluzba_zaloh.ChybaZalohy, OSError) as e:
        raise ChybaAktualizace(f"Aktualizaci nelze provést bez zálohy: {e}") from e


def nacti_zaznam(zalohy: Path = ZALOHY) -> dict | None:
    try:
        zaznam = json.loads((zalohy / ZAZNAM).read_text(encoding="utf-8"))
        if isinstance(zaznam, dict) and all(re.fullmatch(r"[0-9a-f]{40}", str(zaznam.get(k, "")))
                                            for k in ("predchozi", "nova")):
            return zaznam
    except (OSError, ValueError):
        pass
    return None


def _verze_databaze(soubor: Path) -> int:
    with closing(sqlite3.connect(soubor.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        return conn.execute("PRAGMA user_version").fetchone()[0]


def _struktura_db(soubor: Path) -> dict[str, set[str]]:
    with closing(sqlite3.connect(soubor.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("BEGIN")
        tabulky = conn.execute("SELECT name FROM sqlite_schema WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")
        return {nazev: {r[0] for r in conn.execute("SELECT name FROM pragma_table_info(?)", (nazev,))}
                for (nazev,) in tabulky}


def _verze_db_programu(repo: Path, revize: str) -> int:
    if not _git(repo, "ls-tree", revize, "--", SOUBOR_VERZE):
        return 1  # Vydání před očíslováním migrací.
    hodnota = _git(repo, "show", f"{revize}:{SOUBOR_VERZE}")
    if not hodnota.isascii() or not hodnota.isdecimal() or int(hodnota) < 1:
        raise ChybaAktualizace("Předchozí program nemá platné číslo verze databáze.")
    return int(hodnota)


def _ma_nove_stavy(soubor: Path) -> bool:
    # Vývojové kopie před zavedením verzí mohou už mít převod provedený.
    struktura = _struktura_db(soubor)
    with closing(sqlite3.connect(soubor.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        return any(conn.execute(f'SELECT 1 FROM "{tabulka}" WHERE "{sloupec}" IN (?, ?) LIMIT 1',
                                ("otevrena", "zavrena")).fetchone()
                   for tabulka, sloupec in (("zakazka", "stav"), ("faktura", "stav_zakazky_pred"))
                   if sloupec in struktura.get(tabulka, ()))


def _navrat(repo: Path, db_path: Path, zalohy: Path, zaznam: dict, commit: str,
            verze_db: int | None) -> Navrat:
    n = Navrat()
    try:
        if not zaznam["nova"].startswith(commit):
            raise ChybaAktualizace("Záznam poslední aktualizace nepatří k nainstalované verzi.")
        verze_cile = _verze_db_programu(repo, zaznam["predchozi"])
        if db_path.is_file():
            if verze_db is None:
                n.vyzaduje_obnovu = True
                n.zmena_db = "Současnou databázi nelze zkontrolovat."
            elif verze_db > verze_cile or verze_cile == 1 and _ma_nove_stavy(db_path):
                n.vyzaduje_obnovu = True
                n.zmena_db = "Předchozí program nedokáže pracovat s novější verzí databáze."
    except (ChybaAktualizace, sqlite3.Error) as e:
        n.nedostupny = f"Návrat nelze bezpečně připravit: {e}"
        return n

    soubor = zaznam.get("zaloha_db")
    if not soubor or not isinstance(soubor, str):
        n.chyba_zalohy = "K poslední aktualizaci není záznam o záloze databáze."
        return n
    zaloha = Path(soubor).resolve()
    try:
        if zaloha.parent != zalohy.resolve() or zaloha == db_path.resolve() or not zaloha.is_file():
            raise sluzba_zaloh.ChybaZalohy("Záloha před poslední aktualizací chybí.")
        sluzba_zaloh.zkontroluj_zalohu(zaloha)
        if _verze_databaze(zaloha) > verze_cile or verze_cile == 1 and _ma_nove_stavy(zaloha):
            raise sluzba_zaloh.ChybaZalohy("Záloha před aktualizací už obsahuje data pro novější program.")
        n.zaloha = zaloha
    except (sluzba_zaloh.ChybaZalohy, OSError, sqlite3.Error) as e:
        n.chyba_zalohy = str(e)
        return n

    if db_path.is_file() and verze_db is not None:
        try:
            pred, ted = _struktura_db(zaloha), _struktura_db(db_path)
            if any(not sloupce <= ted.get(nazev, set()) for nazev, sloupce in pred.items()):
                n.vyzaduje_obnovu = True
                n.zmena_db = "Nová verze odebrala nebo přejmenovala tabulku či sloupec. Vraťte i databázi."
            elif not n.zmena_db and pred != ted:
                n.zmena_db = "Nová verze do databáze přidala tabulky nebo sloupce."
        except sqlite3.Error:
            n.vyzaduje_obnovu = True
            n.zmena_db = "Strukturu současné databáze nelze zkontrolovat."
    return n


def _uloz_zaznam(zalohy: Path, zaznam: dict | None) -> None:
    soubor = zalohy / ZAZNAM
    if zaznam is None:
        soubor.unlink(missing_ok=True)
        return
    zalohy.mkdir(parents=True, exist_ok=True)
    docasny = soubor.with_suffix(".tmp")
    try:
        docasny.write_text(json.dumps(zaznam, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(docasny, soubor)
    finally:
        docasny.unlink(missing_ok=True)


def pip_install(repo: Path) -> None:
    try:
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"], cwd=repo,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    except subprocess.TimeoutExpired:
        raise ChybaAktualizace("Instalace závislostí (pip) nestihla doběhnout.") from None
    if r.returncode != 0:
        raise ChybaAktualizace(f"Instalace závislostí (pip) selhala: {(r.stderr or r.stdout).strip()[-500:]}")


def _prepni(repo: Path, z: str, na: str, pip) -> bool:
    """Přepne kód z revize `z` na `na`; při změně requirements.txt spustí pip, a když selže, vrátí `z`.
    Vrací, jestli se instalovaly závislosti."""
    zavislosti = bool(_git(repo, "diff", "--name-only", z, na, "--", "requirements.txt"))
    _git(repo, "checkout", "--detach", "-q", na)
    if zavislosti:
        try:
            pip(repo)
        except ChybaAktualizace as chyba:
            _git(repo, "checkout", "--detach", "-q", z)
            try:
                pip(repo)
            except ChybaAktualizace as chyba_navratu:
                raise ChybaAktualizace(f"{chyba} Soubory byly vráceny, ale oprava závislostí selhala: {chyba_navratu}") from chyba
            raise
    return zavislosti


def _kontrola_pred_zmenou(s: Stav) -> None:
    if not s.kanal:
        raise ChybaAktualizace("Aktualizace z aplikace je vypnutá (proměnná AUTOSERVIS_AKTUALIZACE).")
    if not s.git:
        raise ChybaAktualizace("Aplikace neběží z git klonu.")
    if s.neulozene_zmeny:
        raise ChybaAktualizace("Soubory aplikace jsou na serveru ručně upravené a aktualizace by je přepsala: "
                               + ", ".join(s.neulozene_zmeny[:5]))


def nainstaluj(repo: Path = config.BASE_DIR, db_path: Path = config.DB_PATH, zalohy: Path = ZALOHY,
               pip=pip_install) -> dict:
    if not _zamek.acquire(blocking=False):
        raise ChybaAktualizace("Aktualizace už probíhá.")
    try:
        s = stav(repo, zkontrolovat=bool(kanal()), zalohy=zalohy, overit_navrat=False)
        _kontrola_pred_zmenou(s)
        if not s.nove_commity:
            raise ChybaAktualizace("Aplikace je aktuální, není co instalovat.")
        stary = _git(repo, "rev-parse", "HEAD")
        novy = _git(repo, "rev-parse", f"{s.cil}^{{commit}}")
        zaloha = zalohuj_db(db_path, zalohy, stary[:7])
        zavislosti = _prepni(repo, stary, novy, pip)
        zaznam = {"predchozi": stary, "nova": novy, "cil": s.cil, "zavislosti": zavislosti,
                  "zaloha_db": str(zaloha or ""), "cas": datetime.now().isoformat(timespec="seconds")}
        try:
            _uloz_zaznam(zalohy, zaznam)
        except OSError as e:
            _prepni(repo, novy, stary, pip)
            raise ChybaAktualizace("Záznam aktualizace nelze uložit. Aplikace byla vrácena na původní verzi.") from e
        log.info("Aktualizace: nainstalováno %s (%s → %s), závislosti %s, záloha %s", s.cil, stary[:7], novy[:7],
                 "instalovány" if zavislosti else "beze změny", Path(str(zaloha or "")).name or "–")
        return zaznam
    finally:
        _zamek.release()


def vrat(repo: Path = config.BASE_DIR, zalohy: Path = ZALOHY, pip=pip_install, *,
         db_path: Path = config.DB_PATH, obnovit_db: bool = False, potvrzena_aktualizace: str = "") -> dict:
    """Vrátí kompatibilní program, případně i databázi z odpovídající zálohy."""
    if not _zamek.acquire(blocking=False):
        raise ChybaAktualizace("Aktualizace už probíhá.")
    try:
        s = stav(repo, zalohy=zalohy, db_path=db_path)
        _kontrola_pred_zmenou(s)
        if not s.predchozi:
            raise ChybaAktualizace("Není záznam o předchozí aktualizaci.")
        navrat = s.navrat
        if navrat.nedostupny:
            raise ChybaAktualizace(navrat.nedostupny)
        if navrat.vyzaduje_obnovu and not obnovit_db:
            raise ChybaAktualizace(f"{navrat.zmena_db} Samotný program nelze vrátit.")
        if obnovit_db and not navrat.zaloha:
            raise ChybaAktualizace(navrat.chyba_zalohy)
        if obnovit_db and potvrzena_aktualizace != s.predchozi.get("cas"):
            raise ChybaAktualizace("Potvrzení patří k jiné aktualizaci. Načtěte Nastavení znovu.")
        aktualni, cil = s.predchozi["nova"], s.predchozi["predchozi"]
        _prepni(repo, aktualni, cil, pip)
        vysledek = dict(s.predchozi)
        if obnovit_db:
            try:
                obnova = sluzba_zaloh.obnov(navrat.zaloha, db_path=db_path, zalohy=zalohy, migrovat=False)
            except (sluzba_zaloh.ChybaZalohy, sqlite3.Error, OSError) as e:
                _prepni(repo, cil, aktualni, pip)
                raise ChybaAktualizace(f"Databázi nelze obnovit. Aplikace zůstává v současné verzi. {e}") from e
            vysledek["pred_obnovou"] = obnova["pred_obnovou"]
        try:
            _uloz_zaznam(zalohy, None)
        except OSError:
            log.exception("Aktualizace: po návratu nelze odstranit záznam poslední aktualizace")
        log.info("Aktualizace: vrácena předchozí verze %s, obnova databáze %s", cil[:7], obnovit_db)
        return vysledek
    finally:
        _zamek.release()


def restart_mozny() -> bool:
    """Běží pod systemd (nastavuje INVOCATION_ID), nebo je restart povolen ručně (AUTOSERVIS_RESTART=1)."""
    return bool(os.environ.get("INVOCATION_ID")) or os.environ.get("AUTOSERVIS_RESTART") == "1"


# #252: uvicorn po SIGTERM čeká, až se zavřou otevřená spojení. Dlouhé spojení MCP klienta se ale samo
# nezavře a proces by nikdy neskončil. Druhý signál SIGINT bere uvicorn jako vynucené ukončení
# (přestane na spojení čekat); kdyby ani to nepomohlo, proces se ukončí natvrdo.
VYNUTIT_PO = 5.0
NATVRDO_PO = 10.0


def naplanuj_restart(za: float = 1.5, vynutit_po: float | None = None, natvrdo_po: float | None = None) -> None:
    """Za chvíli ukončí aplikaci (odpověď prohlížeči ještě odejde); správce služeb ji spustí znovu.
    Když proces kvůli otevřeným spojením neskončí, ukončení se postupně vynutí."""
    vynutit_po = VYNUTIT_PO if vynutit_po is None else vynutit_po
    natvrdo_po = NATVRDO_PO if natvrdo_po is None else natvrdo_po

    def ukonci() -> None:
        time.sleep(za)
        os.kill(os.getpid(), signal.SIGTERM)
        time.sleep(vynutit_po)
        log.warning("Restart: aplikace po %s s neskončila (otevřená spojení), vynucuji ukončení", vynutit_po)
        os.kill(os.getpid(), signal.SIGINT)
        time.sleep(natvrdo_po)
        log.error("Restart: aplikace neskončila ani po vynuceném ukončení, ukončuji natvrdo")
        os._exit(1)

    # vlákno na pozadí (daemon) nebrání ukončení procesu – když aplikace skončí včas, zanikne s ní
    threading.Thread(target=ukonci, name="restart", daemon=True).start()
