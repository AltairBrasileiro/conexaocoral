"""Ganhos rápidos de experiência: como chegar, agenda (.ics), WhatsApp, e-mail do pedido, prévia do link e mapa."""
from __future__ import annotations

from urllib.parse import unquote

from django.core import mail
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from core.models import FotoConsulado, MembroConsulado, SolicitacaoMembro, StatusAprovacao, TipoUsuario
from core.tests.factories import criar_carona, criar_consulado, criar_evento, criar_partida, criar_usuario


class Base(TestCase):
    def setUp(self):
        self.embaixador = criar_usuario(TipoUsuario.RESPONSAVEL_CONSULADO, nome="Rubens Sousa")
        self.consulado = criar_consulado(
            responsavel=self.embaixador, nome="Consulado CoralJampa", latitude="-7.115000", longitude="-34.863000",
            descricao="O bar dos tricolores em João Pessoa.",
        )
        self.membro = criar_usuario(nome="Maju Guerra")
        MembroConsulado.objects.create(usuario=self.membro, consulado=self.consulado)
        self.url_consulado = reverse("web:consulado", args=[self.consulado.pk])


class ComoChegarTests(Base):
    def test_botoes_de_rota_na_pagina_do_consulado(self):
        self.client.force_login(self.membro)
        resposta = self.client.get(self.url_consulado)
        self.assertContains(resposta, "https://www.google.com/maps/dir/?api=1&amp;destination=-7.115000,-34.863000")
        self.assertContains(resposta, "https://waze.com/ul?ll=-7.115000,-34.863000&amp;navigate=yes")

    def test_rota_no_resumo_do_mapa(self):
        self.client.force_login(self.membro)
        dados = self.client.get(reverse("web:consulados")).context["consulados"]
        self.assertEqual(dados[0]["rota"], self.consulado.link_como_chegar)

    def test_mapa_nao_faz_uma_consulta_por_consulado(self):
        self.client.force_login(self.membro)
        with CaptureQueriesContext(connection) as com_um:
            self.client.get(reverse("web:consulados"))
        for n in range(4):
            outro = criar_consulado(nome=f"Consulado {n}")
            FotoConsulado.objects.create(consulado=outro, url="https://exemplo.com/foto.jpg")
        with CaptureQueriesContext(connection) as com_cinco:
            self.client.get(reverse("web:consulados"))
        self.assertEqual(len(com_um), len(com_cinco))


