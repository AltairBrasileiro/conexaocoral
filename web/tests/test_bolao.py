"""Bolão Coral: palpites, pontuação, ranking do mês, prêmio, WhatsApp e PDF."""
from __future__ import annotations

from datetime import datetime, timedelta
from urllib.parse import unquote

from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import BolaoConsulado, MandoCampo, MembroConsulado, PalpiteBolao, Partida, PremioBolao, TipoUsuario
from core.services import BolaoService
from core.services.bolao_service import pontos_do_palpite
from core.tests.factories import criar_consulado, criar_partida, criar_usuario


def mensagens(resposta) -> str:
    return " ".join(str(m) for m in get_messages(resposta.wsgi_request))


def no_mes_atual(horas_atras: int) -> datetime:
    """Um horário já passado, dentro do mês corrente (para o ranking do mês)."""
    agora = timezone.localtime()
    inicio_do_mes = agora.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return max(agora - timedelta(hours=horas_atras), inicio_do_mes + timedelta(minutes=5))


class Cenario(TestCase):
    def setUp(self):
        self.embaixador = criar_usuario(TipoUsuario.RESPONSAVEL_CONSULADO, nome="Rubens Sousa")
        self.consulado = criar_consulado(responsavel=self.embaixador, nome="Consulado CoralJampa")
        MembroConsulado.objects.create(usuario=self.embaixador, consulado=self.consulado)
        self.nathalia = self._membro("Nathalia Francine")
        self.maju = self._membro("Maju Guerra")
        self.tesoureiro = self._membro("Altair Juba", cargo="Tesoureiro(a)")
        self.bolao = BolaoConsulado.objects.create(consulado=self.consulado, criado_por=self.embaixador)
        self.proximo = criar_partida(adversario="Náutico", data_hora=timezone.now() + timedelta(days=2))
        self.url_consulado = reverse("web:consulado", args=[self.consulado.pk])
        self.url_ranking = reverse("web:bolao", args=[self.consulado.pk])

    def _membro(self, nome, cargo=""):
        usuario = criar_usuario(nome=nome)
        MembroConsulado.objects.create(usuario=usuario, consulado=self.consulado, cargo=cargo)
        return usuario

    def palpitar(self, usuario, partida, sc, adv, bolao=None):
        return PalpiteBolao.objects.create(
            bolao=bolao or self.bolao, usuario=usuario, partida=partida, gols_santa_cruz=sc, gols_adversario=adv,
        )

    def assertVoltaAoConsulado(self, resposta, consulado=None, sem_secao=True):
        """Sem erro: quem não pode ver o bolão volta à página do consulado (sem a seção, se não faz parte)."""
        url = reverse("web:consulado", args=[(consulado or self.consulado).pk])
        self.assertRedirects(resposta, url, fetch_redirect_response=False)
        self.assertEqual(mensagens(resposta), "")
        if sem_secao:
            self.assertNotContains(self.client.get(url), 'id="bolao"')


class PontuacaoTests(TestCase):
    def test_placar_exato_resultado_e_erro(self):
        partida = Partida(gols_santa_cruz=2, gols_adversario=1)
        self.assertEqual(pontos_do_palpite(PalpiteBolao(gols_santa_cruz=2, gols_adversario=1), partida), 3)
        self.assertEqual(pontos_do_palpite(PalpiteBolao(gols_santa_cruz=3, gols_adversario=0), partida), 1)
        self.assertEqual(pontos_do_palpite(PalpiteBolao(gols_santa_cruz=1, gols_adversario=1), partida), 0)
        empate = Partida(gols_santa_cruz=0, gols_adversario=0)
        self.assertEqual(pontos_do_palpite(PalpiteBolao(gols_santa_cruz=2, gols_adversario=2), empate), 1)
        self.assertIsNone(pontos_do_palpite(PalpiteBolao(gols_santa_cruz=2, gols_adversario=2), Partida()))


