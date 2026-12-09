"""
Compartilhar no WhatsApp com a mensagem pronta (o mesmo padrão do Bolão e dos aniversários).

O link ``wa.me/?text=`` abre o WhatsApp para a pessoa escolher o grupo e enviar.
A mensagem termina com o link da página pública do evento (ou do consulado, para
eventos exclusivos e caronas), que mostra a prévia (tags Open Graph).
"""
from __future__ import annotations

from urllib.parse import quote

from django.conf import settings
from django.urls import reverse

from core.models import Carona, Evento


def _link_do_consulado(consulado_id: int) -> str:
    return settings.SITE_URL.rstrip("/") + reverse("web:consulado", args=[consulado_id])


def _link_do_evento(evento: Evento) -> str:
    """Evento aberto a todos: a página pública dele; exclusivo: a página do consulado (pede login)."""
    if evento.exclusivo_membros:
        return _link_do_consulado(evento.consulado_id)
    return settings.SITE_URL.rstrip("/") + reverse("web:evento", args=[evento.pk])


def _whatsapp(linhas: list[str]) -> str:
    return "https://wa.me/?text=" + quote("\n".join(linhas))


def mensagem_evento(evento: Evento) -> list[str]:
    from web.templatetags.coral import dia_hora, hora

    linhas = [
        f"📣 *{evento.titulo}*",
        f"📍 {evento.consulado.nome}",
        f"🗓️ {dia_hora(evento.data_hora_inicio)} até {hora(evento.data_hora_fim)}",
    ]
    if evento.limite_vagas:
        linhas.append(f"👥 Vagas limitadas: {evento.limite_vagas}")
    if evento.exclusivo_membros:
        linhas.append("🔒 Exclusivo para os membros do consulado")
    linhas += ["", "Confirme a sua presença na Conexão Coral! ⚫⚪🔴", _link_do_evento(evento)]
    return linhas


def link_whatsapp_evento(evento: Evento) -> str:
    return _whatsapp(mensagem_evento(evento))


def mensagem_carona(carona: Carona) -> list[str]:
    from web.templatetags.coral import dia_hora, dia_hora_curto

    return [
        f"🚗 *Carona Coral* com {carona.motorista.nome}",
        f"🗓️ Encontro: {dia_hora(carona.data_hora_encontro)}",
        f"💺 {carona.vagas} vaga{'s' if carona.vagas != 1 else ''} · reservas até {dia_hora_curto(carona.expira_em)}",
        carona.descricao,
        "",
        "Reserve a sua vaga na Conexão Coral (só para os membros do consulado) ⚫⚪🔴",
        _link_do_consulado(carona.consulado_id),
    ]


def link_whatsapp_carona(carona: Carona) -> str:
    return _whatsapp(mensagem_carona(carona))