class AgendaTests(Base):
    def test_evento_vira_arquivo_ics(self):
        evento = criar_evento(self.consulado, titulo="Resenha, pós-jogo; com petiscos")
        self.client.force_login(self.membro)
        resposta = self.client.get(reverse("web:evento-agenda", args=[evento.pk]))
        self.assertEqual(resposta["Content-Type"], "text/calendar; charset=utf-8")
        self.assertIn('filename="resenha-pos-jogo-com-petiscos.ics"', resposta["Content-Disposition"])
        texto = resposta.content.decode()
        self.assertIn("BEGIN:VEVENT", texto)
        self.assertIn("SUMMARY:Resenha\\, pós-jogo\\; com petiscos", texto)
        self.assertIn(f"UID:evento-{evento.pk}@conexaocoral", texto)
        self.assertIn("LOCATION:Consulado CoralJampa · ", texto)
        self.assertIn("TRIGGER:-PT120M", texto)
        self.assertTrue(all(len(linha.encode()) <= 75 for linha in texto.split("\r\n")))

    def test_partida_vira_arquivo_ics(self):
        partida = criar_partida(adversario="Náutico", canal_transmissao="Premiere")
        self.client.force_login(self.membro)
        texto = self.client.get(reverse("web:partida-agenda", args=[partida.pk])).content.decode()
        self.assertIn("SUMMARY:⚽ Santa Cruz x Náutico", texto)
        self.assertIn("Transmissão: Premiere", texto)

    def test_botoes_de_agenda_nas_paginas(self):
        partida = criar_partida()
        evento = criar_evento(self.consulado)
        self.client.force_login(self.membro)
        self.assertContains(self.client.get(self.url_consulado), reverse("web:evento-agenda", args=[evento.pk]))
        self.assertContains(self.client.get(self.url_consulado), reverse("web:partida-agenda", args=[partida.pk]))
        self.assertContains(self.client.get(reverse("web:partidas")), reverse("web:partida-agenda", args=[partida.pk]))

    def test_visitante_baixa_so_o_evento_aberto_a_todos(self):
        aberto = criar_evento(self.consulado)
        exclusivo = criar_evento(self.consulado, exclusivo_membros=True)
        self.assertEqual(self.client.get(reverse("web:evento-agenda", args=[aberto.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("web:evento-agenda", args=[exclusivo.pk])).status_code, 302)


class CompartilharTests(Base):
    def test_evento_com_mensagem_pronta_no_whatsapp(self):
        evento = criar_evento(self.consulado, titulo="Telão da final", limite_vagas=40)
        self.client.force_login(self.membro)
        html = self.client.get(self.url_consulado).content.decode()
        inicio = html.index("https://wa.me/?text=")
        link = html[inicio:html.index('"', inicio)].replace("&amp;", "&")
        texto = unquote(link.split("=", 1)[1])
        self.assertIn("*Telão da final*", texto)
        self.assertIn("📍 Consulado CoralJampa", texto)
        self.assertIn("Vagas limitadas: 40", texto)
        self.assertTrue(texto.endswith(reverse("web:evento", args=[evento.pk])))

    def test_carona_com_vagas_pode_ser_divulgada(self):
        criar_carona(self.consulado)
        self.client.force_login(self.membro)
        resposta = self.client.get(self.url_consulado)
        self.assertContains(resposta, "Divulgar no grupo")
        self.assertContains(resposta, "Carona%20Coral")


class EmailDoPedidoTests(Base):
    def responder(self, decisao):
        novo = criar_usuario(nome="Torcedor Novo", email="novo@coral.com")
        pedido = SolicitacaoMembro.objects.create(usuario=novo, consulado=self.consulado)
        self.client.force_login(self.embaixador)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("web:responder-pedido-entrada", args=[pedido.pk]), {"decisao": decisao})
        return pedido

    def test_aprovado_recebe_boas_vindas(self):
        self.responder("aprovar")
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["novo@coral.com"])
        self.assertIn("Bem-vindo ao Consulado CoralJampa", email.subject)
        self.assertIn(self.url_consulado, email.body)
        self.assertIn("Você agora é membro!", email.alternatives[0][0])

    def test_recusado_recebe_o_caminho_para_outros_consulados(self):
        pedido = self.responder("recusar")
        pedido.refresh_from_db()
        self.assertEqual(pedido.status_aprovacao, StatusAprovacao.REJEITADO)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("não foi aprovado", mail.outbox[0].body)
        self.assertIn(reverse("web:consulados"), mail.outbox[0].body)


class PreviaDoLinkTests(Base):
    def test_link_de_consulado_mostra_a_previa_do_consulado(self):
        FotoConsulado.objects.create(consulado=self.consulado, url="https://exemplo.com/capa.jpg")
        resposta = self.client.get(self.url_consulado, follow=True)  # sem login: cai na tela de login
        self.assertContains(resposta, '<meta property="og:title" content="Consulado CoralJampa · Conexão Coral">')
        self.assertContains(resposta, 'content="O bar dos tricolores em João Pessoa."')
        self.assertContains(resposta, '<meta property="og:image" content="https://exemplo.com/capa.jpg">')
        self.assertContains(resposta, f'<meta property="og:url" content="http://testserver{self.url_consulado}">')

    def test_link_do_bolao_tambem(self):
        resposta = self.client.get(reverse("web:bolao", args=[self.consulado.pk]), follow=True)
        self.assertContains(resposta, 'content="Bolão Coral · Consulado CoralJampa · Conexão Coral"')

    def test_consulado_nao_aprovado_fica_com_a_previa_padrao(self):
        pendente = criar_consulado(nome="Consulado Secreto", status_aprovacao=StatusAprovacao.PENDENTE)
        resposta = self.client.get(reverse("web:consulado", args=[pendente.pk]), follow=True)
        self.assertNotContains(resposta, "Consulado Secreto")
        self.assertContains(resposta, '<meta property="og:title" content="Conexão Coral · A Nação Tricolor conectada">')

    def test_landing_tem_a_imagem_padrao(self):
        resposta = self.client.get(reverse("web:inicio"))
        self.assertContains(resposta, 'content="http://testserver/static/web/og-conexao-coral.png"')
        self.assertContains(resposta, '<meta name="twitter:card" content="summary_large_image">')
