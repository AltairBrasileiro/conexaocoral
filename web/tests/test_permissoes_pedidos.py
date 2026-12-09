"""Pedidos de entrada: embaixador e membros com cargo aceitam; troca de embaixador; coração do Apoie."""
from __future__ import annotations

from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from core.models import Consulado, MembroConsulado, SolicitacaoMembro, StatusAprovacao, TipoUsuario
from core.services import ConsuladoService
from core.tests.factories import criar_consulado, criar_usuario


def mensagens(resposta) -> list[str]:
    return [str(m) for m in get_messages(resposta.wsgi_request)]


class Cenario(TestCase):
    def setUp(self):
        self.embaixador = criar_usuario(TipoUsuario.RESPONSAVEL_CONSULADO, nome="Rubens Sousa")
        self.consulado = criar_consulado(responsavel=self.embaixador, nome="Consulado CoralJampa")
        MembroConsulado.objects.create(usuario=self.embaixador, consulado=self.consulado)
        self.secretario = criar_usuario(nome="Juba")
        MembroConsulado.objects.create(usuario=self.secretario, consulado=self.consulado, cargo="Secretário(a)")
        self.membro = criar_usuario(nome="Membro Comum")
        MembroConsulado.objects.create(usuario=self.membro, consulado=self.consulado)
        self.novo = criar_usuario(nome="Torcedor Novo")
        self.pedido = SolicitacaoMembro.objects.create(usuario=self.novo, consulado=self.consulado)
        self.responder = reverse("web:responder-pedido-entrada", args=[self.pedido.pk])
        self.pagina_membros = reverse("web:membros", args=[self.consulado.pk])

    def eh_membro(self, usuario) -> bool:
        return MembroConsulado.objects.filter(usuario=usuario, consulado=self.consulado).exists()


class MembroComCargoAceitaTests(Cenario):
    def test_membro_com_cargo_ve_os_pedidos_e_aprova(self):
        self.client.force_login(self.secretario)
        pagina = self.client.get(self.pagina_membros)
        self.assertEqual(pagina.status_code, 200)
        self.assertContains(pagina, "Torcedor Novo")
        self.assertNotContains(pagina, "Cadastrar membro")  # cadastro, cargos e remoção são do embaixador
        self.client.post(self.responder, {"decisao": "aprovar"})
        self.assertTrue(self.eh_membro(self.novo))
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.respondido_por, self.secretario)

    def test_membro_com_cargo_recusa(self):
        self.client.force_login(self.secretario)
        self.client.post(self.responder, {"decisao": "recusar"})
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.status_aprovacao, StatusAprovacao.REJEITADO)

    def test_membro_com_cargo_nao_cadastra_membro(self):
        self.client.force_login(self.secretario)
        resposta = self.client.post(self.pagina_membros, {"email": "x@coral.com", "nome": "X"})
        self.assertEqual(resposta.status_code, 403)

    def test_membro_sem_cargo_nao_aceita(self):
        self.client.force_login(self.membro)
        self.assertEqual(self.client.get(self.pagina_membros).status_code, 403)
        self.assertEqual(self.client.post(self.responder, {"decisao": "aprovar"}).status_code, 403)
        self.assertFalse(self.eh_membro(self.novo))

    def test_cargo_de_outro_consulado_nao_vale(self):
        outro = criar_consulado()
        MembroConsulado.objects.create(usuario=self.membro, consulado=outro, cargo="Tesoureiro(a)")
        self.client.force_login(self.membro)
        self.assertEqual(self.client.post(self.responder, {"decisao": "aprovar"}).status_code, 403)


class DecisaoObrigatoriaTests(Cenario):
    def test_envio_sem_decisao_nao_vira_recusa(self):
        self.client.force_login(self.embaixador)
        resposta = self.client.post(self.responder, {})
        self.assertRedirects(resposta, self.pagina_membros)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.status_aprovacao, StatusAprovacao.PENDENTE)
        self.assertIn("Não foi possível identificar a sua decisão", " ".join(mensagens(resposta)))

    def test_api_exige_a_decisao_e_aceita_membro_com_cargo(self):
        api = APIClient()
        api.force_authenticate(self.secretario)
        url = f"/api/v1/consulados/{self.consulado.pk}/responder-entrada/"
        self.assertEqual(api.post(url, {"solicitacao": self.pedido.pk}, format="json").status_code, 400)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.status_aprovacao, StatusAprovacao.PENDENTE)
        self.assertEqual(api.get(f"/api/v1/consulados/{self.consulado.pk}/solicitacoes-entrada/").status_code, 200)
        resposta = api.post(url, {"solicitacao": self.pedido.pk, "aprovar": True}, format="json")
        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertTrue(self.eh_membro(self.novo))

    def test_api_membro_sem_cargo_nao_responde(self):
        api = APIClient()
        api.force_authenticate(self.membro)
        url = f"/api/v1/consulados/{self.consulado.pk}/responder-entrada/"
        self.assertEqual(api.post(url, {"solicitacao": self.pedido.pk, "aprovar": True}, format="json").status_code, 403)


