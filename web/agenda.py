"""
"Adicionar à agenda": arquivo .ics (iCalendar, RFC 5545) de um evento ou de uma partida.

O celular abre o arquivo direto no app de agenda (Google Agenda, Calendário do
iPhone, Outlook), com um lembrete antes do início.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone as tz

from django.conf import settings
from django.http import HttpResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from core.models import Evento, Partida
from web.templatetags.coral import confronto

DURACAO_PARTIDA = timedelta(hours=2)
LEMBRETE = timedelta(hours=2)


def _texto(valor: str) -> str:
    """Escapa o texto para o .ics (barra, ponto e vírgula, vírgula e quebras de linha)."""
    return (
        (valor or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
        .replace("\r\n", "\\n").replace("\n", "\\n")
    )


def _data(valor: datetime) -> str:
    return valor.astimezone(tz.utc).strftime("%Y%m%dT%H%M%SZ")


def _dobrar(linha: str) -> str:
    """Linhas do .ics têm até 75 bytes; as seguintes continuam com um espaço."""
    partes, atual = [], ""
    for caractere in linha:
        if len((atual + caractere).encode()) > 74:
            partes.append(atual)
            atual = " "
        atual += caractere
    partes.append(atual)
    return "\r\n".join(partes)


def gerar_ics(*, uid: str, titulo: str, inicio: datetime, fim: datetime, descricao: str = "",
              local: str = "", url: str = "") -> str:
    minutos = int(LEMBRETE.total_seconds() // 60)
    linhas = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Conexao Coral//Agenda//PT-BR",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{_data(timezone.now())}",
        f"DTSTART:{_data(inicio)}",
        f"DTEND:{_data(fim)}",
        f"SUMMARY:{_texto(titulo)}",
    ]
    if descricao:
        linhas.append(f"DESCRIPTION:{_texto(descricao)}")
    if local:
        linhas.append(f"LOCATION:{_texto(local)}")
    if url:
        linhas.append(f"URL:{url}")
    linhas += [
        "BEGIN:VALARM",
        "ACTION:DISPLAY",
        f"DESCRIPTION:{_texto(titulo)}",
        f"TRIGGER:-PT{minutos}M",
        "END:VALARM",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(_dobrar(linha) for linha in linhas) + "\r\n"


def _site() -> str:
    return settings.SITE_URL.rstrip("/")


def ics_do_evento(evento: Evento) -> str:
    consulado = evento.consulado
    link = _site() + reverse("web:consulado", args=[consulado.pk])
    descricao = "\n\n".join(p for p in (evento.descricao, f"{consulado.nome} · Conexão Coral", link) if p)
    return gerar_ics(
        uid=f"evento-{evento.pk}@conexaocoral",
        titulo=evento.titulo,
        inicio=evento.data_hora_inicio,
        fim=evento.data_hora_fim,
        descricao=descricao,
        local=f"{consulado.nome} · {consulado.endereco}",
        url=link,
    )


def ics_da_partida(partida: Partida) -> str:
    detalhes = [partida.campeonato]
    if partida.canal_transmissao:
        detalhes.append(f"Transmissão: {partida.canal_transmissao}")
    detalhes.append("Assista com a Nação Coral: " + _site() + reverse("web:consulados"))
    return gerar_ics(
        uid=f"partida-{partida.pk}@conexaocoral",
        titulo=f"⚽ {confronto(partida)}",
        inicio=partida.data_hora,
        fim=partida.data_hora + DURACAO_PARTIDA,
        descricao="\n".join(detalhes),
        url=_site() + reverse("web:partidas"),
    )


def resposta_ics(conteudo: str, nome: str) -> HttpResponse:
    resposta = HttpResponse(conteudo, content_type="text/calendar; charset=utf-8")
    resposta["Content-Disposition"] = f'attachment; filename="{slugify(nome) or "agenda"}.ics"'
    return resposta
