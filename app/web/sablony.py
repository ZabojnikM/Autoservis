"""Jinja2 šablony a filtry pro český formát."""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import quote, urlencode, urlsplit

from fastapi.templating import Jinja2Templates

from app import config
from app.models import STAVY_PALIVA, FormaUhrady, StavZakazky, TypDokladu, TypPolozky
from app.services.strankovani import VELIKOST_STRANKY

templates = Jinja2Templates(directory=config.TEMPLATES_DIR)


def _datum(hodnota) -> str:
    if not hodnota:
        return ""
    if isinstance(hodnota, (date, datetime)):
        return hodnota.strftime("%d.%m.%Y")
    return str(hodnota)


def _datumcas(hodnota) -> str:
    if not hodnota:
        return ""
    return hodnota.strftime("%d.%m.%Y %H:%M")


def _cislo(hodnota) -> str:
    if hodnota is None or hodnota == "":
        return ""
    return f"{int(hodnota):,}".replace(",", " ")


def _penize(hodnota) -> str:
    """Decimal('1234.5') → '1 234,50'"""
    if hodnota is None or hodnota == "":
        return ""
    try:
        hodnota = Decimal(hodnota)
    except (InvalidOperation, ValueError, TypeError):
        return str(hodnota)
    return f"{hodnota:,.2f}".replace(",", " ").replace(".", ",")


def _mnozstvi(hodnota) -> str:
    """Decimal('1.500') → '1,5'"""
    if hodnota is None or hodnota == "":
        return ""
    try:
        cislo = Decimal(hodnota)
    except (InvalidOperation, ValueError, TypeError):
        return str(hodnota)  # neplatný vstup z formuláře ukážeme, jak byl zadán
    text = f"{cislo:f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(".", ",")


def _psc(hodnota) -> str:
    """'11000' → '110 00' (jiný tvar nechá, jak je)."""
    text = (str(hodnota) if hodnota else "").replace(" ", "")
    return f"{text[:3]} {text[3:]}" if len(text) == 5 and text.isdigit() else (hodnota or "")


def _iso(hodnota) -> str:
    """Pro <input type=date>."""
    if isinstance(hodnota, (date, datetime)):
        return hodnota.strftime("%Y-%m-%d")
    return hodnota or ""


def _datum_pole(hodnota, cas: bool = False) -> str:
    """Hodnota textového pole s datem (#94): 20.11.2026, s časem 20.11.2026 14:30.
    Přijme date/datetime i ISO text; jiný text (co uživatel napsal) vrátí beze změny."""
    if hodnota is None or hodnota == "":
        return ""
    if isinstance(hodnota, str):
        try:
            hodnota = datetime.fromisoformat(hodnota) if cas or "T" in hodnota else date.fromisoformat(hodnota)
        except ValueError:
            return hodnota
    if isinstance(hodnota, datetime):
        return hodnota.strftime("%d.%m.%Y %H:%M" if cas else "%d.%m.%Y")
    return hodnota.strftime("%d.%m.%Y")


def _url_s(request, **zmeny) -> str:
    """Adresa aktuální stránky se změněnými parametry (None / '' parametr odebere).
    Např. url_s(request, razeni='-spz', od=None) – pro řazení a načítání dalších řádků seznamu."""
    parametry = dict(request.query_params)
    for klic, hodnota in zmeny.items():
        if hodnota is None or hodnota == "":
            parametry.pop(klic, None)
        else:
            parametry[klic] = str(hodnota)
    return request.url.path + ("?" + urlencode(parametry) if parametry else "")


def _material_prvni(radky) -> list:
    """Řádky zakázky / dokladu: nejdřív materiál, pak práce; uvnitř typu pořadí zadání."""
    return sorted(radky, key=lambda r: 0 if r.typ == TypPolozky.MATERIAL else 1)


def bezpecny_navrat(zpet) -> str | None:
    """#268: adresa pro návrat (Zrušit / Uložit) – jen cesta uvnitř aplikace, nic ven."""
    zpet = (zpet or "").strip()
    if not zpet.startswith("/") or zpet.startswith("//") or "\\" in zpet or any(ord(c) < 32 for c in zpet):
        return None
    return zpet


def _s_navratem(url: str, navrat) -> str:
    """#268: adresa formuláře s parametrem `zpet` (odeslání i chyba si návrat podrží)."""
    navrat = bezpecny_navrat(navrat)
    if not navrat:
        return url
    return f"{url}{'&' if '?' in url else '?'}zpet={quote(navrat, safe='/')}"


