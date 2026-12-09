"""
Lembrete do Bolão Coral: "falta o seu palpite".

* O comando ``lembrar_bolao`` (agendado no cron, por exemplo a cada 30 minutos)
  procura os jogos que começam nas próximas horas (3h por padrão).
* Recebe o e-mail quem participa de algum bolão (membro ou embaixador de um
  consulado aprovado que criou o seu bolão) e ainda não palpitou nele.
* Um único e-mail por pessoa e por jogo, listando todos os bolões em que falta
  o palpite. Quem desmarca o lembrete em "Minha conta" não recebe.
* Uma falha no envio fica no log e não impede os outros e-mails; a pessoa
  continua sem registro e volta a ser tentada na próxima rodada do cron.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db.models import Q
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from core.models import BolaoConsulado, Consulado, LembreteBolao, PalpiteBolao, Partida, StatusAprovacao, Usuario

logger = logging.getLogger(__name__)

ANTECEDENCIA_PADRAO = timedelta(hours=3)


class LembreteBolaoService:
    @staticmethod
    def partidas_a_lembrar(agora: datetime | None = None, antecedencia: timedelta = ANTECEDENCIA_PADRAO):
        """Jogos que ainda não começaram e começam dentro da antecedência."""
        agora = agora or timezone.now()
        return Partida.objects.filter(data_hora__gt=agora, data_hora__lte=agora + antecedencia).order_by("data_hora")

    @staticmethod
    def pendencias(partida: Partida) -> dict[Usuario, list[Consulado]]:
        """Para cada pessoa a lembrar, os consulados cujo bolão ainda espera o palpite dela."""
        ja_lembrados = LembreteBolao.objects.filter(partida=partida).values("usuario_id")
        pendentes: dict[int, tuple[Usuario, list[Consulado]]] = {}
        boloes = (
            BolaoConsulado.objects.filter(consulado__status_aprovacao=StatusAprovacao.APROVADO)
            .select_related("consulado").order_by("consulado__nome")
        )
        for bolao in boloes:
            consulado = bolao.consulado
            palpitaram = PalpiteBolao.objects.filter(bolao=bolao, partida=partida).values("usuario_id")
            pessoas = (
                Usuario.objects.filter(is_active=True, lembrete_bolao=True)
                .exclude(email="")
                .filter(Q(filiacoes__consulado=consulado) | Q(pk=consulado.responsavel_id))
                .exclude(pk__in=palpitaram)
                .exclude(pk__in=ja_lembrados)
                .distinct()
            )
            for usuario in pessoas:
                pendentes.setdefault(usuario.pk, (usuario, []))[1].append(consulado)
        return {usuario: consulados for usuario, consulados in pendentes.values()}

    @staticmethod
    def montar_email(usuario: Usuario, partida: Partida, consulados: list[Consulado]) -> EmailMultiAlternatives:
        from web.templatetags.coral import confronto, dia_hora

        site = settings.SITE_URL.rstrip("/")
        quando = dia_hora(partida.data_hora)  # "Sábado, 26/09/2026 às 17h" -> "sábado, ..." no meio da frase
        contexto = {
            "primeiro_nome": usuario.get_short_name(),
            "confronto": confronto(partida),
            "quando": quando[:1].lower() + quando[1:],
            "campeonato": partida.campeonato,
            "consulados": [
                {"nome": c.nome, "link": site + reverse("web:consulado", args=[c.pk]) + "#bolao"} for c in consulados
            ],
            "link": site + reverse("web:consulado", args=[consulados[0].pk]) + "#bolao",
            "link_conta": site + reverse("web:minha-conta"),
        }
        email = EmailMultiAlternatives(
            subject=f"⏰ Falta o seu palpite: {contexto['confronto']}",
            body=render_to_string("core/emails/lembrete_bolao.txt", contexto),
            to=[usuario.email],
        )
        email.attach_alternative(render_to_string("core/emails/lembrete_bolao.html", contexto), "text/html")
        return email

    def enviar(self, agora: datetime | None = None, antecedencia: timedelta = ANTECEDENCIA_PADRAO) -> int:
        enviados = 0
        for partida in self.partidas_a_lembrar(agora, antecedencia):
            for usuario, consulados in self.pendencias(partida).items():
                try:
                    self.montar_email(usuario, partida, consulados).send()
                except Exception:  # um e-mail com problema não impede os outros
                    logger.exception("Falha ao enviar o lembrete do bolão ao usuário #%s", usuario.pk)
                    continue
                LembreteBolao.objects.get_or_create(usuario=usuario, partida=partida)
                enviados += 1
        return enviados
