"""
Bolão Coral: palpites, ranking do mês, prêmio e compartilhamento (WhatsApp e PDF).

Cada consulado cria o seu bolão; só os membros do consulado (e o embaixador) participam.
As regras ficam no ``BolaoService``.
"""
from __future__ import annotations

from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from core.exceptions import RegraNegocioError
from core.models import Consulado, Partida
from core.repositories import ConsuladoRepository
from core.services import BolaoService
from core.services.bolao_service import nome_do_mes
from web.pdf import ranking_do_bolao


class _ForaDoBolao(Exception):
    """Quem não faz parte do consulado: volta para a página dele, que não mostra o bolão."""

    def __init__(self, consulado: Consulado):
        super().__init__()
        self.consulado = consulado


def _bolao_view(view):
    """Em vez de erro, leva quem não pode ver o bolão de volta à página do consulado."""
    @wraps(view)
    def envolvida(request: HttpRequest, *args, **kwargs) -> HttpResponse:
        try:
            return view(request, *args, **kwargs)
        except _ForaDoBolao as fora:
            return redirect("web:consulado", fora.consulado.pk)
    return envolvida


def _consulado_visivel(request: HttpRequest, pk: int) -> Consulado:
    return get_object_or_404(ConsuladoRepository().visiveis_para(request.user), pk=pk)


def _consulado(request: HttpRequest, pk: int) -> Consulado:
    consulado = _consulado_visivel(request, pk)
    if not BolaoService().pode_ver(request.user, consulado):
        raise _ForaDoBolao(consulado)
    return consulado


@login_required
@require_POST
@_bolao_view
def criar(request: HttpRequest, pk: int) -> HttpResponse:
    consulado = _consulado_visivel(request, pk)
    servico = BolaoService()
    if not (servico.eh_integrante(request.user, consulado) or request.user.is_admin):
        raise _ForaDoBolao(consulado)
    try:
        servico.criar(request.user, consulado)
    except RegraNegocioError as erro:
        messages.error(request, erro.mensagem)
    else:
        messages.success(request, "Bolão Coral criado! Os membros do consulado já podem dar os seus palpites.")
    return redirect(reverse("web:consulado", args=[consulado.pk]) + "#bolao")


def _mes(request: HttpRequest) -> tuple[int, int]:
    return BolaoService.ler_mes(request.GET.get("mes") or request.POST.get("mes")) or BolaoService.mes_atual()


@login_required
@require_POST
@_bolao_view
def palpitar(request: HttpRequest, pk: int, partida_pk: int) -> HttpResponse:
    consulado = _consulado(request, pk)
    if not BolaoService().pode_participar(request.user, consulado):
        raise _ForaDoBolao(consulado)
    partida = get_object_or_404(Partida, pk=partida_pk)
    try:
        palpite = BolaoService().palpitar(
            request.user, consulado, partida,
            gols_santa_cruz=request.POST.get("gols_santa_cruz"), gols_adversario=request.POST.get("gols_adversario"),
        )
    except RegraNegocioError as erro:
        messages.error(request, erro.mensagem)
    else:
        messages.success(
            request,
            f"Palpite salvo: Santa Cruz {palpite.gols_santa_cruz} x {palpite.gols_adversario} {partida.adversario}.",
        )
    return redirect(reverse("web:consulado", args=[consulado.pk]) + "#bolao")


@login_required
@_bolao_view
def ranking(request: HttpRequest, pk: int) -> HttpResponse:
    consulado = _consulado(request, pk)
    servico = BolaoService()
    ano, mes = _mes(request)
    tabela = servico.ranking(consulado, ano, mes, request.user)
    meses = servico.meses_recentes()
    if (ano, mes) not in meses:
        meses.append((ano, mes))
    return render(request, "web/bolao_ranking.html", {
        "aba": "consulados",
        "consulado": consulado,
        "ranking": tabela,
        "lideres": servico.lideres(tabela),
        "encerrado": (ano, mes) < servico.mes_atual(),
        "ano": ano,
        "mes": mes,
        "mes_param": f"{ano}-{mes:02d}",
        "mes_nome": nome_do_mes(mes),
        "meses": [
            {"param": f"{a}-{m:02d}", "nome": nome_do_mes(m).capitalize(), "ativo": (a, m) == (ano, mes)}
            for a, m in meses
        ],
        "jogos": servico.jogos_do_mes(consulado, ano, mes),
        "premio": servico.premio(consulado, ano, mes),
        "pode_definir_premio": servico.pode_definir_premio(request.user, consulado),
        "link_whatsapp": servico.link_whatsapp(consulado, ano, mes, tabela),
        "arquivo_pdf": f"bolao-{slugify(consulado.nome)}-{nome_do_mes(mes)}-{ano}.pdf",
    })


@login_required
@require_POST
@_bolao_view
def premio(request: HttpRequest, pk: int) -> HttpResponse:
    consulado = _consulado(request, pk)
    ano, mes = _mes(request)
    try:
        texto = BolaoService().definir_premio(request.user, consulado, ano, mes, request.POST.get("premio", ""))
    except RegraNegocioError as erro:
        messages.error(request, erro.mensagem)
    else:
        messages.success(request, f"Prêmio de {nome_do_mes(mes)} salvo." if texto else f"Prêmio de {nome_do_mes(mes)} removido.")
    return redirect(f"{reverse('web:bolao', args=[consulado.pk])}?mes={ano}-{mes:02d}")


@login_required
@_bolao_view
def pdf(request: HttpRequest, pk: int) -> HttpResponse:
    consulado = _consulado(request, pk)
    servico = BolaoService()
    ano, mes = _mes(request)
    tabela = servico.ranking(consulado, ano, mes)
    conteudo = ranking_do_bolao(
        consulado, f"{nome_do_mes(mes).capitalize()} de {ano}", tabela, servico.lideres(tabela),
        servico.premio(consulado, ano, mes), encerrado=(ano, mes) < servico.mes_atual(),
    )
    resposta = HttpResponse(conteudo, content_type="application/pdf")
    nome = f"bolao-{slugify(consulado.nome)}-{nome_do_mes(mes)}-{ano}.pdf"
    resposta["Content-Disposition"] = f'attachment; filename="{slugify(nome[:-4])}.pdf"'
    return resposta
