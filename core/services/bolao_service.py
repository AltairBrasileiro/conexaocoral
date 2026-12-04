"""
Regras do Bolão Coral.

* Cada consulado tem o seu bolão, criado pelo embaixador ou por um membro com
  cargo. Até lá, a seção não abre palpites.
* Só os membros do consulado (e o embaixador) participam. Quem é membro de
  vários consulados participa do bolão de cada um, com palpites separados.
* O ranking de cada bolão considera só os participantes daquele consulado.
* Os dados dos participantes (palpites e ranking) só são vistos pelos membros
  do próprio consulado; o admin mantém o acesso para acompanhar, sem palpitar.
* Um palpite por jogo do Santa Cruz em cada bolão, que pode mudar até o início
  da partida.
* Pontuação: 3 pontos no placar exato; 1 ponto por acertar só o resultado
  (vitória, empate ou derrota do Santa Cruz).
* O placar final é lançado pela administração em Partidas; os pontos são
  calculados na hora, sem guardar nada.
* Ranking por mês (pela data do jogo): pontos e, no empate, mais placares
  exatos. Quem empata nos dois divide a posição.
* O prêmio do mês é um texto livre, opcional, escrito pelo embaixador, por um
  membro com cargo ou pelo admin.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from urllib.parse import quote

from django.conf import settings
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from core.exceptions import PermissaoNegadaError, RegraNegocioError
from core.models import BolaoConsulado, Consulado, Partida, PalpiteBolao, PremioBolao, Usuario
from core.models.bolao import GOLS_MAXIMO
from core.repositories import MembroConsuladoRepository
from core.services.aniversario_service import CORES_DAS_INICIAIS, iniciais

PONTOS_PLACAR_EXATO = 3
PONTOS_RESULTADO = 1
MESES = (
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)
MEDALHAS = ("🥇", "🥈", "🥉")


def nome_do_mes(mes: int) -> str:
    return MESES[mes - 1]


def _sinal(a: int, b: int) -> int:
    return (a > b) - (a < b)


def pontos_do_palpite(palpite: PalpiteBolao, partida: Partida) -> int | None:
    """None enquanto o placar final não foi lançado."""
    if not partida.tem_placar:
        return None
    if (palpite.gols_santa_cruz, palpite.gols_adversario) == (partida.gols_santa_cruz, partida.gols_adversario):
        return PONTOS_PLACAR_EXATO
    mesmo_resultado = _sinal(palpite.gols_santa_cruz, palpite.gols_adversario) == _sinal(
        partida.gols_santa_cruz, partida.gols_adversario,
    )
    return PONTOS_RESULTADO if mesmo_resultado else 0


@dataclass
class Colocacao:
    usuario: Usuario
    pontos: int = 0
    exatos: int = 0
    jogos: int = 0
    posicao: int = 0
    iniciais: str = ""
    cor: str = ""
    eu: bool = False
    foto: str = field(default="")

    @property
    def nome(self) -> str:
        return self.usuario.nome


class BolaoService:
    # ------------------------------------------------------------ permissões
    @staticmethod
    def eh_integrante(usuario: Usuario, consulado: Consulado) -> bool:
        """Membro do consulado ou o embaixador."""
        return consulado.aprovado and (
            consulado.responsavel_id == usuario.id
            or MembroConsuladoRepository().eh_membro(usuario, consulado.id)
        )

    @staticmethod
    def pode_organizar(usuario: Usuario, consulado: Consulado) -> bool:
        """Embaixador ou membro com cargo: quem cria o bolão do consulado."""
        return consulado.aprovado and (
            consulado.responsavel_id == usuario.id
            or MembroConsuladoRepository().tem_cargo(usuario, consulado.id)
        )

    @staticmethod
    def existe(consulado: Consulado) -> bool:
        return BolaoConsulado.objects.filter(consulado=consulado).exists()

    def pode_participar(self, usuario: Usuario, consulado: Consulado) -> bool:
        """Palpitar: só integrantes do consulado, depois que o bolão foi criado."""
        return self.existe(consulado) and self.eh_integrante(usuario, consulado)

    def pode_ver(self, usuario: Usuario, consulado: Consulado) -> bool:
        """Ver palpites e ranking: integrantes do consulado e o admin."""
        return self.pode_participar(usuario, consulado) or (
            usuario.is_admin and consulado.aprovado and self.existe(consulado)
        )

    def pode_definir_premio(self, usuario: Usuario, consulado: Consulado) -> bool:
        return self.existe(consulado) and (usuario.is_admin or self.pode_organizar(usuario, consulado))

    def criar(self, usuario: Usuario, consulado: Consulado) -> BolaoConsulado:
        if not self.pode_organizar(usuario, consulado):
            raise PermissaoNegadaError("Só o embaixador e os membros com cargo criam o Bolão Coral do consulado.")
        bolao, _ = BolaoConsulado.objects.get_or_create(consulado=consulado, defaults={"criado_por": usuario})
        return bolao

    # -------------------------------------------------------------- palpites
    @staticmethod
    def palpites_abertos(partida: Partida | None) -> bool:
        return partida is not None and partida.data_hora > timezone.now()

    @transaction.atomic
    def palpitar(
        self, usuario: Usuario, consulado: Consulado, partida: Partida, *, gols_santa_cruz, gols_adversario,
    ) -> PalpiteBolao:
        if not self.pode_participar(usuario, consulado):
            raise PermissaoNegadaError("Só os membros do consulado participam do Bolão Coral.")
        if not self.palpites_abertos(partida):
            raise RegraNegocioError("Os palpites deste jogo fecharam: a partida já começou.")
        gols = []
        for valor in (gols_santa_cruz, gols_adversario):
            try:
                numero = int(valor)
            except (TypeError, ValueError):
                raise RegraNegocioError("Informe o placar com números.") from None
            if not 0 <= numero <= GOLS_MAXIMO:
                raise RegraNegocioError(f"O placar vai de 0 a {GOLS_MAXIMO} gols.")
            gols.append(numero)
        palpite, _ = PalpiteBolao.objects.update_or_create(
            bolao=consulado.bolao, usuario=usuario, partida=partida,
            defaults={"gols_santa_cruz": gols[0], "gols_adversario": gols[1]},
        )
        return palpite

    @staticmethod
    def meu_palpite(usuario: Usuario, consulado: Consulado, partida: Partida | None) -> PalpiteBolao | None:
        if partida is None:
            return None
        return PalpiteBolao.objects.filter(bolao__consulado=consulado, usuario=usuario, partida=partida).first()

    @staticmethod
    def integrantes(consulado: Consulado) -> QuerySet[Usuario]:
        return (
            Usuario.objects.filter(is_active=True)
            .filter(Q(filiacoes__consulado=consulado) | Q(pk=consulado.responsavel_id))
            .distinct()
        )

    def palpites_do_bolao(self, consulado: Consulado) -> QuerySet[PalpiteBolao]:
        """Palpites do bolão deste consulado, só de quem ainda é integrante dele."""
        return PalpiteBolao.objects.filter(bolao__consulado=consulado, usuario__in=self.integrantes(consulado))

    def total_palpites(self, consulado: Consulado, partida: Partida | None) -> int:
        if partida is None:
            return 0
        return self.palpites_do_bolao(consulado).filter(partida=partida).count()

    # --------------------------------------------------------------- ranking
    @staticmethod
    def mes_atual() -> tuple[int, int]:
        hoje = timezone.localdate()
        return hoje.year, hoje.month

    @staticmethod
    def ler_mes(texto: str | None) -> tuple[int, int] | None:
        """"2026-11" -> (2026, 11); None se vier vazio ou inválido."""
        try:
            ano, mes = (int(p) for p in (texto or "").split("-"))
        except ValueError:
            return None
        return (ano, mes) if 2000 <= ano <= 2100 and 1 <= mes <= 12 else None

    @staticmethod
    def meses_recentes(quantidade: int = 3) -> list[tuple[int, int]]:
        """O mês atual e os anteriores, do mais antigo para o mais novo."""
        ano, mes = BolaoService.mes_atual()
        meses = []
        for _ in range(quantidade):
            meses.append((ano, mes))
            ano, mes = (ano - 1, 12) if mes == 1 else (ano, mes - 1)
        return list(reversed(meses))

    @staticmethod
    def partidas_do_mes(ano: int, mes: int) -> QuerySet[Partida]:
        fuso = timezone.get_current_timezone()
        inicio = timezone.make_aware(datetime.combine(date(ano, mes, 1), time.min), fuso)
        ultimo = calendar.monthrange(ano, mes)[1]
        fim = timezone.make_aware(datetime.combine(date(ano, mes, ultimo) + timedelta(days=1), time.min), fuso)
        return Partida.objects.filter(data_hora__gte=inicio, data_hora__lt=fim).order_by("data_hora")

    def ranking(self, consulado: Consulado, ano: int, mes: int, usuario: Usuario | None = None) -> list[Colocacao]:
        partidas = [p for p in self.partidas_do_mes(ano, mes) if p.tem_placar]
        palpites = (
            self.palpites_do_bolao(consulado).filter(partida__in=partidas)
            .select_related("usuario", "partida")
        )
        tabela: dict[int, Colocacao] = {}
        for palpite in palpites:
            linha = tabela.setdefault(palpite.usuario_id, Colocacao(usuario=palpite.usuario))
            pontos = pontos_do_palpite(palpite, palpite.partida) or 0
            linha.pontos += pontos
            linha.exatos += pontos == PONTOS_PLACAR_EXATO
            linha.jogos += 1
        lista = sorted(tabela.values(), key=lambda c: (-c.pontos, -c.exatos, c.nome.lower()))
        anterior, sem_foto = None, 0
        for indice, c in enumerate(lista, start=1):
            chave = (c.pontos, c.exatos)
            c.posicao = anterior[1] if anterior and anterior[0] == chave else indice
            anterior = (chave, c.posicao)
            c.eu = usuario is not None and c.usuario.id == usuario.id
            c.foto = c.usuario.foto_url
            if not c.foto:
                c.iniciais = iniciais(c.nome)
                c.cor = CORES_DAS_INICIAIS[sem_foto % 3]
                sem_foto += 1
        return lista

    def jogos_do_mes(self, consulado: Consulado, ano: int, mes: int) -> list[dict]:
        """Jogos já iniciados do mês, com os palpites dos membros (só aparecem depois do início)."""
        agora = timezone.now()
        jogos = []
        for partida in self.partidas_do_mes(ano, mes).filter(data_hora__lte=agora):
            palpites = [
                {"nome": p.usuario.nome, "palpite": p, "pontos": pontos_do_palpite(p, partida)}
                for p in self.palpites_do_bolao(consulado).filter(partida=partida)
                .select_related("usuario").order_by("usuario__nome")
            ]
            jogos.append({"partida": partida, "palpites": palpites})
        return jogos

    # ---------------------------------------------------------------- prêmio
    @staticmethod
    def premio(consulado: Consulado, ano: int, mes: int) -> str:
        premio = PremioBolao.objects.filter(consulado=consulado, ano=ano, mes=mes).first()
        return premio.descricao if premio else ""

    def definir_premio(self, usuario: Usuario, consulado: Consulado, ano: int, mes: int, texto: str) -> str:
        if not self.pode_definir_premio(usuario, consulado):
            raise PermissaoNegadaError("Só o embaixador e os membros com cargo definem o prêmio do Bolão Coral.")
        texto = " ".join((texto or "").split())[:200]
        if not texto:
            PremioBolao.objects.filter(consulado=consulado, ano=ano, mes=mes).delete()
            return ""
        PremioBolao.objects.update_or_create(
            consulado=consulado, ano=ano, mes=mes, defaults={"descricao": texto, "atualizado_por": usuario},
        )
        return texto

    # ----------------------------------------------------------- compartilhar
    @staticmethod
    def lideres(ranking: list[Colocacao]) -> list[Colocacao]:
        return [c for c in ranking if c.posicao == 1 and c.pontos > 0]

    def mensagem_whatsapp(self, consulado: Consulado, ano: int, mes: int, ranking: list[Colocacao]) -> str:
        mes_nome = nome_do_mes(mes).capitalize()
        encerrado = (ano, mes) < self.mes_atual()
        linhas = [f"🏆 *Bolão Coral · {mes_nome}*", consulado.nome, ""]
        lideres = self.lideres(ranking)
        if lideres:
            nomes = " e ".join(f"*{c.nome}*" for c in lideres)
            pontos = lideres[0].pontos
            if encerrado:
                linhas.append(f"Parabéns, {nomes}! 1º lugar do mês com {pontos} pontos! 🎉⚫⚪🔴")
            else:
                linhas.append(f"Parcial do mês: {nomes} na liderança com {pontos} pontos! ⚫⚪🔴")
            linhas.append("")
            for c in ranking[:5]:
                marca = MEDALHAS[c.posicao - 1] if c.posicao <= 3 else f"{c.posicao}º"
                linhas.append(f"{marca} {c.nome} · {c.pontos} pts")
        else:
            linhas.append("Ninguém pontuou ainda neste mês. Bora palpitar! ⚫⚪🔴")
        premio = self.premio(consulado, ano, mes)
        if premio:
            linhas += ["", f"🎁 Prêmio do mês: {premio}"]
        linhas += ["", "Dê o seu palpite no próximo jogo do Santa Cruz na Conexão Coral! 👇", settings.SITE_URL]
        return "\n".join(linhas)

    def link_whatsapp(self, consulado: Consulado, ano: int, mes: int, ranking: list[Colocacao]) -> str:
        return "https://wa.me/?text=" + quote(self.mensagem_whatsapp(consulado, ano, mes, ranking))

    # ------------------------------------------------------ página do consulado
    def contexto_consulado(self, usuario: Usuario, consulado: Consulado, partida: Partida | None) -> dict:
        """
        Seção "Bolão Coral" abaixo do próximo jogo: integrantes do consulado e o
        admin. Antes de o consulado criar o seu bolão, quem organiza vê o convite
        para criá-lo e os demais, um aviso.
        """
        if not self.existe(consulado):
            if self.eh_integrante(usuario, consulado) or (usuario.is_admin and consulado.aprovado):
                return {"bolao_a_criar": {"pode_criar": self.pode_organizar(usuario, consulado)}}
            return {}
        if not self.pode_ver(usuario, consulado):
            return {}
        ano, mes = self.mes_atual()
        ranking = self.ranking(consulado, ano, mes, usuario)
        return {
            "bolao": {
                "partida": partida,
                "abertos": self.palpites_abertos(partida),
                "pode_participar": self.pode_participar(usuario, consulado),
                "meu_palpite": self.meu_palpite(usuario, consulado, partida),
                "total_palpites": self.total_palpites(consulado, partida),
                "premio": self.premio(consulado, ano, mes),
                "top": ranking[:3],
                "mes_nome": nome_do_mes(mes),
                "gols_maximo": GOLS_MAXIMO,
            },
        }
