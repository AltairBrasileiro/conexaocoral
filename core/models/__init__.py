"""
Pacote de models.

Todos os models são reexportados aqui para que o Django os descubra
(``core.models``) e para permitir ``from core.models import Consulado``.
"""
from core.models.aliado import Aliado
from core.models.bolao import BolaoConsulado, LembreteBolao, PalpiteBolao, PremioBolao
from core.models.carona import Carona, ReservaCarona
from core.models.choices import CategoriaAliado, MandoCampo, StatusAprovacao, TipoUsuario
from core.models.consulado import Consulado, FotoConsulado, MembroConsulado, SolicitacaoMembro
from core.models.evento import Evento, FotoEvento, PresencaEvento
from core.models.partida import Partida
from core.models.reporte import Reporte
from core.models.token_whitelist import TokenWhitelist
from core.models.usuario import Usuario

__all__ = [
    "Aliado",
    "Carona",
    "CategoriaAliado",
    "Consulado",
    "Evento",
    "FotoConsulado",
    "FotoEvento",
    "LembreteBolao",
    "MandoCampo",
    "MembroConsulado",
    "BolaoConsulado",
    "PalpiteBolao",
    "Partida",
    "PremioBolao",
    "PresencaEvento",
    "Reporte",
    "ReservaCarona",
    "SolicitacaoMembro",
    "StatusAprovacao",
    "TipoUsuario",
    "TokenWhitelist",
    "Usuario",
]
