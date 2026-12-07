"""#252: restart po aktualizaci nesmí uvíznout na otevřeném dlouhém spojení (např. MCP klient)."""
import signal
import socket
import subprocess
import sys
import textwrap
import time
from pathlib import Path

from app.services import aktualizace as akt

KOREN = Path(__file__).resolve().parents[1]


def _volny_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _pripoj(port: int, cesta: str) -> socket.socket:
    s = socket.create_connection(("127.0.0.1", port), timeout=5)
    s.sendall(f"GET {cesta} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode())
    return s


def test_restart_se_dokonci_i_s_otevrenym_dlouhym_spojenim(tmp_path):
    (tmp_path / "zkusebni_app.py").write_text(textwrap.dedent("""
        import asyncio
        from fastapi import FastAPI
        from fastapi.responses import StreamingResponse
        from app.services import aktualizace as akt

        app = FastAPI()

        @app.get("/proud")
        async def proud():
            async def nikdy_nekonci():
                yield b"start\\n"
                while True:
                    await asyncio.sleep(0.2)
            return StreamingResponse(nikdy_nekonci())

        @app.get("/restart")
        def restart():
            akt.naplanuj_restart(za=0.1, vynutit_po=1.0, natvrdo_po=30.0)
            return {"ok": True}
    """))
    port = _volny_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "zkusebni_app:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=tmp_path, env={"PYTHONPATH": f"{tmp_path}:{KOREN}", "PATH": "/usr/bin:/bin"},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.1)
        proud = _pripoj(port, "/proud")
        assert b"start" in proud.recv(4096) or b"start" in proud.recv(4096)
        _pripoj(port, "/restart").recv(4096)
        zacatek = time.monotonic()
        proc.wait(timeout=15)
        # skončil díky vynucenému ukončení (SIGINT po 1 s), ne až pojistkou natvrdo po 30 s
        assert time.monotonic() - zacatek < 10
        proud.close()
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def test_restart_bez_odezvy_ukonci_proces_natvrdo(monkeypatch):
    udalosti = []

    class Konec(Exception):
        pass

    def natvrdo(kod):
        udalosti.append(("exit", kod))
        raise Konec

    class Vlakno:
        def __init__(self, target, name, daemon):
            assert daemon is True  # vlákno nesmí bránit ukončení procesu
            self.target = target

        def start(self):
            try:
                self.target()
            except Konec:
                pass

    monkeypatch.setattr(akt.os, "kill", lambda pid, sig: udalosti.append(("signal", sig)))
    monkeypatch.setattr(akt.os, "_exit", natvrdo)
    monkeypatch.setattr(akt.time, "sleep", lambda s: udalosti.append(("cekej", s)))
    monkeypatch.setattr(akt.threading, "Thread", Vlakno)
    akt.naplanuj_restart(za=1.5)
    assert udalosti == [("cekej", 1.5), ("signal", signal.SIGTERM), ("cekej", akt.VYNUTIT_PO),
                        ("signal", signal.SIGINT), ("cekej", akt.NATVRDO_PO), ("exit", 1)]