class PainelMostraOsPedidosTests(Cenario):
    def test_painel_abre_no_consulado_com_pedidos(self):
        # O "Bancários" vem antes em ordem alfabética, mas o pedido está no CoralJampa.
        bancarios = criar_consulado(nome="Consulado Coral Bancários")
        MembroConsulado.objects.create(usuario=self.secretario, consulado=bancarios, cargo="Diretor(a) social")
        self.client.force_login(self.secretario)
        resposta = self.client.get(reverse("web:painel"))
        self.assertEqual(resposta.context["consulado"], self.consulado)
        self.assertContains(resposta, "1 pedido para entrar")

    def test_numero_de_pedidos_na_aba_painel(self):
        self.client.force_login(self.secretario)
        resposta = self.client.get(reverse("web:aliados"))
        self.assertEqual(resposta.context["pedidos_pendentes"], 1)
        self.assertContains(resposta, 'class="aba__contador"')
        self.client.force_login(self.membro)
        self.assertNotContains(self.client.get(reverse("web:aliados")), 'class="aba__contador"')


class TrocaDeEmbaixadorTests(Cenario):
    def setUp(self):
        super().setUp()
        self.admin = criar_usuario(TipoUsuario.ADMIN)
        self.url = reverse("web:trocar-embaixador", args=[self.consulado.pk])

    def test_admin_troca_o_embaixador(self):
        self.client.force_login(self.admin)
        self.client.post(self.url, {"email": self.novo.email})
        self.consulado.refresh_from_db()
        self.novo.refresh_from_db()
        self.embaixador.refresh_from_db()
        self.assertEqual(self.consulado.responsavel, self.novo)
        self.assertEqual(self.novo.tipo_usuario, TipoUsuario.RESPONSAVEL_CONSULADO)
        self.assertTrue(self.eh_membro(self.novo))
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.status_aprovacao, StatusAprovacao.APROVADO)
        # O anterior continua membro e, sem outro consulado, volta a ser torcedor.
        self.assertTrue(self.eh_membro(self.embaixador))
        self.assertEqual(self.embaixador.tipo_usuario, TipoUsuario.TORCEDOR)

    def test_anterior_com_outro_consulado_continua_embaixador(self):
        criar_consulado(responsavel=self.embaixador)
        self.client.force_login(self.admin)
        self.client.post(self.url, {"email": self.novo.email})
        self.embaixador.refresh_from_db()
        self.assertEqual(self.embaixador.tipo_usuario, TipoUsuario.RESPONSAVEL_CONSULADO)

    def test_email_inexistente_e_so_admin(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(self.url, {"email": "ninguem@coral.com"})
        self.assertIn("Nenhuma conta encontrada", " ".join(mensagens(resposta)))
        self.client.force_login(self.embaixador)
        self.assertEqual(self.client.post(self.url, {"email": self.novo.email}).status_code, 403)
        self.assertEqual(Consulado.objects.get(pk=self.consulado.pk).responsavel, self.embaixador)

    def test_papel_de_embaixador_sem_consulado_gera_aviso(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(
            reverse("web:admin-papel-usuario", args=[self.membro.pk]),
            {"tipo_usuario": TipoUsuario.RESPONSAVEL_CONSULADO},
        )
        self.assertIn("ainda não é embaixador de nenhum consulado", " ".join(mensagens(resposta)))
        self.assertContains(self.client.get(reverse("web:admin-usuarios")), "Sem consulado")

    def test_admin_edita_as_fotos(self):
        self.assertTrue(ConsuladoService().pode_editar_fotos(self.admin, self.consulado))


class CoracaoDoApoieTests(TestCase):
    def setUp(self):
        self.client.force_login(criar_usuario())

    def test_coracao_aparece_e_leva_ao_apoie(self):
        resposta = self.client.get(reverse("web:consulados"))
        self.assertContains(resposta, "data-coracao-apoio")
        self.assertContains(resposta, f'class="coracao-apoio" href="{reverse("web:apoie")}"')

    def test_coracao_nao_aparece_na_propria_pagina_do_apoie(self):
        self.assertNotContains(self.client.get(reverse("web:apoie")), "data-coracao-apoio")

    def test_coracao_some_de_formularios_e_conta(self):
        for rota in ("web:minha-conta", "web:reportar", "web:solicitar-consulado", "web:meus-negocios"):
            with self.subTest(rota=rota):
                resposta = self.client.get(reverse(rota))
                self.assertNotContains(resposta, "data-coracao-apoio")
                self.assertNotContains(resposta, "conteudo--com-coracao")

    def test_convite_usa_o_conexao_coral(self):
        resposta = self.client.get(reverse("web:partidas"))
        self.assertContains(resposta, "Apoie o Conexão Coral</strong>")

    def test_visitante_nao_ve_o_coracao(self):
        self.client.logout()
        self.assertNotContains(self.client.get(reverse("web:inicio")), "data-coracao-apoio")
