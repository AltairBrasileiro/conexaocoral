"""
Envia o lembrete "falta o seu palpite" do Bolão Coral.

Agende a cada 30 minutos (no cPanel: "Cron Jobs"):
    python manage.py lembrar_bolao

Lembra dos jogos que começam nas próximas 3 horas; cada pessoa recebe um único
e-mail por jogo, então rodar várias vezes não repete o aviso. Para mudar a
antecedência:
    python manage.py lembrar_bolao --horas 6
"""
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError

from core.services.lembrete_bolao_service import ANTECEDENCIA_PADRAO, LembreteBolaoService


class Command(BaseCommand):
    help = "Envia o lembrete do Bolão Coral a quem ainda não palpitou no próximo jogo."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--horas", type=float, default=ANTECEDENCIA_PADRAO.total_seconds() / 3600,
            help="Lembrar dos jogos que começam dentro de quantas horas (padrão: 3).",
        )

    def handle(self, *args, **options) -> None:
        if options["horas"] <= 0:
            raise CommandError("Informe um número de horas maior que zero.")
        enviados = LembreteBolaoService().enviar(antecedencia=timedelta(hours=options["horas"]))
        self.stdout.write(self.style.SUCCESS(f"{enviados} lembrete(s) do Bolão Coral enviado(s)."))
