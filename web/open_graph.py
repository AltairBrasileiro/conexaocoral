"""
Tags Open Graph: a prévia (título, texto e imagem) que o WhatsApp e as redes
mostram quando alguém compartilha um link da Conexão Coral.

As páginas do consulado e dos eventos abertos a todos têm versão pública, com a
prévia própria. As demais exigem login, então o robô do WhatsApp cai na tela de
login com ``?next=/consulados/5/bolao/``: a tela de login monta as tags do
consulado de destino. Só vão na prévia dados que o consulado já divulga (nome,
descrição, data e fotos), e só de consulados aprovados: nada de membros ou
grupo do WhatsApp.
"""
from __future__ import annotations

from django.http import HttpRequest
from django.templatetags.static import static
from django.urls import Resolver404, resolve
from django.utils.text import Truncator

from core.models import Consulado, Evento, StatusAprovacao

TITULO_PADRAO = "Conexão Coral · A Nação Tricolor conectada"
DESCRICAO_PADRAO = (
    "Encontre consulados do Santa Cruz perto de você, confirme presença nos eventos, "
    "dê o seu palpite no Bolão Coral e combine carona com a Nação Coral."
)
IMAGEM_PADRAO = "web/og-conexao-coral.png"
# Páginas cujo link compartilhado ganha a prévia do consulado.
PAGINAS_DO_CONSULADO = {"consulado": "", "bolao": "Bolão Coral · "}


def _absoluta(request: HttpRequest, caminho: str) -> str:
    return caminho if caminho.startswith(("http://", "https://")) else request.build_absolute_uri(caminho)


def padrao(request: HttpRequest) -> dict[str, str]:
    return {
        "titulo": TITULO_PADRAO,
        "descricao": DESCRICAO_PADRAO,
        "imagem": _absoluta(request, static(IMAGEM_PADRAO)),
        "url": request.build_absolute_uri(request.path),
    }


def do_consulado(request: HttpRequest, consulado: Consulado, prefixo: str = "", caminho: str = "") -> dict[str, str]:
    fotos = list(consulado.fotos.all()[:1])
    descricao = Truncator(" ".join((consulado.descricao or "").split())).chars(180) or (
        f"Consulado do Santa Cruz na Conexão Coral. Entre, confirme presença nos eventos e viva o Santa Cruz com a "
        f"Nação Coral."
    )
    return {
        "titulo": f"{prefixo}{consulado.nome} · Conexão Coral",
        "descricao": descricao,
        "imagem": _absoluta(request, fotos[0].src) if fotos and fotos[0].src else padrao(request)["imagem"],
        "url": request.build_absolute_uri(caminho or request.path),
    }


def do_evento(request: HttpRequest, evento: Evento) -> dict[str, str]:
    """Prévia do evento aberto a todos: título, data, consulado e a foto do evento (ou a capa do consulado)."""
    from web.templatetags.coral import dia_hora

    resumo = " ".join((evento.descricao or "").split())
    descricao = f"{dia_hora(evento.data_hora_inicio)} · {evento.consulado.nome}"
    if resumo:
        descricao = Truncator(f"{descricao}. {resumo}").chars(200)
    foto = evento.fotos.first()
    if foto:
        imagem = _absoluta(request, foto.imagem.url)
    else:
        imagem = do_consulado(request, evento.consulado)["imagem"]
    return {
        "titulo": f"{evento.titulo} · {evento.consulado.nome}",
        "descricao": descricao,
        "imagem": imagem,
        "url": request.build_absolute_uri(request.path),
    }


def do_destino(request: HttpRequest, destino: str) -> dict[str, str] | None:
    """Prévia da página de destino do login (``next``), se for de um consulado aprovado."""
    if not destino or not destino.startswith("/"):
        return None
    try:
        rota = resolve(destino.split("?", 1)[0])
    except Resolver404:
        return None
    if rota.namespace != "web" or rota.url_name not in PAGINAS_DO_CONSULADO:
        return None
    consulado = Consulado.objects.filter(
        pk=rota.kwargs.get("pk"), status_aprovacao=StatusAprovacao.APROVADO,
    ).first()
    if consulado is None:
        return None
    return do_consulado(request, consulado, PAGINAS_DO_CONSULADO[rota.url_name], destino.split("?", 1)[0])
