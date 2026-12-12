"""Uložené položky dodacích listů LKQ (#246): import LKQ ukazuje díly z posledních listů bez čekání na LKQ.

Tlačítko *Zkontrolovat nové* stáhne jen listy, které ještě uložené nejsou (poprvé posledních 30).
Ceny jsou za kus bez DPH, doporučená prodejní cena (MOC) je z doby stažení. Vybrané položky se importují
stejně jako dodací list ze souboru (`import_lkq.importuj`).
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlmodel import Session, func, select

from app.models import LkqDodaciList, LkqPolozka, PolozkaCeniku
from app.services import ChybaValidace, import_lkq, katalogy, lkq_api

PRVNI_POCET = 30        # poprvé se stáhne tolik posledních listů
ZOBRAZIT_LISTU = 30     # v okně se ukazují položky z tolika nejnovějších listů
PRVNI_DNI = 120         # v jakém období se poprvé hledají
PREKRYV_DNI = 3         # kontrola nových začíná kousek před posledním uloženým listem
SOUBEZNE = 6


@dataclass
class KontrolaNovych:
    listu: int = 0
    polozek: int = 0

    @property
    def text(self) -> str:
        if not self.listu:
            return "U LKQ nejsou žádné nové dodací listy."
        return f"Staženo nových dodacích listů: {self.listu}, položek: {self.polozek}."


def zkontroluj_nove(session: Session, pristup: lkq_api.Pristup, ted: datetime | None = None) -> KontrolaNovych:
    """Stáhne z LKQ dodací listy, které ještě nejsou uložené, a jejich položky."""
    ted = ted or datetime.now(timezone.utc)
    posledni = session.exec(select(func.max(LkqDodaciList.cas))).one()
    if posledni is None:
        dni = PRVNI_DNI
    else:
        posledni_utc = posledni.replace(tzinfo=lkq_api.ZONA).astimezone(timezone.utc)
        dni = max((ted - posledni_utc).days + PREKRYV_DNI, PREKRYV_DNI)
    listy = lkq_api.dodaci_listy(pristup, dni, ted)
    ulozene = set(session.exec(select(LkqDodaciList.cislo)).all())
    nove = [l for l in listy if l.cislo and l.cislo not in ulozene]
    if posledni is None:
        nove = nove[:PRVNI_POCET]
    if not nove:
        return KontrolaNovych()
    with ThreadPoolExecutor(SOUBEZNE) as ex:
        detaily = list(ex.map(lambda l: lkq_api.detail_listu(pristup, l.cislo), nove))
    dily_listu = [lkq_api.dily_detailu(d.get("lines") or []) for d in detaily]
    moc = {k: c.moc for k, c in lkq_api.ceny(pristup, [d.kod for dily in dily_listu for d in dily]).items()}
    vysledek = KontrolaNovych()
    try:
        for l, dily in zip(nove, dily_listu):
            session.add(LkqDodaciList(cislo=l.cislo, cas=l.cas, bez_dph=l.bez_dph, s_dph=l.s_dph))
            for poradi, d in enumerate(dily):
                session.add(LkqPolozka(cislo_listu=l.cislo, poradi=poradi, kod=d.kod, nazev=d.nazev,
                                       mnozstvi=d.mnozstvi, nakup=d.nakup, moc=moc.get(d.kod), sazba_dph=d.dph))
            vysledek.listu += 1
            vysledek.polozek += len(dily)
        session.commit()
    except Exception:
        session.rollback()
        raise
    return vysledek


@dataclass
class RadekLkq:
    p: LkqPolozka
    list_: LkqDodaciList
    polozka: PolozkaCeniku | None
    nacteno: bool

    @property
    def je_novy(self) -> bool:
        return self.polozka is None

    @property
    def zmena_cen(self) -> bool:
        c = self.polozka
        return c is not None and (c.nakupni_cena != self.p.nakup or (self.p.moc is not None and c.cena != self.p.moc))


def stav(session: Session) -> dict:
    listu = session.exec(select(func.count()).select_from(LkqDodaciList)).one()
    kontrola = session.exec(select(func.max(LkqDodaciList.stazeno))).one()
    return {"listu": listu, "kontrola": kontrola}


def radky(session: Session, katalog_id: int | None = None) -> list[RadekLkq]:
    """Položky z nejnovějších listů, nejnovější nahoře, spárované s ceníkem katalogu importu."""
    katalog_id = katalogy.podle_id(session, katalog_id).id
    listy = session.exec(select(LkqDodaciList).order_by(LkqDodaciList.cas.desc(), LkqDodaciList.cislo.desc())
                         .limit(ZOBRAZIT_LISTU)).all()
    if not listy:
        return []
    podle_cisla = {l.cislo: l for l in listy}
    polozky = session.exec(select(LkqPolozka).where(LkqPolozka.cislo_listu.in_(podle_cisla))).all()
    poradi = {l.cislo: i for i, l in enumerate(listy)}
    polozky = sorted(polozky, key=lambda p: (poradi[p.cislo_listu], p.poradi))
    # list importovaný jinak (soubor, PDF) označí všechny své položky; po importu odsud platí značka jen u položky
    importovane_odsud = {p.cislo_listu for p in polozky if p.importovano is not None}
    nactene = import_lkq.nactene_listy(session, list(podle_cisla)) - importovane_odsud
    return [RadekLkq(p, podle_cisla[p.cislo_listu], import_lkq.najdi_v_ceniku(session, p.kod, katalog_id),
                     p.importovano is not None or p.cislo_listu in nactene) for p in polozky]


def importuj(session: Session, ids: list[int], zakazka_id: int | None = None, katalog_id: int | None = None,
             mnozstvi: dict[int, str] | None = None):
    """Vybrané uložené položky do ceníku (a se `zakazka_id` do zakázky) – jako dodací list ze souboru.
    `mnozstvi`: id položky → množství upravené na stránce (#263), jinak množství z dodacího listu."""
    vybrane = [p for p in (session.get(LkqPolozka, i) for i in dict.fromkeys(ids)) if p is not None]
    if not vybrane:
        raise ChybaValidace("Není vybraná žádná položka.")
    dodaci_list = import_lkq.DodaciList(dodavatel="LKQ", dily=[
        import_lkq.DilListu(kod=p.kod, nazev=p.nazev, mnozstvi=p.mnozstvi, nakup=p.nakup, moc=p.moc, dph=p.sazba_dph,
                            cislo_listu=p.cislo_listu) for p in vybrane])
    upravene = {i: (mnozstvi or {}).get(p.id) for i, p in enumerate(vybrane) if (mnozstvi or {}).get(p.id)}
    souhrn = import_lkq.importuj(session, dodaci_list, list(range(len(vybrane))), zakazka_id, katalog_id=katalog_id,
                                 mnozstvi=upravene)
    ted = datetime.now()
    for p in vybrane:
        p.importovano = ted
        session.add(p)
    session.commit()
    return souhrn
