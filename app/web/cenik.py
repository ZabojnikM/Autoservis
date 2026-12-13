"""Webové stránky – cenik (rozděleno z routes.py, #233)."""
from datetime import datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.models import TypPolozky
from app.services import import_lkq, lkq_api, lkq_polozky
from app.services import (
    ChybaValidace, cenik, cisty_text, katalogy, nastaveni, polozky, zakazky,
)
from app.web.sablony import bezpecny_navrat
from app.web.spolecne import (
    DB, HISTORIE, POLE_CENIKU, _adresa_ceniku, _davka, _formular, _navrat, _formular_ceniku, _karta_ceniku, _katalog, _nova_polozka_ceniku, _presmeruj, _status_formulare, _stranka, _typ_ceniku, _vysledky_ceniku, _zapamatuj_katalog,
)

router = APIRouter()


# ceny jako dvojice polí bez DPH / s DPH (+ které pole uživatel psal naposledy)
POLE_CEN = ["cena_s", "cena_zdroj", "cena_s_dph", "nakupni_cena", "nakupni_cena_s", "nakupni_cena_zdroj"]


def _data_ceniku(data: dict) -> dict:
    vysledek = {p: data.get(p, "") for p in POLE_CENIKU + POLE_CEN if p in data or p in POLE_CENIKU}
    if cisty_text(data.get("katalog_id")):  # katalog z formuláře – nový materiál i přesun při úpravě (#124)
        vysledek["katalog_id"] = data["katalog_id"]
    return vysledek


def _seznam_ceniku(request, db, typ, q, neaktivni, razeni, od, vse_radky, zvyraznit):
    material = typ == TypPolozky.MATERIAL
    katalog = _katalog(request, db) if material else None
    st = cenik.stranka(db, q, typ=typ, jen_aktivni=not neaktivni, razeni=razeni, od=od, limit=_davka(vse_radky),
                       katalog_id=katalog.id if katalog else None)
    sablona = "cenik_seznam.html" if material else "prace_seznam.html"
    return _stranka(request, sablona, aktivni="cenik" if material else "prace", q=q, typ=typ,
                    neaktivni=neaktivni, polozky=st.polozky, stranka=st, nast=nastaveni.nacti(db), zvyraznit=zvyraznit,
                    katalog=katalog, katalogy=katalogy.viditelne(db) if material else [],
                    pouziti=cenik.pocty_pouziti(db, (p.id for p in st.polozky)) if material else {})


@router.get("/cenik", response_class=HTMLResponse)
def cenik_seznam(request: Request, db: DB, q: str = "", typ: str = "", neaktivni: str = "",
                 razeni: str = "", od: str = "", vse_radky: str = "", zvyraznit: str = "", katalog: str = ""):
    if typ == TypPolozky.PRACE:  # starší odkazy na záložku Práce
        return RedirectResponse(f"/prace?{request.url.query}", status_code=303)
    if katalog:  # přepínač katalogů: výběr si zapamatuje prohlížeč (cookie), pak seznam bez parametru
        vybrany = katalogy.viditelny(db, katalog)
        return _zapamatuj_katalog(RedirectResponse("/cenik" + (f"?q={quote(q)}" if q else ""), status_code=303),
                                  vybrany)
    return _seznam_ceniku(request, db, TypPolozky.MATERIAL, q, neaktivni, razeni, od, vse_radky, zvyraznit)


@router.get("/prace", response_class=HTMLResponse)
def prace_seznam(request: Request, db: DB, q: str = "", neaktivni: str = "",
                 razeni: str = "", od: str = "", vse_radky: str = "", zvyraznit: str = ""):
    return _seznam_ceniku(request, db, TypPolozky.PRACE, q, neaktivni, razeni, od, vse_radky, zvyraznit)


# ---------------------------------------------------------------- import dodacího listu LKQ (#8)

