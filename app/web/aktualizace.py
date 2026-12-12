"""Sekce Aktualizace v Nastavení (HTMX blok #aktualizace)."""
from fastapi import APIRouter, Form, Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import PlainTextResponse

from app.services import aktualizace as akt
from app.web.sablony import templates
from app.zaznam import log

router = APIRouter(prefix="/nastaveni/aktualizace")
CEKANI_NA_RESTART = "Aplikace se přepíná na předchozí verzi. Počkejte na restart."


class OchranaNavratu:
    """Při obnově nesmí jiný požadavek zapsat data mezi zálohu a restart."""

    def __init__(self, app):
        self.app = app
        self.pozadavky = 0
        self.obnova = False

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] == "/nastaveni/aktualizace/spusteno":
            await self.app(scope, receive, send)
            return
        if self.obnova:
            await PlainTextResponse(CEKANI_NA_RESTART, status_code=503)(scope, receive, send)
            return
        # MCP GET je jen stream pro odpovědi. Může zůstat otevřený až do restartu.
        sledovat = not (scope["method"] == "GET" and scope["path"].rstrip("/") == "/mcp")
        if sledovat:
            self.pozadavky += 1
        scope.setdefault("state", {})["ochrana_navratu"] = self
        try:
            await self.app(scope, receive, send)
        finally:
            if sledovat:
                self.pozadavky -= 1


def _blok(request: Request, s: akt.Stav | None = None, chyba: str = "", hlaseni: str = "", ceka_na: str = ""):
    if s is None:
        try:
            s = akt.stav()
        except akt.ChybaAktualizace as e:
            s, chyba = akt.Stav(kanal=akt.kanal(), git=False), chyba or str(e)
    return templates.TemplateResponse(request, "_aktualizace.html", {
        "s": s, "chyba": chyba, "hlaseni": hlaseni, "ceka_na": ceka_na, "kanaly": akt.KANALY,
        "spusteny": akt.spusteny_commit(),
    })


@router.get("")
def blok(request: Request):
    return _blok(request)


@router.post("/zkontrolovat")
def zkontrolovat(request: Request):
    try:
        return _blok(request, akt.stav(zkontrolovat=True))
    except akt.ChybaAktualizace as e:
        log.warning("Aktualizace: %s", e)
        return _blok(request, chyba=str(e))


def _po_zmene(request: Request, nova: str, zprava: str):
    if akt.restart_mozny():
        akt.naplanuj_restart()
        return _blok(request, hlaseni=f"{zprava} Aplikace se restartuje…", ceka_na=nova[:7])
    return _blok(request, hlaseni=f"{zprava} Restartujte aplikaci, aby se změny projevily.")


@router.post("/instalovat")
def instalovat(request: Request):
    try:
        z = akt.nainstaluj()
    except akt.ChybaAktualizace as e:
        log.warning("Aktualizace: %s", e)
        return _blok(request, chyba=str(e))
    return _po_zmene(request, z["nova"], f"Nainstalováno {z['cil']} ({z['nova'][:7]}).")


@router.post("/vratit")
async def vratit(request: Request, potvrzena_aktualizace: str = Form("")):
    ochrana = request.state.ochrana_navratu
    if ochrana.pozadavky > 1:
        return _blok(request, chyba="Aplikace právě vyřizuje jiný požadavek. Zkuste návrat za chvíli.")
    ochrana.obnova = True
    hotovo = False
    try:
        z = await run_in_threadpool(akt.vrat, obnovit_db=bool(potvrzena_aktualizace),
                                    potvrzena_aktualizace=potvrzena_aktualizace)
        zprava = f"Vrácena předchozí verze ({z['predchozi'][:7]})."
        if z.get("pred_obnovou"):
            zprava += f" Databáze byla obnovena. Novější data jsou v záloze {z['pred_obnovou']}."
        hotovo = True
        return _po_zmene(request, z["predchozi"], zprava)
    except akt.ChybaAktualizace as e:
        log.warning("Aktualizace: %s", e)
        return _blok(request, chyba=str(e))
    finally:
        if not hotovo:
            ochrana.obnova = False


@router.get("/spusteno")
def spusteno():
    """Commit běžícího procesu – stránka podle něj pozná, že restart proběhl."""
    return {"commit": akt.spusteny_commit()}
