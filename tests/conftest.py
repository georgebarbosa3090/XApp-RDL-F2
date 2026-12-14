"""SDL real nos testes da Fase 2 (DBaaS em DBAAS_SERVICE_HOST/DBAAS_SERVICE_PORT); sem DBaaS, a suíte para."""
import os

import pytest


def pytest_sessionstart(session):
    from src.infrastructure.sdl_repository import SdlIndisponivel, conectar_dbaas
    try:
        conectar_dbaas()
    except SdlIndisponivel as exc:
        pytest.exit(f"testes da Fase 2 exigem o SDL do RIC: {exc}", returncode=3)


@pytest.fixture(autouse=True)
def _sdl_limpo(monkeypatch):
    monkeypatch.setenv("CARDL_SDL_NAMESPACE", f"teste-f2-ambiente-{os.getpid()}")
    yield
    from tests.sdl_real import limpar_criados
    limpar_criados()
