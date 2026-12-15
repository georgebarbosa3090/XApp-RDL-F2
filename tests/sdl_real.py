"""SDL real para os testes da Fase 2: SdlRepository no DBaaS de DBAAS_SERVICE_HOST/DBAAS_SERVICE_PORT.

Cada repositório usa um namespace próprio (``teste-f2-<uuid>``), apagado pelo ``conftest`` ao fim do teste.
Não há armazenamento em memória no lugar do SDL (Fase 1, 0fb61695).
"""
import uuid
from typing import List

from src.infrastructure.sdl_repository import SdlRepository

_criados: List[SdlRepository] = []


def registrar(repo: SdlRepository) -> SdlRepository:
    _criados.append(repo)
    return repo


def novo_sdl() -> SdlRepository:
    """Repositório no DBaaS, num namespace exclusivo deste teste."""
    return registrar(SdlRepository(namespace=f"teste-f2-{uuid.uuid4().hex[:12]}"))


def limpar_criados() -> None:
    while _criados:
        repo = _criados.pop()
        repo.clear()
        repo.close()
