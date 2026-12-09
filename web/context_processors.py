"""Variáveis disponíveis em todos os templates da interface web."""
from __future__ import annotations

from django.http import HttpRequest

# Telas de "vitrine" onde o coração do Apoie aparece.
TELAS_COM_CORACAO = frozenset({"inicio", "consulados", "consulado", "evento", "partidas", "aliados", "bolao"})


def navegacao(request: HttpRequest) -> dict:
    """
    ``tem_painel``: mostra a aba "Painel" (admin, embaixador ou membro com cargo).
    ``pedidos_pendentes``: pedidos de entrada que a pessoa pode responder (número na aba).
    ``tem_inicio``: mostra a aba "Início" (Meu consulado) para quem participa de algum consulado.
    ``mostra_coracao``: coração flutuante do "Apoie" só nas telas de vitrine (não em formulários,
    painel ou administração).
    """
    usuario = getattr(request, "user", None)
    if not (usuario and usuario.is_authenticated):
        return {}
    from core.repositories import SolicitacaoMembroRepository
    from web.views import tem_painel  # import tardio: evita ciclo views ↔ settings na carga
    from web.views_inicio import participa_de_consulado

    rota = getattr(getattr(request, "resolver_match", None), "url_name", None)
    contexto = {
        "tem_inicio": participa_de_consulado(usuario),
        "mostra_coracao": rota in TELAS_COM_CORACAO,
    }
    if not tem_painel(usuario):
        return {**contexto, "tem_painel": False}
    return {
        **contexto,
        "tem_painel": True,
        "pedidos_pendentes": SolicitacaoMembroRepository().pendentes_que_responde(usuario).count(),
    }