def _stranka_importu(request, db, zakazka_id=None, dodaci_list=None, chyba=None, katalog_id=None,
                  lkq_zprava=None):
    """Okno importu: bez `dodaci_list` uložené položky z LKQ (#246) a výběr souboru, s ním náhled spárovaný
    s katalogem. Importuje se do katalogu vybraného při otevření okna (`katalog_id` jde dál ve formuláři, #62)."""
    zakazka = zakazky.ziskej(db, zakazka_id) if zakazka_id else None
    katalog = katalogy.podle_id(db, katalog_id) if katalog_id else _katalog(request, db)
    nast = nastaveni.nacti(db)
    lkq = nast.lkq_nastaveno and not dodaci_list
    return _stranka(request, "import_lkq.html", _status_formulare(chyba), aktivni="zakazky" if zakazka else "cenik",
                    zakazka=zakazka, dodaci_list=dodaci_list, chyba=chyba, nast=nast,
                    katalog=katalog, lkq_zprava=lkq_zprava,
                    lkq_radky=lkq_polozky.radky(db, katalog.id) if lkq else [],
                    lkq_stav=lkq_polozky.stav(db) if lkq else {},
                    radky=import_lkq.nahled(db, dodaci_list, katalog.id) if dodaci_list else [],
                    data_listu=import_lkq.do_json(dodaci_list) if dodaci_list else "")


def _id_zakazky(hodnota) -> int | None:
    hodnota = cisty_text(str(hodnota or ""))
    return int(hodnota) if hodnota and hodnota.isdigit() else None


@router.get("/cenik/import", response_class=HTMLResponse)
def import_lkq_stranka(request: Request, db: DB, zakazka_id: str = ""):
    return _stranka_importu(request, db, _id_zakazky(zakazka_id))


@router.post("/cenik/import/nahled", response_class=HTMLResponse)
async def import_lkq_nahled(request: Request, db: DB):
    form = await request.form()
    zakazka_id = _id_zakazky(form.get("zakazka_id"))
    soubor, katalog_id = form.get("soubor"), form.get("katalog_id")
    try:
        dodaci_list = import_lkq.nacti_soubor(await soubor.read() if hasattr(soubor, "read") else b"")
    except ChybaValidace as e:
        return _stranka_importu(request, db, zakazka_id, chyba=e, katalog_id=katalog_id)
    return _stranka_importu(request, db, zakazka_id, dodaci_list, katalog_id=katalog_id)


@router.post("/cenik/import", response_class=HTMLResponse)
async def import_lkq_uloz(request: Request, db: DB):
    form = await request.form()
    zakazka_id = _id_zakazky(form.get("zakazka_id"))
    katalog = katalogy.podle_id(db, form.get("katalog_id")) if form.get("katalog_id") else _katalog(request, db)
    try:
        dodaci_list = import_lkq.z_json(str(form.get("data_listu") or ""))
    except ChybaValidace as e:
        return _stranka_importu(request, db, zakazka_id, chyba=e, katalog_id=katalog.id)
    vybrane = [int(v) for v in form.getlist("vybrano") if str(v).isdigit()]
    try:
        souhrn = import_lkq.importuj(db, dodaci_list, vybrane, zakazka_id, katalog_id=katalog.id,
                                     mnozstvi=_upravena_mnozstvi(form, vybrane))
    except ChybaValidace as e:
        return _stranka_importu(request, db, zakazka_id, dodaci_list, chyba=e, katalog_id=katalog.id)
    cil = f"/zakazky/{zakazka_id}#polozky-material" if zakazka_id else "/cenik"
    return _presmeruj(cil, souhrn.text)


def _upravena_mnozstvi(form, vybrane: list[int]) -> dict[int, str]:
    """Stránka Přidat z dodacího listu LKQ (#263): množství předvyplněné z listu lze upravit (mnozstvi_<id>)."""
    return {v: str(form.get(f"mnozstvi_{v}")).strip() for v in vybrane if str(form.get(f"mnozstvi_{v}") or "").strip()}


# ---- #246: dodací listy a ceny přímo z API LKQ

@router.post("/cenik/import/lkq/nove", response_class=HTMLResponse)
async def import_lkq_nove(request: Request, db: DB):
    """Tlačítko Zkontrolovat nové: stáhne z LKQ jen dodací listy, které ještě nejsou uložené."""
    form = await request.form()
    zakazka_id, katalog_id = _id_zakazky(form.get("zakazka_id")), form.get("katalog_id")
    try:
        vysledek = lkq_polozky.zkontroluj_nove(db, lkq_api.Pristup.z_nastaveni(nastaveni.nacti(db)))
    except ChybaValidace as e:
        return _stranka_importu(request, db, zakazka_id, chyba=e, katalog_id=katalog_id)
    return _stranka_importu(request, db, zakazka_id, katalog_id=katalog_id, lkq_zprava=vysledek.text)