class PalpiteTests(Cenario):
    def test_membro_palpita_e_pode_mudar_antes_do_jogo(self):
        self.client.force_login(self.maju)
        url = reverse("web:bolao-palpite", args=[self.consulado.pk, self.proximo.pk])
        self.client.post(url, {"gols_santa_cruz": "2", "gols_adversario": "1"})
        resposta = self.client.post(url, {"gols_santa_cruz": "3", "gols_adversario": "0"})
        self.assertRedirects(resposta, self.url_consulado + "#bolao", fetch_redirect_response=False)
        palpite = PalpiteBolao.objects.get(usuario=self.maju, partida=self.proximo)
        self.assertEqual((palpite.gols_santa_cruz, palpite.gols_adversario), (3, 0))
        self.assertEqual(PalpiteBolao.objects.count(), 1)

    def test_palpite_fecha_quando_o_jogo_comeca(self):
        comecou = criar_partida(data_hora=timezone.now() - timedelta(minutes=5))
        self.client.force_login(self.maju)
        resposta = self.client.post(
            reverse("web:bolao-palpite", args=[self.consulado.pk, comecou.pk]),
            {"gols_santa_cruz": "1", "gols_adversario": "0"},
        )
        self.assertIn("Os palpites deste jogo fecharam", mensagens(resposta))
        self.assertFalse(PalpiteBolao.objects.exists())

    def test_placar_invalido_e_recusado(self):
        self.client.force_login(self.maju)
        url = reverse("web:bolao-palpite", args=[self.consulado.pk, self.proximo.pk])
        self.assertIn("O placar vai de 0 a 20 gols.", mensagens(self.client.post(url, {"gols_santa_cruz": "25", "gols_adversario": "0"})))
        self.assertIn("Informe o placar com números.", mensagens(self.client.post(url, {"gols_santa_cruz": "", "gols_adversario": "1"})))
        self.assertFalse(PalpiteBolao.objects.exists())

    def test_quem_nao_e_membro_nao_ve_nem_palpita(self):
        self.client.force_login(criar_usuario(nome="Visitante"))
        self.assertNotContains(self.client.get(self.url_consulado), "Bolão Coral")
        self.assertVoltaAoConsulado(self.client.get(self.url_ranking))
        resposta = self.client.post(
            reverse("web:bolao-palpite", args=[self.consulado.pk, self.proximo.pk]),
            {"gols_santa_cruz": "1", "gols_adversario": "0"},
        )
        self.assertVoltaAoConsulado(resposta)

    def test_admin_acompanha_mas_nao_palpita(self):
        self.client.force_login(criar_usuario(TipoUsuario.ADMIN, nome="Admin"))
        resposta = self.client.get(self.url_consulado)
        self.assertContains(resposta, 'id="bolao"')
        self.assertContains(resposta, "estão abertos para os membros do consulado")
        self.assertNotContains(resposta, "Salvar palpite")
        self.assertEqual(self.client.get(self.url_ranking).status_code, 200)
        self.assertEqual(self.client.get(reverse("web:bolao-pdf", args=[self.consulado.pk])).status_code, 200)
        resposta = self.client.post(
            reverse("web:bolao-palpite", args=[self.consulado.pk, self.proximo.pk]),
            {"gols_santa_cruz": "1", "gols_adversario": "0"},
        )
        self.assertVoltaAoConsulado(resposta, sem_secao=False)
        self.assertFalse(PalpiteBolao.objects.exists())

    def test_membro_de_outro_consulado_nao_ve_os_dados_deste(self):
        outro = criar_consulado(nome="Consulado Recife")
        BolaoConsulado.objects.create(consulado=outro)
        de_fora = criar_usuario(nome="Membro do Recife")
        MembroConsulado.objects.create(usuario=de_fora, consulado=outro)
        self.client.force_login(de_fora)
        self.assertNotContains(self.client.get(self.url_consulado), 'id="bolao"')
        self.assertVoltaAoConsulado(self.client.get(self.url_ranking))
        self.assertVoltaAoConsulado(self.client.get(reverse("web:bolao-pdf", args=[self.consulado.pk])))
        self.assertVoltaAoConsulado(
            self.client.post(reverse("web:bolao-premio", args=[self.consulado.pk]), {"premio": "Churrasco"}),
        )
        self.assertVoltaAoConsulado(
            self.client.post(
                reverse("web:bolao-palpite", args=[self.consulado.pk, self.proximo.pk]),
                {"gols_santa_cruz": "1", "gols_adversario": "0"},
            ),
        )
        self.assertFalse(PremioBolao.objects.exists())
        self.assertFalse(PalpiteBolao.objects.exists())

    def test_secao_fica_logo_abaixo_do_proximo_jogo(self):
        self.client.force_login(self.maju)
        html = self.client.get(self.url_consulado).content.decode()
        self.assertLess(html.index("Próximo jogo do Santa Cruz"), html.index('id="bolao"'))
        self.assertLess(html.index('id="bolao"'), html.index("Eventos do consulado"))
        self.assertIn("Salvar palpite", html)


