"""Napojení na API dodavatele LKQ (#246): dodací listy a aktuální ceny dílů – jen čtení.

Přihlášení OAuth2 (client_credentials) klíčem a tajemstvím aplikace z vývojářského portálu LKQ; token platí
hodinu a drží se v paměti. Každý dotaz nese číslo zákazníka a pobočku z Nastavení → LKQ.
Díly se hledají jen podle přesného kódu LKQ (např. „UFI 25.011.00“), nejvýš 100 kódů v jednom dotazu.
Údaje pro přístup se nikam nezapisují (ani do Záznamu událostí).
"""
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from app.services import ChybaValidace
from app.zaznam import log

TOKEN_URL = "https://api.lkq-europe.com/vpom-oauth/token"
API_URL = "https://api.lkq-europe.com/core/orders-management/v1"
TIMEOUT = 20  # s
DAVKA_KODU = 100
ZONA = ZoneInfo("Europe/Prague")
DPH_VYCHOZI = Decimal("21")


class ChybaLkq(ChybaValidace):
    """API LKQ nejde použít (chybí nastavení, odmítnuté přihlášení, výpadek)."""


@dataclass(frozen=True)
class Pristup:
    klic: str
    tajemstvi: str
    zakaznik: str
    pobocka: str = ""

    @classmethod
    def z_nastaveni(cls, nast) -> "Pristup":
        pristup = cls(nast.lkq_klic, nast.lkq_tajemstvi, nast.lkq_zakaznik, nast.lkq_pobocka)
        if not (pristup.klic and pristup.tajemstvi and pristup.zakaznik):
            raise ChybaLkq("Napojení na LKQ není nastavené – vyplňte ho v Nastavení → LKQ.")
        return pristup

    def credentials(self) -> dict:
        udaje = {"userId": self.zakaznik, "systemName": "ISAK"}
        if self.pobocka:
            udaje["additionalParams"] = [{"type": "branch", "value": self.pobocka}]
        return udaje


def je_nastaveno(nast) -> bool:
    return bool(nast.lkq_klic and nast.lkq_tajemstvi and nast.lkq_zakaznik)


# ---------------------------------------------------------------- HTTP

_tokeny: dict[tuple[str, str], tuple[str, float]] = {}
_zamek = threading.Lock()


def _otevri(pozadavek: urllib.request.Request) -> bytes:
    """Odeslání požadavku – v testech se nahrazuje."""
    with urllib.request.urlopen(pozadavek, timeout=TIMEOUT) as odpoved:
        return odpoved.read()


def _cti_json(telo: bytes) -> dict:
    try:
        return json.loads(telo.decode("utf-8", errors="replace"))
    except ValueError as e:
        raise ChybaLkq("LKQ vrátilo nečitelnou odpověď.") from e


def _token(pristup: Pristup, znovu: bool = False) -> str:
    klic = (pristup.klic, pristup.tajemstvi)
    with _zamek:
        ulozeny = _tokeny.get(klic)
        if ulozeny and not znovu and ulozeny[1] > time.monotonic():
            return ulozeny[0]
    data = urllib.parse.urlencode({"scope": "vpom", "grant_type": "client_credentials",
                                   "client_id": pristup.klic, "client_secret": pristup.tajemstvi}).encode()
    pozadavek = urllib.request.Request(TOKEN_URL, data=data, method="POST",
                                       headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        odpoved = _cti_json(_otevri(pozadavek))
    except urllib.error.HTTPError as e:
        log.warning("LKQ: přihlášení odmítnuto (HTTP %s)", e.code)
        if e.code in (400, 401, 403):
            raise ChybaLkq("LKQ odmítlo přihlášení – zkontrolujte klíč a tajemství v Nastavení → LKQ.") from e
        raise ChybaLkq(f"LKQ vrátilo při přihlášení chybu {e.code}.") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        log.warning("LKQ: neodpovídá (%s)", type(e).__name__)
        raise ChybaLkq("LKQ neodpovídá – zkontrolujte připojení k internetu, nebo to zkuste později.") from e
    token = odpoved.get("access_token")
    if not token:
        raise ChybaLkq("LKQ nevrátilo přihlašovací token.")
    platnost = int(odpoved.get("expires_in") or 3600)
    with _zamek:
        _tokeny[klic] = (token, time.monotonic() + max(platnost - 120, 60))
    return token


def _post(pristup: Pristup, cesta: str, telo: dict) -> dict:
    data = json.dumps({"credentials": pristup.credentials(), **telo}).encode()
    for pokus in (1, 2):
        pozadavek = urllib.request.Request(
            API_URL + cesta, data=data, method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json",
                     "Authorization": "Bearer " + _token(pristup, znovu=pokus == 2)})
        try:
            odpoved = _cti_json(_otevri(pozadavek))
        except urllib.error.HTTPError as e:
            if e.code == 401 and pokus == 1:  # token vypršel dřív – jednou znovu přihlásit
                continue
            log.warning("LKQ: %s vrátilo HTTP %s", cesta.split("/")[1], e.code)
            if e.code in (401, 403):
                raise ChybaLkq("LKQ odmítlo přístup – zkontrolujte číslo zákazníka a pobočku v Nastavení → LKQ.") from e
            if e.code == 404:
                raise ChybaLkq("LKQ záznam nenašlo.") from e
            raise ChybaLkq(f"LKQ vrátilo chybu {e.code}.") from e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            log.warning("LKQ: neodpovídá (%s)", type(e).__name__)
            raise ChybaLkq("LKQ neodpovídá – zkontrolujte připojení k internetu, nebo to zkuste později.") from e
        chyby = (odpoved.get("metadata") or {}).get("errors") or []
        if chyby and not odpoved.get("response"):
            log.warning("LKQ: %s vrátilo chybu %s", cesta.split("/")[1], chyby[0].get("code", ""))
            raise ChybaLkq("LKQ dotaz odmítlo: " + str(chyby[0].get("message") or chyby[0])[:200])
        return odpoved.get("response") or {}
    raise ChybaLkq("LKQ odmítlo přihlášení.")  # pragma: no cover – druhý pokus vždy skončí výše