@router.post("/cenik/import/lkq", response_class=HTMLResponse)
async def import_lkq_polozky(request: Request, db: DB):
    """Import zaškrtnutých uložených položek z LKQ do ceníku, případně do zakázky."""
    form = await request.form()
    zakazka_id = _id_zakazky(form.get("zakazka_id"))
    katalog = katalogy.podle_id(db, form.get("katalog_id")) if form.get("katalog_id") else _katalog(request, db)
    ids = [int(v) for v in form.getlist("lkq_vybrano") if str(v).isdigit()]
    try:
        souhrn = lkq_polozky.importuj(db, ids, zakazka_id, katalog_id=katalog.id, mnozstvi=_upravena_mnozstvi(form, ids))
    except ChybaValidace as e:
        db.rollback()
        return _stranka_importu(request, db, zakazka_id, chyba=e, katalog_id=katalog.id)
    return _presmeruj(f"/zakazky/{zakazka_id}#polozky-material" if zakazka_id else "/cenik", souhrn.text)


@router.get("/lkq/cena", response_class=HTMLResponse)
def lkq_cena(request: Request, db: DB, kod: str = "", sazba_dph: str = ""):
    """HTMX: aktuální ceny a sklad dílu u LKQ v tabulce cen karty materiálu (#246, #254).
    Doporučená prodejní cena s DPH se dopočítá podle sazby DPH z karty (bez sazby 21 %)."""
    cas = datetime.now(lkq_api.ZONA).strftime("%H:%M")
    try:
        c = lkq_api.cena(lkq_api.Pristup.z_nastaveni(nastaveni.nacti(db)), cisty_text(kod) or "")
    except ChybaValidace as e:
        return _stranka(request, "_lkq_cena.html", c=None, chyba=e, cas=cas)
    try:
        sazba = Decimal(str(sazba_dph).replace(",", ".").replace(" ", "")) if str(sazba_dph).strip() else Decimal("21")
    except InvalidOperation:
        sazba = Decimal("21")
    moc_s_dph = (c.moc * (1 + sazba / 100)).quantize(Decimal("0.01")) if c.moc is not None else None
    return _stranka(request, "_lkq_cena.html", c=c, chyba=None, cas=cas, moc_s_dph=moc_s_dph)


@router.get("/cenik/vyber", response_class=HTMLResponse)
def cenik_vyber(request: Request, db: DB, q: str = "", zakazka_id: int = 0, typ: str = "",
                zdroj: str = "", od: int = 0):
    """Výsledky hledání při přidávání materiálu nebo práce do zakázky."""
    q = cisty_text(q) or ""
    if zdroj == HISTORIE and zakazka_id:
        zakazka = zakazky.ziskej(db, zakazka_id)
        return _stranka(request, "_historie_vysledky.html", q=q, zakazka=zakazka,
                        radky_historie=polozky.historie_vozidla(db, zakazka, q), nast=nastaveni.nacti(db))
    typ = _typ_ceniku(typ)
    return _stranka(request, "_cenik_vyber_vysledky.html", q=q, typ_okna=typ,
                    **_vysledky_ceniku(db, q, typ, _katalog(request, db), od=min(max(od, 0), 1_000_000)), nast=nastaveni.nacti(db))


@router.get("/cenik/nova", response_class=HTMLResponse)
def cenik_nova(request: Request, db: DB, typ: str = "material"):
    typ = typ if typ in TypPolozky.VSECHNY else TypPolozky.MATERIAL
    return _formular_ceniku(request, db, None, _nova_polozka_ceniku(db, typ))


@router.get("/prace/nova", response_class=HTMLResponse)
def prace_nova(request: Request, db: DB):
    return _formular_ceniku(request, db, None, _nova_polozka_ceniku(db, TypPolozky.PRACE))