class RankingTests(Cenario):
    def setUp(self):
        super().setUp()
        self.jogo1 = criar_partida(data_hora=no_mes_atual(48), gols_santa_cruz=2, gols_adversario=1)
        self.jogo2 = criar_partida(data_hora=no_mes_atual(24), gols_santa_cruz=0, gols_adversario=0)
        self.palpitar(self.nathalia, self.jogo1, 2, 1)   # 3
        self.palpitar(self.nathalia, self.jogo2, 0, 0)   # 3 -> 6, 2 exatos
        self.palpitar(self.maju, self.jogo1, 3, 0)       # 1
        self.palpitar(self.maju, self.jogo2, 1, 1)       # 1 -> 2
        self.palpitar(self.tesoureiro, self.jogo1, 1, 0)  # 1
        self.palpitar(self.tesoureiro, self.jogo2, 2, 2)  # 1 -> 2
        # Quem não é membro não entra no ranking deste consulado.
        self.palpitar(criar_usuario(nome="De Fora"), self.jogo1, 2, 1)

    def test_classificacao_com_empate_dividindo_a_posicao(self):
        ano, mes = BolaoService.mes_atual()
        ranking = BolaoService().ranking(self.consulado, ano, mes)
        self.assertEqual([(c.nome, c.pontos, c.exatos, c.posicao) for c in ranking], [
            ("Nathalia Francine", 6, 2, 1),
            ("Altair Juba", 2, 0, 2),
            ("Maju Guerra", 2, 0, 2),
        ])

    def test_jogo_sem_placar_final_nao_soma_pontos(self):
        jogo3 = criar_partida(data_hora=no_mes_atual(2))
        self.palpitar(self.maju, jogo3, 5, 0)
        ano, mes = BolaoService.mes_atual()
        maju = next(c for c in BolaoService().ranking(self.consulado, ano, mes) if c.nome == "Maju Guerra")
        self.assertEqual((maju.pontos, maju.jogos), (2, 2))

    def test_pagina_do_ranking_mostra_lider_e_palpites_dos_jogos(self):
        self.client.force_login(self.maju)
        resposta = self.client.get(self.url_ranking)
        self.assertContains(resposta, "Liderando")
        self.assertContains(resposta, "Nathalia Francine")
        self.assertContains(resposta, ">Você<")
        self.assertContains(resposta, "Santa Cruz 2 x 1")

    def test_top3_na_pagina_do_consulado(self):
        self.client.force_login(self.maju)
        resposta = self.client.get(self.url_consulado)
        self.assertEqual([c.nome for c in resposta.context["bolao"]["top"]], ["Nathalia Francine", "Altair Juba", "Maju Guerra"])

    def test_mensagem_do_whatsapp_com_lider_e_top5(self):
        ano, mes = BolaoService.mes_atual()
        servico = BolaoService()
        ranking = servico.ranking(self.consulado, ano, mes)
        texto = unquote(servico.link_whatsapp(self.consulado, ano, mes, ranking).split("=", 1)[1])
        self.assertIn("*Bolão Coral ·", texto)
        self.assertIn("*Nathalia Francine* na liderança com 6 pontos", texto)
        self.assertIn("🥇 Nathalia Francine · 6 pts", texto)
        self.assertIn("🥈 Altair Juba · 2 pts", texto)

    def test_pdf_do_ranking(self):
        self.client.force_login(self.maju)
        resposta = self.client.get(reverse("web:bolao-pdf", args=[self.consulado.pk]))
        self.assertEqual(resposta["Content-Type"], "application/pdf")
        self.assertTrue(resposta.content.startswith(b"%PDF"))
        self.assertIn("attachment;", resposta["Content-Disposition"])


