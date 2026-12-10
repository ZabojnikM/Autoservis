"""LKQ pro boty (#258): aktuální ceny dílů a položky dodacích listů – zakázky ani ceník se nemění.

Přihlášení k LKQ zůstává v Nastavení aplikace, bot ho nevidí. Dodací listy se před dotazem stáhnou stejně jako
tlačítkem *Zkontrolovat nové* v importu LKQ (uloží se jen do přehledu stažených listů); když LKQ neodpovídá,
vrátí se uložené listy s upozorněním.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta
from decimal import Decimal

from sqlmodel import Session, select

from app.api.spolecne import hodnota
from app.models import LkqDodaciList, LkqPolozka
from app.services import ChybaValidace, lkq_api, lkq_polozky, nastaveni

NEJVIC_KODU = 100
NEJVIC_DNI = 120
DPH = Decimal("21")


def _pristup(session: Session) -> lkq_api.Pristup:
    return lkq_api.Pristup.z_nastaveni(nastaveni.nacti(session))


def _kod(kod: str | None) -> str:
    """Kód pro porovnání: bez mezer, teček a pomlček, velká písmena (UFI 25.011.00 = ufi2501100)."""
    return re.sub(r"[\s.\-/]", "", kod or "").upper()


def _text(text: str | None) -> str:
    """Text pro hledání: malá písmena bez diakritiky (zrcátko = zrcatko)."""
    rozlozeny = unicodedata.normalize("NFKD", text or "")
    return "".join(z for z in rozlozeny if not unicodedata.combining(z)).lower()


def _s_dph(castka: Decimal | None) -> Decimal | None:
    return (castka * (1 + DPH / 100)).quantize(Decimal("0.01")) if castka is not None else None


def ceny(session: Session, kody: list[str]) -> dict:
    """Ceny a sklad u LKQ podle přesných kódů LKQ (se zkratkou výrobce, např. UFI 25.011.00)."""
    # kódy LKQ jsou velkými písmeny s jednou mezerou za zkratkou výrobce („ufi  25.011.00“ → „UFI 25.011.00“)
    zadane = list(dict.fromkeys(" ".join(k.split()).upper() for k in (kody or []) if k and k.strip()))
    if not zadane:
        raise ChybaValidace("Zadejte aspoň jeden kód dílu (přesně jako u LKQ, např. UFI 25.011.00).")
    if len(zadane) > NEJVIC_KODU:
        raise ChybaValidace(f"Najednou nejvýš {NEJVIC_KODU} kódů.")
    nalezene = {_kod(k): c for k, c in lkq_api.ceny(_pristup(session), zadane).items()}
    vysledek, nenalezeno = [], []
    for kod in zadane:
        c = nalezene.get(_kod(kod))
        if c is None:
            nenalezeno.append(kod)
            continue
        vysledek.append({"kod": c.kod, "nakup_bez_dph": hodnota(c.nakup), "nakup_s_dph": hodnota(c.nakup_s_dph),
                         "prodej_bez_dph": hodnota(c.moc), "prodej_s_dph": hodnota(_s_dph(c.moc)),
                         "sklad_pobocka": c.sklad_pobocka, "sklad_celkem": c.sklad_celkem})
    return {"ceny": vysledek, "nenalezeno": nenalezeno,
            "pozn": "Prodej = doporučená prodejní cena LKQ, s DPH 21 %. Nenalezené kódy musí být přesně jako u LKQ."}


def dodaci_listy(session: Session, dni: int = 7, hledat: str = "", ted: datetime | None = None) -> dict:
    """Položky dodacích listů LKQ za posledních `dni` dní (1 = dnes), nejnovější nahoře; `hledat` v kódu i názvu."""
    try:
        dni = int(dni)
    except (TypeError, ValueError):
        raise ChybaValidace("Počet dní musí být číslo.") from None
    if not 1 <= dni <= NEJVIC_DNI:
        raise ChybaValidace(f"Počet dní musí být od 1 do {NEJVIC_DNI}.")
    upozorneni = ""
    try:
        stazeno = lkq_polozky.zkontroluj_nove(session, _pristup(session)).text
    except lkq_api.ChybaLkq as e:
        if not lkq_api.je_nastaveno(nastaveni.nacti(session)):
            raise
        stazeno, upozorneni = "", f"Nové listy se nepodařilo stáhnout ({e}) – ukazuji jen dříve stažené."
    dnes = (ted or datetime.now(lkq_api.ZONA)).replace(tzinfo=None)
    od = datetime.combine(dnes.date() - timedelta(days=dni - 1), datetime.min.time())
    listy = session.exec(select(LkqDodaciList).where(LkqDodaciList.cas >= od)
                         .order_by(LkqDodaciList.cas.desc(), LkqDodaciList.cislo.desc())).all()
    hledany_text, hledany_kod = _text(hledat).strip(), _kod(hledat)
    vysledek = []
    for l in listy:
        polozky = session.exec(select(LkqPolozka).where(LkqPolozka.cislo_listu == l.cislo)
                               .order_by(LkqPolozka.poradi)).all()
        if hledany_text:
            polozky = [p for p in polozky if hledany_text in _text(p.nazev) or (hledany_kod and hledany_kod in _kod(p.kod))]
            if not polozky:
                continue
        vysledek.append({"cislo": l.cislo, "cas": l.cas.strftime("%d.%m.%Y %H:%M") if l.cas else "",
                         "bez_dph": hodnota(l.bez_dph), "s_dph": hodnota(l.s_dph),
                         "polozky": [{"kod": p.kod, "nazev": p.nazev, "mnozstvi": hodnota(p.mnozstvi),
                                      "nakup_bez_dph_za_kus": hodnota(p.nakup), "prodej_bez_dph": hodnota(p.moc)}
                                     for p in polozky]})
    return {"od": od.strftime("%d.%m.%Y"), "hledat": hledat or "", "stazeno": stazeno, "upozorneni": upozorneni,
            "listu": len(vysledek), "listy": vysledek}
