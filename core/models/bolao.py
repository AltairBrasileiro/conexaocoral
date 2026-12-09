"""Bolão Coral: palpites no placar dos jogos do Santa Cruz e o prêmio do mês de cada consulado."""
from __future__ import annotations

from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models

from core.models.consulado import Consulado
from core.models.partida import Partida

GOLS_MAXIMO = 20


class BolaoConsulado(models.Model):
    """
    O Bolão Coral de um consulado. Só existe depois que o embaixador (ou um
    membro com cargo) o cria; a partir daí os membros palpitam e disputam o ranking.
    """

    consulado = models.OneToOneField(
        Consulado, on_delete=models.CASCADE, related_name="bolao", verbose_name="consulado",
    )
    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
        verbose_name="criado por",
    )
    criado_em = models.DateTimeField("criado em", auto_now_add=True)

    class Meta:
        verbose_name = "Bolão Coral do consulado"
        verbose_name_plural = "Bolões Coral dos consulados"

    def __str__(self) -> str:
        return f"Bolão Coral · {self.consulado}"


class PalpiteBolao(models.Model):
    """
    Palpite de um torcedor para uma partida, dentro do bolão de um consulado.
    Quem é membro de vários consulados palpita em cada bolão separadamente.
    """

    bolao = models.ForeignKey(
        BolaoConsulado, on_delete=models.CASCADE, related_name="palpites", verbose_name="bolão",
    )
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="palpites_bolao", verbose_name="usuário",
    )
    partida = models.ForeignKey(Partida, on_delete=models.CASCADE, related_name="palpites", verbose_name="partida")
    gols_santa_cruz = models.PositiveSmallIntegerField("gols do Santa Cruz", validators=[MaxValueValidator(GOLS_MAXIMO)])
    gols_adversario = models.PositiveSmallIntegerField("gols do adversário", validators=[MaxValueValidator(GOLS_MAXIMO)])
    criado_em = models.DateTimeField("criado em", auto_now_add=True)
    atualizado_em = models.DateTimeField("atualizado em", auto_now=True)

    class Meta:
        verbose_name = "palpite do Bolão Coral"
        verbose_name_plural = "palpites do Bolão Coral"
        ordering = ("partida__data_hora", "usuario__nome")
        constraints = [
            models.UniqueConstraint(fields=["bolao", "usuario", "partida"], name="uq_palpite_bolao_usuario_partida"),
        ]

    def __str__(self) -> str:
        return f"{self.usuario} · {self.gols_santa_cruz} x {self.gols_adversario}"


class LembreteBolao(models.Model):
    """
    Registro do e-mail "falta o seu palpite" enviado a um torcedor para uma
    partida: garante um único lembrete por jogo, mesmo com o cron rodando várias vezes.
    """

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="lembretes_bolao", verbose_name="usuário",
    )
    partida = models.ForeignKey(Partida, on_delete=models.CASCADE, related_name="lembretes", verbose_name="partida")
    enviado_em = models.DateTimeField("enviado em", auto_now_add=True)

    class Meta:
        verbose_name = "lembrete do Bolão Coral"
        verbose_name_plural = "lembretes do Bolão Coral"
        constraints = [
            models.UniqueConstraint(fields=["usuario", "partida"], name="uq_lembrete_bolao_usuario_partida"),
        ]

    def __str__(self) -> str:
        return f"{self.usuario} · {self.partida}"


class PremioBolao(models.Model):
    """Prêmio do mês (texto livre) que cada consulado define para o seu Bolão Coral."""

    consulado = models.ForeignKey(
        Consulado, on_delete=models.CASCADE, related_name="premios_bolao", verbose_name="consulado",
    )
    ano = models.PositiveSmallIntegerField("ano")
    mes = models.PositiveSmallIntegerField("mês")
    descricao = models.CharField("prêmio", max_length=200)
    atualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
        verbose_name="atualizado por",
    )
    atualizado_em = models.DateTimeField("atualizado em", auto_now=True)

    class Meta:
        verbose_name = "prêmio do Bolão Coral"
        verbose_name_plural = "prêmios do Bolão Coral"
        constraints = [
            models.UniqueConstraint(fields=["consulado", "ano", "mes"], name="uq_premio_bolao_consulado_mes"),
        ]

    def __str__(self) -> str:
        return f"{self.consulado} · {self.mes:02d}/{self.ano}: {self.descricao}"