class CriacaoTests(Cenario):
    def setUp(self):
        super().setUp()
        BolaoConsulado.objects.all().delete()
        self.url_criar = reverse("web:bolao-criar", args=[self.consulado.pk])

    def test_sem_bolao_criado_membro_ve_aviso_e_nao_palpita(self):
        self.client.force_login(self.maju)
        resposta = self.client.get(self.url_consulado)
        self.assertContains(resposta, "ainda não criou o seu Bolão Coral")
        self.assertNotContains(resposta, "Criar o Bolão Coral")
        self.assertVoltaAoConsulado(self.client.get(self.url_ranking), sem_secao=False)
        resposta = self.client.post(
            reverse("web:bolao-palpite", args=[self.consulado.pk, self.proximo.pk]),
            {"gols_santa_cruz": "1", "gols_adversario": "0"},
        )
        self.assertVoltaAoConsulado(resposta, sem_secao=False)
        self.assertFalse(PalpiteBolao.objects.exists())

    def test_embaixador_cria_o_bolao(self):
        self.client.force_login(self.embaixador)
        self.assertContains(self.client.get(self.url_consulado), "Criar o Bolão Coral")
        resposta = self.client.post(self.url_criar)
        self.assertRedirects(resposta, self.url_consulado + "#bolao", fetch_redirect_response=False)
        self.assertEqual(BolaoConsulado.objects.get().criado_por, self.embaixador)
        self.assertContains(self.client.get(self.url_consulado), "Salvar palpite")

    def test_membro_com_cargo_cria_e_sem_cargo_nao(self):
        self.client.force_login(self.maju)
        self.assertIn("Só o embaixador e os membros com cargo", mensagens(self.client.post(self.url_criar)))
        self.assertFalse(BolaoConsulado.objects.exists())
        self.client.force_login(self.tesoureiro)
        self.client.post(self.url_criar)
        self.client.post(self.url_criar)
        self.assertEqual(BolaoConsulado.objects.count(), 1)

    def test_quem_nao_e_do_consulado_nao_ve_o_aviso_nem_cria(self):
        de_fora = criar_usuario(TipoUsuario.RESPONSAVEL_CONSULADO, nome="Embaixador de outro consulado")
        criar_consulado(responsavel=de_fora, nome="Consulado Recife")
        self.client.force_login(de_fora)
        self.assertNotContains(self.client.get(self.url_consulado), 'id="bolao"')
        self.assertVoltaAoConsulado(self.client.post(self.url_criar))
        self.assertFalse(BolaoConsulado.objects.exists())

    def test_admin_ve_o_aviso_mas_nao_cria(self):
        self.client.force_login(criar_usuario(TipoUsuario.ADMIN, nome="Admin"))
        resposta = self.client.get(self.url_consulado)
        self.assertContains(resposta, "ainda não criou o seu Bolão Coral")
        self.assertNotContains(resposta, "Criar o Bolão Coral")
        self.client.post(self.url_criar)
        self.assertFalse(BolaoConsulado.objects.exists())


class VariosConsuladosTests(Cenario):
    """Quem é membro de dois consulados participa de cada bolão separadamente."""

    def setUp(self):
        super().setUp()
        self.recife = criar_consulado(nome="Consulado Recife")
        self.bolao_recife = BolaoConsulado.objects.create(consulado=self.recife)
        MembroConsulado.objects.create(usuario=self.maju, consulado=self.recife)
        self.so_recife = criar_usuario(nome="Só do Recife")
        MembroConsulado.objects.create(usuario=self.so_recife, consulado=self.recife)

    def url_palpite(self, consulado):
        return reverse("web:bolao-palpite", args=[consulado.pk, self.proximo.pk])

    def test_palpites_separados_em_cada_bolao(self):
        self.client.force_login(self.maju)
        self.client.post(self.url_palpite(self.consulado), {"gols_santa_cruz": "2", "gols_adversario": "0"})
        self.client.post(self.url_palpite(self.recife), {"gols_santa_cruz": "1", "gols_adversario": "1"})
        jampa = PalpiteBolao.objects.get(bolao=self.bolao, usuario=self.maju)
        recife = PalpiteBolao.objects.get(bolao=self.bolao_recife, usuario=self.maju)
        self.assertEqual((jampa.gols_santa_cruz, jampa.gols_adversario), (2, 0))
        self.assertEqual((recife.gols_santa_cruz, recife.gols_adversario), (1, 1))
        self.assertContains(self.client.get(self.url_consulado), 'value="2"')

    def test_ranking_so_com_os_participantes_de_cada_consulado(self):
        jogo = criar_partida(data_hora=no_mes_atual(24), gols_santa_cruz=2, gols_adversario=0)
        self.palpitar(self.maju, jogo, 2, 0)
        self.palpitar(self.nathalia, jogo, 1, 0)
        self.palpitar(self.maju, jogo, 0, 0, bolao=self.bolao_recife)
        self.palpitar(self.so_recife, jogo, 2, 0, bolao=self.bolao_recife)
        ano, mes = BolaoService.mes_atual()
        jampa = BolaoService().ranking(self.consulado, ano, mes)
        recife = BolaoService().ranking(self.recife, ano, mes)
        self.assertEqual([(c.nome, c.pontos) for c in jampa], [("Maju Guerra", 3), ("Nathalia Francine", 1)])
        self.assertEqual([(c.nome, c.pontos) for c in recife], [("Só do Recife", 3), ("Maju Guerra", 0)])

    def test_nao_palpita_no_bolao_de_consulado_que_nao_participa(self):
        self.client.force_login(self.nathalia)
        resposta = self.client.post(self.url_palpite(self.recife), {"gols_santa_cruz": "1", "gols_adversario": "0"})
        self.assertVoltaAoConsulado(resposta, self.recife)
        self.assertFalse(PalpiteBolao.objects.filter(bolao=self.bolao_recife).exists())


