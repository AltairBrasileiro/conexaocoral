"""Variáveis disponíveis em todos os templates da interface web."""
from __future__ import annotations

from django.http import HttpRequest


def navegacao(request: HttpRequest) -> dict:
    """
    ``tem_painel``: mostra a aba "Painel" (admin, embaixador ou membro com cargo).
    ``pedidos_pendentes``: pedidos de entrada que a pessoa pode responder (número na aba).
    """
    usuario = getattr(request, "user", None)
    if not (usuario and usuario.is_authenticated):
        return {}
    from core.repositories import SolicitacaoMembroRepository
    from web.views import tem_painel  # import tardio: evita ciclo views ↔ settings na carga

    if not tem_painel(usuario):
        return {"tem_painel": False}
    return {
        "tem_painel": True,
        "pedidos_pendentes": SolicitacaoMembroRepository().pendentes_que_responde(usuario).count(),
    }
