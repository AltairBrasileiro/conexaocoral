"""
Regras de negócio das partidas.

O calendário é público para quem está logado; só administradores cadastram,
editam e excluem partidas. O placar final (base dos pontos do Bolão Coral) é
lançado pelo administrador depois do início do jogo: os dois números juntos.
"""
from __future__ import annotations

from typing import Any

from django.db.models import QuerySet
from django.utils import timezone

from core.exceptions import PermissaoNegadaError, RegraNegocioError
from core.models import Partida, Usuario
from core.repositories import PartidaRepository


class PartidaService:
    def __init__(self, repositorio: PartidaRepository | None = None) -> None:
        self.repositorio = repositorio or PartidaRepository()

    def proximas_partidas(self, limite: int = 10) -> QuerySet[Partida]:
        return self.repositorio.proximas(limite)

    @staticmethod
    def _exigir_admin(usuario: Usuario) -> None:
        if not usuario.is_admin:
            raise PermissaoNegadaError("Apenas administradores gerenciam o calendário de partidas.")

    @staticmethod
    def _limpar(dados: dict[str, Any]) -> dict[str, Any]:
        for campo in ("adversario", "campeonato", "canal_transmissao"):
            if campo in dados:
                dados[campo] = (dados[campo] or "").strip()
        for campo, mensagem in (("adversario", "Informe o adversário."), ("campeonato", "Informe o campeonato.")):
            if campo in dados and not dados[campo]:
                raise RegraNegocioError(mensagem, campo=campo)
        return dados

    @staticmethod
    def _validar_placar(dados: dict[str, Any], data_hora) -> None:
        gols = (dados.get("gols_santa_cruz"), dados.get("gols_adversario"))
        if gols.count(None) == 1:
            raise RegraNegocioError(
                "Informe os gols do Santa Cruz e do adversário (ou deixe os dois em branco).", campo="gols_santa_cruz",
            )
        if gols[0] is not None and data_hora and data_hora > timezone.now():
            raise RegraNegocioError("O placar final só pode ser lançado depois do início do jogo.", campo="gols_santa_cruz")

    def criar_partida(self, admin: Usuario, **dados: Any) -> Partida:
        self._exigir_admin(admin)
        self._validar_placar(dados, dados.get("data_hora"))
        return self.repositorio.criar(**self._limpar(dados))

    def atualizar_partida(self, admin: Usuario, partida: Partida, **dados: Any) -> Partida:
        self._exigir_admin(admin)
        self._validar_placar(dados, dados.get("data_hora", partida.data_hora))
        return self.repositorio.atualizar(partida, **self._limpar(dados))

    def excluir_partida(self, admin: Usuario, partida: Partida) -> None:
        self._exigir_admin(admin)
        self.repositorio.remover(partida)