class PremioTests(Cenario):
    def test_cargo_define_e_remove_o_premio(self):
        self.client.force_login(self.tesoureiro)
        url = reverse("web:bolao-premio", args=[self.consulado.pk])
        self.client.post(url, {"premio": "Camisa oficial para o 1º lugar"})
        ano, mes = BolaoService.mes_atual()
        self.assertEqual(BolaoService.premio(self.consulado, ano, mes), "Camisa oficial para o 1º lugar")
        self.assertContains(self.client.get(self.url_consulado), "Camisa oficial para o 1º lugar")
        self.client.post(url, {"premio": ""})
        self.assertFalse(PremioBolao.objects.exists())

    def test_admin_define_o_premio(self):
        self.client.force_login(criar_usuario(TipoUsuario.ADMIN, nome="Admin"))
        self.client.post(reverse("web:bolao-premio", args=[self.consulado.pk]), {"premio": "Ingresso no Arruda"})
        ano, mes = BolaoService.mes_atual()
        self.assertEqual(BolaoService.premio(self.consulado, ano, mes), "Ingresso no Arruda")

    def test_membro_sem_cargo_nao_define(self):
        self.client.force_login(self.maju)
        resposta = self.client.post(reverse("web:bolao-premio", args=[self.consulado.pk]), {"premio": "Churrasco"})
        self.assertIn("Só o embaixador e os membros com cargo", mensagens(resposta))
        self.assertFalse(PremioBolao.objects.exists())


class PlacarFinalNoAdminTests(TestCase):
    def setUp(self):
        self.client.force_login(criar_usuario(TipoUsuario.ADMIN))

    def dados(self, partida, **extra):
        return {
            "adversario": partida.adversario, "mando_campo": MandoCampo.CASA, "campeonato": partida.campeonato,
            "data_hora": timezone.localtime(partida.data_hora).strftime("%Y-%m-%dT%H:%M"), "canal_transmissao": "",
            "gols_santa_cruz": "", "gols_adversario": "", **extra,
        }

    def test_admin_lanca_o_placar_depois_do_jogo(self):
        jogo = criar_partida(data_hora=timezone.now() - timedelta(hours=3))
        self.client.post(reverse("web:admin-editar-partida", args=[jogo.pk]), self.dados(jogo, gols_santa_cruz="2", gols_adversario="0"))
        jogo.refresh_from_db()
        self.assertEqual((jogo.gols_santa_cruz, jogo.gols_adversario), (2, 0))

    def test_placar_precisa_dos_dois_numeros_e_do_jogo_iniciado(self):
        passado = criar_partida(data_hora=timezone.now() - timedelta(hours=3))
        resposta = self.client.post(reverse("web:admin-editar-partida", args=[passado.pk]), self.dados(passado, gols_santa_cruz="2"))
        self.assertContains(resposta, "Informe os gols do Santa Cruz e do adversário")
        futuro = criar_partida(data_hora=timezone.now() + timedelta(days=1))
        resposta = self.client.post(
            reverse("web:admin-editar-partida", args=[futuro.pk]), self.dados(futuro, gols_santa_cruz="1", gols_adversario="0"),
        )
        self.assertContains(resposta, "O placar final só pode ser lançado depois do início do jogo.")
        futuro.refresh_from_db()
        self.assertFalse(futuro.tem_placar)
