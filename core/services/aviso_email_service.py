"""
Avisos por e-mail ao torcedor.

* Pedido de entrada respondido: aprovado (boas-vindas e link do consulado) ou
  recusado (com o caminho para outros consulados).

O envio acontece depois que a transação confirma e nunca derruba a ação de quem
respondeu: uma falha no e-mail só fica registrada no log.
"""
from __future__ import annotations

import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse

from core.models import SolicitacaoMembro, StatusAprovacao

logger = logging.getLogger(__name__)


class AvisoEmailService:
    @staticmethod
    def montar_resposta_do_pedido(solicitacao: SolicitacaoMembro) -> EmailMultiAlternatives:
        usuario, consulado = solicitacao.usuario, solicitacao.consulado
        aprovado = solicitacao.status_aprovacao == StatusAprovacao.APROVADO
        site = settings.SITE_URL.rstrip("/")
        contexto = {
            "primeiro_nome": usuario.get_short_name(),
            "consulado": consulado.nome,
            "aprovado": aprovado,
            "tem_whatsapp": bool(consulado.link_whatsapp),
            "link": site + (reverse("web:consulado", args=[consulado.pk]) if aprovado else reverse("web:consulados")),
            "texto_botao": "Abrir o meu consulado" if aprovado else "Ver outros consulados",
        }
        if aprovado:
            assunto = f"✅ Bem-vindo ao {consulado.nome}!"
        else:
            assunto = f"Seu pedido para entrar no {consulado.nome}"
        email = EmailMultiAlternatives(
            subject=assunto,
            body=render_to_string("core/emails/pedido_entrada.txt", contexto),
            to=[usuario.email],
        )
        email.attach_alternative(render_to_string("core/emails/pedido_entrada.html", contexto), "text/html")
        return email

    def avisar_resposta_do_pedido(self, solicitacao: SolicitacaoMembro) -> None:
        """Agenda o e-mail para depois da transação (não envia se ela for desfeita)."""
        if not solicitacao.usuario.email:
            return

        def enviar() -> None:
            try:
                self.montar_resposta_do_pedido(solicitacao).send()
            except Exception:
                logger.exception("Falha ao enviar o aviso do pedido de entrada #%s", solicitacao.pk)

        transaction.on_commit(enviar)