# ---------------------------------------------------------------- pomocné převody

def _desetinne(hodnota) -> Decimal | None:
    if hodnota is None or hodnota == "":
        return None
    try:
        return Decimal(str(hodnota))
    except InvalidOperation:
        return None


def _datum(text: str | None) -> str:
    """'2026-12-04T10:39:23Z' → '04.12.2026' v místním čase."""
    if not text:
        return ""
    try:
        cas = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text[:10]
    if cas.tzinfo is None:
        cas = cas.replace(tzinfo=timezone.utc)
    return cas.astimezone(ZONA).strftime("%d.%m.%Y")


def _sazba(bez: Decimal | None, s: Decimal | None) -> Decimal:
    """Sazba DPH z ceny bez a s DPH zaokrouhlená na běžnou sazbu (21 / 12 / 0)."""
    if not bez or s is None:
        return DPH_VYCHOZI
    procent = (s / bez - 1) * 100
    return min((Decimal("21"), Decimal("12"), Decimal("0")), key=lambda x: abs(x - procent))


# ---------------------------------------------------------------- dodací listy

def _cas(text: str | None) -> datetime | None:
    """'2026-12-04T10:39:23Z' → místní čas bez časové zóny (jak ho ukládá databáze)."""
    if not text:
        return None
    try:
        cas = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if cas.tzinfo is None:
        cas = cas.replace(tzinfo=timezone.utc)
    return cas.astimezone(ZONA).replace(tzinfo=None)


@dataclass
class ListLkq:
    cislo: str
    datum: str
    bez_dph: Decimal | None
    s_dph: Decimal | None
    cas: datetime | None = None


def dodaci_listy(pristup: Pristup, dni: int = 30, ted: datetime | None = None) -> list[ListLkq]:
    """Dodací listy za posledních `dni` dní, nejnovější nahoře."""
    ted = ted or datetime.now(timezone.utc)
    od = (ted - timedelta(days=dni)).strftime("%Y-%m-%dT00:00:00.000Z")
    do = ted.strftime("%Y-%m-%dT23:59:59.000Z")
    vysledek, posun = [], 0
    while True:
        odpoved = _post(pristup, "/delivery-notes", {"from": od, "to": do, "offset": posun, "limit": 100})
        data = odpoved.get("data") or []
        for z in data:
            vysledek.append(ListLkq(str(z.get("number") or ""), _datum(z.get("createDate")),
                                    _desetinne(z.get("totalAmount")), _desetinne(z.get("totalAmountInclVat")),
                                    _cas(z.get("createDate"))))
        posun += len(data)
        if not data or posun >= int(odpoved.get("total") or 0) or posun >= 1000:
            break
    vysledek.sort(key=lambda x: (x.cas or datetime.min, x.cislo), reverse=True)
    return vysledek


def dily_detailu(radky: list[dict]) -> list:
    """Řádky detailu listu → `DilListu` bez MOC. Vynechá řádky bez kódu (např. olověná přirážka)
    a vrácené zboží (záporné množství) – do ceníku ani do zakázky nepatří."""
    from app.services.import_lkq import DilListu
    dily = []
    for r in radky:
        kod = str((r.get("productId") or {}).get("id") or "").strip()
        mnozstvi = _desetinne(r.get("quantity")) or Decimal("1")
        if not kod or mnozstvi <= 0:
            continue
        # netPrice / grossPrice jsou ceny za celý řádek (ověřeno proti PDF a součtu listu) – na kus se dělí množstvím
        radek_bez, radek_s = _desetinne(r.get("netPrice")), _desetinne(r.get("grossPrice"))
        nakup = (radek_bez / mnozstvi).quantize(Decimal("0.0001")) if radek_bez is not None else Decimal("0")
        dily.append(DilListu(kod=kod, nazev=" ".join(str(r.get("description") or r.get("productDescription") or kod).split()),
                             mnozstvi=mnozstvi, nakup=nakup, moc=None, dph=_sazba(radek_bez, radek_s)))
    return dily