def _adresa_radku_v_seznamu(request, id_radku: int, stranka, **filtry) -> str:
    """Adresa seznamu včetně výběru řádku a dávky, ve které byl načtený."""
    nacteno = stranka.do if stranka.do > VELIKOST_STRANKY else None
    return _url_s(request, od=None, vse_radky=None, nacteno=nacteno, vybrat=id_radku, **filtry)


def _odkaz_na_detail(request, id_radku: int, stranka, **filtry) -> str:
    cil = f"{request.url.path}/{id_radku}"
    return _s_navratem(cil, _adresa_radku_v_seznamu(request, id_radku, stranka, **filtry))


_EVIDENCE = {"zakazky", "vozidla", "zakaznici", "faktury", "prijem"}


def _cil_zpet_z_detailu(navrat: str | None, aktualni: str, seznam: str) -> str:
    """Přijme seznam, hledání nebo kartu v evidenci, ze které se otevřel detail."""
    if not navrat:
        return seznam
    cesta = urlsplit(navrat).path
    if cesta == aktualni:
        return seznam
    sekce, oddelovac, detail = cesta[1:].partition("/")
    if cesta == "/hledat":
        return navrat
    if sekce not in _EVIDENCE:
        return seznam
    if not oddelovac:
        return navrat
    if sekce == "prijem":
        return navrat if detail and "/" not in detail else seznam
    return navrat if detail.isascii() and detail.isdecimal() else seznam


templates.env.globals["odkaz_na_detail"] = _odkaz_na_detail
templates.env.globals["adresa_radku_v_seznamu"] = _adresa_radku_v_seznamu
templates.env.globals["cil_zpet_z_detailu"] = _cil_zpet_z_detailu
templates.env.globals["url_s"] = _url_s
templates.env.globals["velikost_stranky"] = VELIKOST_STRANKY
templates.env.filters["s_navratem"] = _s_navratem
templates.env.filters["material_prvni"] = _material_prvni
templates.env.filters["datum"] = _datum
templates.env.filters["datumcas"] = _datumcas
templates.env.filters["cislo"] = _cislo
templates.env.filters["iso"] = _iso
templates.env.filters["datum_pole"] = _datum_pole
templates.env.filters["penize"] = _penize
templates.env.filters["mnozstvi"] = _mnozstvi
templates.env.filters["psc"] = _psc


def _polozek(pocet) -> str:
    """3 → '3 položky' (1 položka, 2–4 položky, 0 a 5+ položek)."""
    n = int(pocet or 0)
    return f"{n} " + ("položka" if n == 1 else "položky" if 2 <= n <= 4 else "položek")


templates.env.filters["polozek"] = _polozek


def _pomlcka(hodnota):
    """Prázdná hodnota v seznamu → jednotná tlumená pomlčka (#57); jinak hodnota (escapovaná)."""
    from markupsafe import Markup, escape
    if hodnota is None or (isinstance(hodnota, str) and not hodnota.strip()):
        return Markup('<span class="prazdne">—</span>')
    return escape(hodnota)


templates.env.filters["pomlcka"] = _pomlcka


def _bez_poznamky_importu(text) -> str:
    """#127: z poznámky dokladu vynechá řádky s interní poznámkou importu (na tisk nepatří)."""
    from app.importers.stary_system import POZNAMKA_IMPORTU
    radky = [r for r in (text or "").splitlines() if r.strip() != POZNAMKA_IMPORTU]
    return "\n".join(radky).strip()


templates.env.filters["bez_poznamky_importu"] = _bez_poznamky_importu
templates.env.globals["StavZakazky"] = StavZakazky
templates.env.globals["TypPolozky"] = TypPolozky
templates.env.globals["TypDokladu"] = TypDokladu
templates.env.globals["FormaUhrady"] = FormaUhrady
templates.env.globals["dnes_rok"] = lambda: date.today().year
templates.env.globals["dnes"] = date.today
# #126: stav hromadného doplnění z registru (Nastavení se vykresluje z víc míst)
from app.services import registr_hromadne  # noqa: E402
templates.env.globals["registr_beh"] = registr_hromadne.stav
templates.env.globals["registr_tempo"] = registr_hromadne.TEMPO_ZA_MINUTU
templates.env.globals["STAVY_PALIVA"] = STAVY_PALIVA
templates.env.globals["APP_VERSION"] = config.APP_VERSION
# při změně CSS se změní adresa → prohlížeč nepoužije starou verzi z cache
templates.env.globals["css_verze"] = lambda: int((config.STATIC_DIR / "app.css").stat().st_mtime)
templates.env.globals["js_verze"] = lambda: int((config.STATIC_DIR / "app.js").stat().st_mtime)
