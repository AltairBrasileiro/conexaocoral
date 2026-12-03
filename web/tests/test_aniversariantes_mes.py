"""Aniversariantes do mês na página do consulado: prévia só para os membros."""
from __future__ import annotations

from datetime import date
from unittest import mock

from django.test import TestCase
from django.urls import reverse

from core.models import MembroConsulado, Usuario
from core.services import AniversarioService
from core.tests.factories import criar_consulado, criar_usuario

HOJE = date(2026, 12, 3)


@mock.patch("core.services.aniversario_service.hoje", return_value=HOJE)
class AniversariantesDoMesTests(TestCase):
    def setUp(self):
        self.consulado = criar_consulado(nome="Consulado CoralJampa")
        self.leitor = self._membro("Leitor Comum", date(1990, 5, 10))
        self._membro("Rubens Sousa", date(1987, 12, 25))
        self._membro("Nathalia Francine", date(1995, 12, 3))
        self._membro("Maju Guerra", date(1998, 12, 1))
        self._membro("Fora do Mês", date(1990, 11, 30))
        self.url = reverse("web:consulado", args=[self.consulado.pk])

    def _membro(self, nome, nascimento):
        usuario = criar_usuario(nome=nome, data_nascimento=nascimento)
        MembroConsulado.objects.create(usuario=usuario, consulado=self.consulado)
        return usuario

    def test_membro_ve_os_aniversariantes_do_mes_por_ordem_do_dia(self, _):
        self.client.force_login(self.leitor)
        resposta = self.client.get(self.url)
        pessoas = resposta.context["aniversariantes_mes"]
        self.assertEqual([p["nome"] for p in pessoas], ["Maju Guerra", "Nathalia Francine", "Rubens Sousa"])
        self.assertEqual([p["dia"] for p in pessoas], [1, 3, 25])
        self.assertTrue(pessoas[0]["passou"])
        self.assertTrue(pessoas[1]["hoje"])
        self.assertEqual(pessoas[2]["faltam"], 22)
        self.assertContains(resposta, "Aniversariantes do mês")
        self.assertContains(resposta, "É hoje!")
        self.assertContains(resposta, "Faltam 22 dias")
        # Nunca mostra a idade nem o ano.
        self.assertNotContains(resposta, "1987")

    def test_ordem_membros_aniversariantes_de_hoje_e_do_mes(self, _):
        self.client.force_login(self.leitor)
        html = self.client.get(self.url).content.decode()
        membros = html.index("Membros do consulado")
        hoje = html.index("Aniversariantes de hoje")
        mes = html.index("Aniversariantes do mês")
        proximo_jogo = html.index("Próximo jogo do Santa Cruz")
        self.assertLess(membros, hoje)
        self.assertLess(hoje, mes)
        self.assertLess(mes, proximo_jogo)

    def test_quem_e_de_fora_nao_ve(self, _):
        self.client.force_login(criar_usuario(nome="Visitante"))
        resposta = self.client.get(self.url)
        self.assertNotContains(resposta, "Aniversariantes do mês")
        self.assertNotIn("aniversariantes_mes", resposta.context)

    def test_quem_esconde_o_aniversario_nao_entra_na_previa(self, _):
        Usuario.objects.filter(nome="Rubens Sousa").update(mostrar_aniversario=False)
        self.client.force_login(self.leitor)
        nomes = [p["nome"] for p in self.client.get(self.url).context["aniversariantes_mes"]]
        self.assertNotIn("Rubens Sousa", nomes)

    def test_mes_sem_aniversariantes(self, _):
        Usuario.objects.filter(data_nascimento__month=12).update(data_nascimento=date(1990, 7, 7))
        self.client.force_login(self.leitor)
        self.assertContains(self.client.get(self.url), "Nenhum membro faz aniversário em dezembro.")


class VinteENoveDeFevereiroTests(TestCase):
    def test_nascido_em_29_02_aparece_no_dia_28_em_ano_comum(self):
        consulado = criar_consulado()
        usuario = criar_usuario(data_nascimento=date(2000, 2, 29))
        MembroConsulado.objects.create(usuario=usuario, consulado=consulado)
        dados = AniversarioService().aniversariantes_do_mes(usuario, consulado, date(2027, 2, 10))
        self.assertEqual(dados["aniversariantes_mes"][0]["dia"], 28)