@router.post("/cenik/nova", response_class=HTMLResponse)
@router.post("/prace/nova", response_class=HTMLResponse)
async def cenik_nova_uloz(request: Request, db: DB):
    data = await _formular(request)
    if request.url.path.startswith("/prace"):
        data["typ"] = TypPolozky.PRACE
    elif not data.get("typ"):
        data["typ"] = TypPolozky.MATERIAL
    try:
        nova = cenik.vytvor(db, _data_ceniku(data))
    except ChybaValidace as e:
        db.rollback()
        return _formular_ceniku(request, db, None, data, e)
    typ = data.get("typ", "material")
    adresa = _adresa_ceniku(nova.typ)
    if data.get("dalsi"):
        return _presmeruj(f"{adresa}/nova", f"Uloženo: {nova.nazev}")
    # nová položka: seznam vyfiltrovaný na ni a řádek zvýrazněný (jinak by byla někde v abecedě)
    seznam = f"{adresa}?q={quote(nova.nazev)}&zvyraznit={nova.id}"
    return _presmeruj(seznam, f"Položka ceníku „{nova.nazev}“ uložena.")


@router.get("/cenik/{polozka_id}/upravit", response_class=HTMLResponse)
@router.get("/prace/{polozka_id}/upravit", response_class=HTMLResponse)
def cenik_upravit(request: Request, db: DB, polozka_id: int, z_ceniku: str = "", q: str = ""):
    karta = cenik.ziskej(db, polozka_id)
    if z_ceniku.isdigit() and not _navrat(request):
        navrat = f"/zakazky/{z_ceniku}/cenik?" + urlencode({"typ": karta.typ, "q": q})
        return _presmeruj(f"{_adresa_ceniku(karta.typ)}/{polozka_id}/upravit?" + urlencode({"zpet": navrat}))
    return _karta_ceniku(request, db, karta)


@router.post("/cenik/{polozka_id}/upravit", response_class=HTMLResponse)
@router.post("/prace/{polozka_id}/upravit", response_class=HTMLResponse)
async def cenik_upravit_uloz(request: Request, db: DB, polozka_id: int):
    data = await _formular(request)
    radek_id = int(data["radek"]) if cisty_text(data.get("radek", "")) else None
    hodnoty = _data_ceniku(data) | {"aktivni": data.get("aktivni", "")}
    try:
        if radek_id is not None:
            radek = polozky.uprav_s_cenikem(db, radek_id, polozka_id, hodnoty)
            return _presmeruj(f"/zakazky/{radek.zakazka_id}#polozky",
                              zprava=f"Položka „{radek.nazev}“ uložena v ceníku i na zakázce.")
        polozka = cenik.uprav(db, polozka_id, hodnoty)
    except ChybaValidace as e:
        db.rollback()
        radek = polozky.ziskej(db, radek_id) if radek_id is not None else None
        return _formular_ceniku(request, db, cenik.ziskej(db, polozka_id), data, e, radek=radek)
    # #268: zpět do seznamu, odkud se karta otevřela (hledání, řazení, stránka) a uložený řádek zvýrazněný
    adresa = _adresa_ceniku(polozka.typ)
    navrat = _navrat(request)
    if navrat and urlsplit(navrat).path == adresa:
        parametry = dict(parse_qsl(urlsplit(navrat).query)) | {"zvyraznit": str(polozka_id)}
        navrat = f"{adresa}?{urlencode(parametry)}"
    return _presmeruj(navrat or adresa, "Položka ceníku uložena.")


def _navrat_po_smazani(zpet: str) -> str:
    """Kam po smazání: jen na seznam ceníku/práce (zachová hledání a filtr).

    Ze stránky úpravy (etapa 6, #268) přijde adresa té stránky; po smazání
    by vedla na „Nenalezeno“, proto se použije její vlastní `zpet`, pokud míří na seznam.
    """
    for _ in range(2):
        cast = urlsplit(bezpecny_navrat(zpet) or "")
        if cast.path in ("/cenik", "/prace"):
            return f"{cast.path}?{cast.query}" if cast.query else cast.path
        zpet = dict(parse_qsl(cast.query)).get("zpet", "")
    return ""


@router.post("/cenik/{polozka_id}/smazat")
@router.post("/prace/{polozka_id}/smazat")
async def cenik_smazat(request: Request, db: DB, polozka_id: int):
    """Smazání z ceníku; `zpet` = adresa seznamu, odkud se okno otevřelo (zachová hledání a filtr)."""
    data = await _formular(request)
    polozka = cenik.ziskej(db, polozka_id)
    nazev, adresa = polozka.nazev, _adresa_ceniku(polozka.typ)
    cenik.smaz(db, polozka_id)
    return _presmeruj(_navrat_po_smazani(data.get("zpet") or "") or adresa, f"Položka ceníku „{nazev}“ smazána.")