def detail_listu(pristup: Pristup, cislo: str) -> dict:
    cislo = (cislo or "").strip()
    if not cislo.isdigit():
        raise ChybaLkq("Neplatné číslo dodacího listu.")
    return _post(pristup, f"/delivery-notes/{cislo}", {})


def dodaci_list(pristup: Pristup, cislo: str):
    """Detail dodacího listu jako `import_lkq.DodaciList` – pro stejný náhled a import jako u souboru.
    Doporučená prodejní cena (MOC) se doplní z aktuálních cen LKQ; když ji LKQ nemá, cena v ceníku zůstane."""
    from app.services.import_lkq import DodaciList
    cislo = (cislo or "").strip()
    if not cislo.isdigit():
        raise ChybaLkq("Neplatné číslo dodacího listu.")
    odpoved = _post(pristup, f"/delivery-notes/{cislo}", {})
    radky = odpoved.get("lines") or []
    dily = dily_detailu(radky)
    moc = {k: c.moc for k, c in ceny(pristup, [d.kod for d in dily]).items()} if dily else {}
    for d in dily:
        d.moc = moc.get(d.kod)
    if not dily:
        raise ChybaLkq(f"Dodací list {cislo} nemá u LKQ žádné díly.")
    bez = sum((_desetinne(r.get("netPrice")) or Decimal("0") for r in radky), Decimal("0"))
    s = sum((_desetinne(r.get("grossPrice")) or Decimal("0") for r in radky), Decimal("0"))
    return DodaciList(cislo=str(odpoved.get("number") or cislo), datum=_datum(odpoved.get("createDate")),
                      dodavatel="LKQ", bez_dph=bez.quantize(Decimal("0.01")), s_dph=s.quantize(Decimal("0.01")),
                      dily=dily)


# ---------------------------------------------------------------- ceny

@dataclass
class CenaLkq:
    kod: str
    nakup: Decimal | None        # vaše nákupní cena bez DPH
    nakup_s_dph: Decimal | None
    moc: Decimal | None          # doporučená prodejní cena bez DPH
    sklad_pobocka: int | None    # kusy na vaší pobočce (None = pobočka neznámá)
    sklad_celkem: int


def _cena_z_dat(z: dict, pobocka: str) -> CenaLkq:
    ceny_typy = {c.get("type"): _desetinne(c.get("value")) for c in z.get("prices") or []}
    sklady = z.get("stocks") or []
    celkem = z.get("totalStock")
    if celkem is None:
        celkem = sum(int(s.get("quantity") or 0) for s in sklady)
    na_pobocce = None
    if pobocka:
        na_pobocce = sum(int(s.get("quantity") or 0) for s in sklady if str(s.get("warehouseId")) == pobocka)
    return CenaLkq(kod=str((z.get("productId") or {}).get("id") or ""), nakup=ceny_typy.get("Net"),
                   nakup_s_dph=ceny_typy.get("Gross"), moc=ceny_typy.get("NetRetail"),
                   sklad_pobocka=na_pobocce, sklad_celkem=int(celkem or 0))


def ceny(pristup: Pristup, kody: list[str]) -> dict[str, CenaLkq]:
    """Aktuální ceny a sklad podle přesných kódů LKQ; neznámé kódy ve výsledku chybí."""
    jedinecne = list(dict.fromkeys(k.strip() for k in kody if k and k.strip()))
    vysledek: dict[str, CenaLkq] = {}
    for i in range(0, len(jedinecne), DAVKA_KODU):
        davka = jedinecne[i:i + DAVKA_KODU]
        odpoved = _post(pristup, "/products", {"ids": [{"type": "ISAK", "id": k} for k in davka],
                                               "queryOption": "Advanced"})
        for z in odpoved.get("data") or []:
            cena = _cena_z_dat(z, pristup.pobocka)
            if cena.kod:
                vysledek[cena.kod] = cena
    return vysledek


def cena(pristup: Pristup, kod: str) -> CenaLkq:
    kod = (kod or "").strip()
    if not kod:
        raise ChybaLkq("Nejdřív vyplňte kód dílu.")
    nalezene = ceny(pristup, [kod])
    for k, c in nalezene.items():
        if k.replace(" ", "").upper() == kod.replace(" ", "").upper():
            return c
    raise ChybaLkq(f"Díl „{kod}“ LKQ nezná. Kód musí být přesně jako u LKQ, se zkratkou výrobce (např. UFI 25.011.00).")


def over_spojeni(pristup: Pristup) -> str:
    """Zkouška přihlášení a čtení: počet dodacích listů za 30 dní."""
    _token(pristup, znovu=True)
    listy = dodaci_listy(pristup, 30)
    return f"Spojení s LKQ funguje. Dodacích listů za posledních 30 dní: {len(listy)}."
