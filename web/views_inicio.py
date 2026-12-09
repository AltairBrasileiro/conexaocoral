"""
Página inicial e páginas públicas.

* ``/``: a landing page para visitantes; "Meu consulado" para quem participa de
  algum consulado (próximo jogo, palpite do bolão, eventos, caronas e
  aniversariantes num só lugar); o mapa para os demais.
* Consulado e evento públicos: quem recebe o link no WhatsApp e não tem conta
  vê a página sem login, com o que o consulado já divulga (nome, fotos,
  endereço, descrição e eventos abertos a todos). Nada de membros, grupo do
  WhatsApp, caronas, bolão ou eventos exclusivos. Para participar, a página
  leva ao cadastro ou ao login e volta para o mesmo lugar.
"""
from __future__ import annotations

from django.contrib.auth.views import redirect_to_login
from django.db.models import Count, Q, QuerySet
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from core.models import Consulado, Evento, StatusAprovacao, Usuario
from core.repositories import CaronaRepository, ConsuladoRepository, EventoRepository
from core.services import AniversarioService, BolaoService
from web import open_graph

EVENTOS_NO_INICIO = 5
CARONAS_NO_INICIO = 3


# ------------------------------------------------------------------ consultas
def consulados_do_usuario(usuario: Usuario) -> QuerySet[Consulado]:
    """Consulados aprovados de que a pessoa é membro ou embaixador."""
    return (
        ConsuladoRepository().visiveis_para(usuario)
        .filter(status_aprovacao=StatusAprovacao.APROVADO)
        .filter(Q(filiacoes__usuario=usuario) | Q(responsavel=usuario))
        .distinct()
        .order_by("nome")
    )


def participa_de_consulado(usuario: Usuario) -> bool:
    return Consulado.objects.filter(status_aprovacao=StatusAprovacao.APROVADO).filter(
        Q(filiacoes__usuario=usuario) | Q(responsavel=usuario),
    ).exists()


def _proxima_partida():
    from web.views import _proxima_partida as proxima

    return proxima()


# ------------------------------------------------------------------- início
def inicio(request: HttpRequest) -> HttpResponse:
    from web.views import consulados as mapa, landing

    if not request.user.is_authenticated:
        return landing(request)
    meus = list(consulados_do_usuario(request.user))
    if not meus:
        return mapa(request)
    return render(request, "web/inicio.html", {"aba": "inicio", **_meu_consulado(request.user, meus)})


def _meu_consulado(usuario: Usuario, consulados: list[Consulado]) -> dict:
    agora = timezone.now()
    partida = _proxima_partida()
    servico = BolaoService()
    abertos = servico.palpites_abertos(partida)
    boloes = []
    for consulado in consulados:
        if not servico.existe(consulado):
            continue
        boloes.append({"consulado": consulado, "palpite": servico.meu_palpite(usuario, consulado, partida)})
    eventos = list(
        EventoRepository().visiveis_para(usuario)
        .filter(consulado__in=consulados, status_aprovacao=StatusAprovacao.APROVADO, data_hora_fim__gte=agora)
        .order_by("data_hora_inicio")[:EVENTOS_NO_INICIO]
    )
    caronas = list(
        CaronaRepository().visiveis_para(usuario)
        .filter(consulado__in=consulados, data_hora_encontro__gte=agora)
        .filter(Q(expira_em__gt=agora) | Q(reservado=True) | Q(motorista=usuario))
        .order_by("data_hora_encontro")[:CARONAS_NO_INICIO]
    )
    aniversariantes = []
    vistos = set()
    for consulado in consulados:
        for pessoa in AniversarioService.aniversariantes_do_consulado(consulado):
            if pessoa.pk != usuario.pk and pessoa.pk not in vistos:
                vistos.add(pessoa.pk)
                aniversariantes.append({"nome": pessoa.nome, "consulado": consulado})
    return {
        "consulados": consulados,
        "partida": partida,
        "boloes": boloes,
        "palpites_abertos": abertos,
        # O aviso "Falta o seu palpite" leva ao primeiro bolão em que ele falta.
        "falta_palpite_em": next((b["consulado"] for b in boloes if b["palpite"] is None), None) if abertos else None,
        "eventos": eventos,
        "caronas": caronas,
        "aniversariantes": aniversariantes,
        "agora": agora,
    }


# ------------------------------------------------------- consulado público
def consulado_publico(request: HttpRequest, pk: int) -> HttpResponse:
    """A página do consulado para quem ainda não entrou (só consulados aprovados)."""
    consulado = (
        Consulado.objects.filter(pk=pk, status_aprovacao=StatusAprovacao.APROVADO)
        .prefetch_related("fotos")
        .annotate(total_membros=Count("filiacoes", distinct=True))
        .first()
    )
    if consulado is None:
        return redirect_to_login(request.get_full_path())
    eventos = list(
        _eventos_publicos().filter(consulado=consulado, data_hora_fim__gte=timezone.now())
        .prefetch_related("fotos").order_by("data_hora_inicio")
    )
    return render(request, "web/consulado_publico.html", {
        "consulado": consulado,
        "fotos": list(consulado.fotos.all()),
        "eventos": eventos,
        "partida": _proxima_partida(),
        "og": open_graph.do_consulado(request, consulado),
        "proximo": request.path,
    })


# ------------------------------------------------------------------ evento
def _eventos_publicos() -> QuerySet[Evento]:
    """Eventos aprovados, abertos a todos os torcedores, de consulados aprovados."""
    return (
        Evento.objects.select_related("consulado")
        .filter(
            status_aprovacao=StatusAprovacao.APROVADO,
            exclusivo_membros=False,
            consulado__status_aprovacao=StatusAprovacao.APROVADO,
        )
        .annotate(total_confirmados=Count("presencas", filter=Q(presencas__removida_em__isnull=True), distinct=True))
    )


def evento_publico(pk: int) -> Evento | None:
    return _eventos_publicos().filter(pk=pk).first()


def evento(request: HttpRequest, pk: int) -> HttpResponse:
    """
    Link do evento compartilhado no WhatsApp. Quem já entrou vai direto ao
    evento na página do consulado (onde confirma presença); o visitante vê a
    página pública. Evento exclusivo para membros pede login.
    """
    if request.user.is_authenticated:
        visivel = EventoRepository().visiveis_para(request.user).filter(pk=pk).first()
        if visivel is None:
            raise Http404
        return redirect(reverse("web:consulado", args=[visivel.consulado_id]) + f"#evento-{visivel.pk}")
    item = evento_publico(pk)
    if item is None:
        return redirect_to_login(request.get_full_path())
    return render(request, "web/evento_publico.html", {
        "evento": item,
        "consulado": item.consulado,
        "fotos": list(item.fotos.all()),
        "agora": timezone.now(),
        "og": open_graph.do_evento(request, item),
        "proximo": request.path,
    })
