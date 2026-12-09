"""Médio prazo: página inicial "Meu consulado", lembrete do Bolão Coral e páginas públicas de consulado e evento."""
from __future__ import annotations

from datetime import date, timedelta
from io import StringIO

from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import (
    BolaoConsulado, LembreteBolao, MembroConsulado, PalpiteBolao, Partida, StatusAprovacao, TipoUsuario, Usuario,
)
from core.services.lembrete_bolao_service import LembreteBolaoService
from core.tests.factories import criar_carona, criar_consulado, criar_evento, criar_partida, criar_usuario


class Base(TestCase):
    def setUp(self):
        self.embaixador = criar_usuario(TipoUsuario.RESPONSAVEL_CONSULADO, nome="Rubens Sousa")
        self.consulado = criar_consulado(
            responsavel=self.embaixador, nome="Consulado CoralJampa", endereco="Av. Epitácio Pessoa, 1000",
            link_whatsapp="https://chat.whatsapp.com/grupo-secreto",
        )
        self.membro = criar_usuario(nome="Maju Guerra", email="maju@coral.com")
        MembroConsulado.objects.create(usuario=self.membro, consulado=self.consulado)
        self.url_consulado = reverse("web:consulado", args=[self.consulado.pk])

    def criar_bolao(self, consulado=None):
        consulado = consulado or self.consulado
        return BolaoConsulado.objects.create(consulado=consulado, criado_por=consulado.responsavel)


# --------------------------------------------------------------- Meu consulado
class InicioTests(Base):
    def test_membro_abre_o_app_no_meu_consulado(self):
        resposta = self._inicio(self.membro)
        self.assertTemplateUsed(resposta, "web/inicio.html")
        self.assertContains(resposta, "Olá, Maju!")
        self.assertContains(resposta, "Consulado CoralJampa")
        self.assertContains(resposta, f'href="{reverse("web:consulados")}"')  # o mapa a um toque

    def test_embaixador_tambem(self):
        self.assertTemplateUsed(self._inicio(self.embaixador), "web/inicio.html")

    def test_quem_nao_participa_de_consulado_continua_no_mapa(self):
        resposta = self._inicio(criar_usuario())
        self.assertTemplateUsed(resposta, "web/consulados.html")
        self.assertNotContains(resposta, "<span>Início</span>")

    def test_embaixador_de_consulado_em_analise_fica_no_mapa(self):
        dono = criar_usuario(TipoUsuario.RESPONSAVEL_CONSULADO)
        criar_consulado(responsavel=dono, status_aprovacao=StatusAprovacao.PENDENTE)
        self.assertTemplateUsed(self._inicio(dono), "web/consulados.html")

    def test_aba_inicio_so_para_quem_participa(self):
        self.client.force_login(self.membro)
        self.assertContains(self.client.get(reverse("web:partidas")), "<span>Início</span>")

    def test_falta_o_palpite_e_depois_o_palpite_feito(self):
        self.criar_bolao()
        partida = criar_partida(adversario="Náutico", data_hora=timezone.now() + timedelta(days=1))
        resposta = self._inicio(self.membro)
        self.assertContains(resposta, "Falta o seu palpite!")
        self.assertContains(resposta, f'{self.url_consulado}#bolao')
        PalpiteBolao.objects.create(
            bolao=self.consulado.bolao, usuario=self.membro, partida=partida, gols_santa_cruz=2, gols_adversario=1,
        )
        resposta = self._inicio(self.membro)
        self.assertNotContains(resposta, "Falta o seu palpite!")
        self.assertContains(resposta, "Seu palpite: Santa Cruz 2 x 1 Náutico")

    def test_sem_bolao_criado_nao_cobra_palpite(self):
        criar_partida(data_hora=timezone.now() + timedelta(days=1))
        self.assertNotContains(self._inicio(self.membro), "Falta o seu palpite")

    def test_eventos_e_caronas_dos_meus_consulados(self):
        evento = criar_evento(self.consulado, titulo="Telão da final", exclusivo_membros=True)
        criar_carona(self.consulado)
        outro = criar_consulado(nome="Consulado Distante")
        criar_evento(outro, titulo="Festa de outro consulado")
        resposta = self._inicio(self.membro)
        self.assertContains(resposta, "Telão da final")
        self.assertContains(resposta, f"{self.url_consulado}#evento-{evento.pk}")
        self.assertContains(resposta, "Carona de Rubens Sousa")
        self.assertNotContains(resposta, "Festa de outro consulado")

    def test_aniversariante_do_dia(self):
        hoje = timezone.localdate()
        aniversariante = criar_usuario(nome="Zé Aniversário", data_nascimento=date(1990, hoje.month, min(hoje.day, 28)))
        if (hoje.month, hoje.day) != (aniversariante.data_nascimento.month, aniversariante.data_nascimento.day):
            self.skipTest("dia 29 a 31: o teste usa o dia 28")
        MembroConsulado.objects.create(usuario=aniversariante, consulado=self.consulado)
        self.assertContains(self._inicio(self.membro), "Zé Aniversário")

    def test_login_leva_ao_inicio(self):
        resposta = self.client.post(reverse("web:login"), {"username": "maju@coral.com", "password": "SenhaForte#123"})
        self.assertRedirects(resposta, reverse("web:inicio"), fetch_redirect_response=False)

    def _inicio(self, usuario):
        self.client.force_login(usuario)
        return self.client.get(reverse("web:inicio"))


# ----------------------------------------------------------- lembrete do bolão
class LembreteDoBolaoTests(Base):
    def setUp(self):
        super().setUp()
        self.criar_bolao()
        self.partida = criar_partida(adversario="Sport", data_hora=timezone.now() + timedelta(hours=2))

    def test_lembra_quem_nao_palpitou(self):
        PalpiteBolao.objects.create(
            bolao=self.consulado.bolao, usuario=self.embaixador, partida=self.partida,
            gols_santa_cruz=1, gols_adversario=0,
        )
        enviados = LembreteBolaoService().enviar()
        self.assertEqual(enviados, 1)
        email = mail.outbox[0]
        self.assertEqual(email.to, ["maju@coral.com"])
        self.assertIn("Falta o seu palpite: Santa Cruz x Sport", email.subject)
        self.assertIn(f"{self.url_consulado}#bolao", email.body)
        self.assertIn(reverse("web:minha-conta"), email.body)
        self.assertIn("Dar o meu palpite", email.alternatives[0][0])

    def test_um_unico_lembrete_por_jogo(self):
        LembreteBolaoService().enviar()
        total = len(mail.outbox)
        self.assertEqual(LembreteBolaoService().enviar(), 0)
        self.assertEqual(len(mail.outbox), total)
        self.assertTrue(LembreteBolao.objects.filter(usuario=self.membro, partida=self.partida).exists())

    def test_jogo_distante_ainda_nao_e_lembrado(self):
        self.partida.data_hora = timezone.now() + timedelta(hours=5)
        self.partida.save()
        self.assertEqual(LembreteBolaoService().enviar(), 0)
        self.assertEqual(LembreteBolaoService().enviar(antecedencia=timedelta(hours=6)), 2)

    def test_jogo_ja_comecou_nao_e_lembrado(self):
        self.partida.data_hora = timezone.now() - timedelta(minutes=5)
        self.partida.save()
        self.assertEqual(LembreteBolaoService().enviar(), 0)

    def test_quem_desligou_o_lembrete_nao_recebe(self):
        Usuario.objects.filter(pk=self.membro.pk).update(lembrete_bolao=False)
        LembreteBolaoService().enviar()
        self.assertNotIn(["maju@coral.com"], [e.to for e in mail.outbox])

    def test_consulado_sem_bolao_e_quem_nao_e_membro_nao_recebem(self):
        sem_bolao = criar_consulado(nome="Consulado Sem Bolão")
        MembroConsulado.objects.create(usuario=criar_usuario(email="fora@coral.com"), consulado=sem_bolao)
        LembreteBolaoService().enviar()
        self.assertNotIn(["fora@coral.com"], [e.to for e in mail.outbox])

    def test_membro_de_dois_bolões_recebe_um_email_com_os_dois(self):
        outro = criar_consulado(nome="Consulado Recife")
        self.criar_bolao(outro)
        MembroConsulado.objects.create(usuario=self.membro, consulado=outro)
        LembreteBolaoService().enviar()
        da_maju = [e for e in mail.outbox if e.to == ["maju@coral.com"]]
        self.assertEqual(len(da_maju), 1)
        self.assertIn("Consulado CoralJampa", da_maju[0].body)
        self.assertIn("Consulado Recife", da_maju[0].body)

    def test_comando_do_cron(self):
        saida = StringIO()
        call_command("lembrar_bolao", stdout=saida)
        self.assertIn("2 lembrete(s) do Bolão Coral enviado(s).", saida.getvalue())

    def test_lembrete_desligado_em_minha_conta(self):
        self.client.force_login(self.membro)
        self.assertContains(self.client.get(reverse("web:minha-conta")), "Lembrar do meu palpite no Bolão Coral")
        self.client.post(reverse("web:atualizar-perfil"), {
            "nome": "Maju Guerra", "email": "maju@coral.com", "data_nascimento": "1995-04-10",
            "telefone": "(81) 98888-7777", "cpf": "529.982.247-25", "mostrar_aniversario": "on",
        })
        self.membro.refresh_from_db()
        self.assertFalse(self.membro.lembrete_bolao)
        self.assertTrue(self.membro.mostrar_aniversario)


# ------------------------------------------------------------ páginas públicas
class ConsuladoPublicoTests(Base):
    def test_visitante_ve_a_pagina_publica(self):
        aberto = criar_evento(self.consulado, titulo="Telão aberto a todos")
        criar_evento(self.consulado, titulo="Reunião só de membros", exclusivo_membros=True)
        resposta = self.client.get(self.url_consulado)
        self.assertTemplateUsed(resposta, "web/consulado_publico.html")
        self.assertContains(resposta, "Consulado CoralJampa")
        self.assertContains(resposta, "Av. Epitácio Pessoa, 1000")
        self.assertContains(resposta, "Telão aberto a todos")
        self.assertContains(resposta, reverse("web:evento", args=[aberto.pk]))
        self.assertContains(resposta, f"{reverse('web:cadastro')}?next={self.url_consulado}")

    def test_nada_de_dados_dos_membros(self):
        criar_evento(self.consulado, titulo="Reunião só de membros", exclusivo_membros=True)
        criar_carona(self.consulado)
        self.criar_bolao()
        resposta = self.client.get(self.url_consulado)
        for privado in ("Maju Guerra", "Rubens Sousa", "grupo-secreto", "Reunião só de membros", "Carona", 'id="bolao"'):
            self.assertNotContains(resposta, privado)

    def test_consulado_em_analise_pede_login(self):
        pendente = criar_consulado(status_aprovacao=StatusAprovacao.PENDENTE)
        resposta = self.client.get(reverse("web:consulado", args=[pendente.pk]))
        self.assertEqual(resposta.status_code, 302)
        self.assertTrue(resposta["Location"].startswith(reverse("web:login")))

    def test_quem_entrou_ve_a_pagina_completa(self):
        self.client.force_login(self.membro)
        self.assertTemplateUsed(self.client.get(self.url_consulado), "web/consulado_detalhe.html")


class EventoPublicoTests(Base):
    def test_visitante_ve_o_evento_com_previa(self):
        evento = criar_evento(self.consulado, titulo="Telão da final", descricao="Chopp gelado e muito Santa Cruz.")
        url = reverse("web:evento", args=[evento.pk])
        resposta = self.client.get(url)
        self.assertTemplateUsed(resposta, "web/evento_publico.html")
        self.assertContains(resposta, '<meta property="og:title" content="Telão da final · Consulado CoralJampa">')
        self.assertContains(resposta, "Chopp gelado e muito Santa Cruz.")
        self.assertContains(resposta, "Confirme a sua presença")
        self.assertContains(resposta, f"{reverse('web:login')}?next={url}")

    def test_evento_exclusivo_pede_login(self):
        evento = criar_evento(self.consulado, exclusivo_membros=True)
        resposta = self.client.get(reverse("web:evento", args=[evento.pk]))
        self.assertTrue(resposta["Location"].startswith(reverse("web:login")))

    def test_evento_nao_aprovado_pede_login(self):
        evento = criar_evento(self.consulado, status_aprovacao=StatusAprovacao.PENDENTE)
        self.assertEqual(self.client.get(reverse("web:evento", args=[evento.pk])).status_code, 302)

    def test_quem_entrou_vai_direto_ao_evento_no_consulado(self):
        evento = criar_evento(self.consulado)
        self.client.force_login(self.membro)
        resposta = self.client.get(reverse("web:evento", args=[evento.pk]))
        self.assertRedirects(resposta, f"{self.url_consulado}#evento-{evento.pk}", fetch_redirect_response=False)

    def test_exclusivo_continua_fechado_para_quem_nao_e_membro(self):
        evento = criar_evento(self.consulado, exclusivo_membros=True)
        self.client.force_login(criar_usuario())
        self.assertEqual(self.client.get(reverse("web:evento", args=[evento.pk])).status_code, 404)


class CadastroVoltaParaAPaginaTests(Base):
    dados = {
        "nome": "Ana Tricolor", "email": "ana@coral.com", "data_nascimento": "1995-04-10",
        "telefone": "(81) 98888-7777", "cpf": "529.982.247-25",
        "senha": "Arruda#Coral2026", "confirmacao": "Arruda#Coral2026",
    }

    def test_volta_para_o_consulado(self):
        resposta = self.client.post(reverse("web:cadastro"), {**self.dados, "next": self.url_consulado})
        self.assertRedirects(resposta, self.url_consulado, fetch_redirect_response=False)

    def test_ignora_endereco_de_outro_site(self):
        resposta = self.client.post(reverse("web:cadastro"), {**self.dados, "next": "https://golpe.com/"})
        self.assertRedirects(resposta, reverse("web:consulados"), fetch_redirect_response=False)


# --------------------------------------------------------------- ajustes pedidos
class AjustesTests(Base):
    def test_meus_consulados_e_a_primeira_secao_do_inicio(self):
        criar_partida(data_hora=timezone.now() + timedelta(days=1))
        self.client.force_login(self.membro)
        html = self.client.get(reverse("web:inicio")).content.decode()
        self.assertLess(html.index("Meu consulado</h2>"), html.index("Próximo jogo do Santa Cruz"))

    def test_aviso_do_palpite_fica_no_topo(self):
        self.criar_bolao()
        criar_partida(data_hora=timezone.now() + timedelta(days=1))
        self.client.force_login(self.membro)
        html = self.client.get(reverse("web:inicio")).content.decode()
        self.assertLess(html.index("Falta o seu palpite!"), html.index("Meu consulado</h2>"))

    def test_anteriores_a_esquerda_e_proximas_a_direita(self):
        self.client.force_login(self.membro)
        html = self.client.get(reverse("web:partidas")).content.decode()
        self.assertLess(html.index(">Anteriores</a>"), html.index(">Próximas</a>"))

    def test_so_o_admin_ve_as_acoes_de_partida(self):
        partida = criar_partida()
        self.client.force_login(self.membro)
        resposta = self.client.get(reverse("web:partidas"))
        self.assertNotContains(resposta, "Nova partida")
        self.assertNotContains(resposta, reverse("web:admin-editar-partida", args=[partida.pk]))
        self.client.force_login(criar_usuario(TipoUsuario.ADMIN))
        resposta = self.client.get(reverse("web:partidas"))
        self.assertContains(resposta, f'{reverse("web:admin-nova-partida")}?de=partidas')
        self.assertContains(resposta, f'{reverse("web:admin-editar-partida", args=[partida.pk])}?de=partidas')
        self.assertContains(resposta, reverse("web:admin-excluir-partida", args=[partida.pk]))

    def test_admin_cadastra_edita_e_exclui_pela_aba_partidas(self):
        self.client.force_login(criar_usuario(TipoUsuario.ADMIN))
        quando = (timezone.localtime() + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M")
        dados = {"adversario": "Náutico", "mando_campo": "CASA", "campeonato": "Pernambucano", "data_hora": quando}
        resposta = self.client.post(f'{reverse("web:admin-nova-partida")}?de=partidas', dados)
        self.assertRedirects(resposta, reverse("web:partidas"), fetch_redirect_response=False)
        partida = Partida.objects.get(adversario="Náutico")
        resposta = self.client.post(
            f'{reverse("web:admin-editar-partida", args=[partida.pk])}?de=partidas', {**dados, "adversario": "Sport"},
        )
        self.assertRedirects(resposta, reverse("web:partidas"), fetch_redirect_response=False)
        partida.refresh_from_db()
        self.assertEqual(partida.adversario, "Sport")
        resposta = self.client.post(reverse("web:admin-excluir-partida", args=[partida.pk]), {"de": "partidas"})
        self.assertRedirects(resposta, reverse("web:partidas"), fetch_redirect_response=False)
        self.assertFalse(Partida.objects.filter(pk=partida.pk).exists())

    def test_pelo_painel_continua_voltando_ao_painel(self):
        partida = criar_partida()
        self.client.force_login(criar_usuario(TipoUsuario.ADMIN))
        resposta = self.client.post(reverse("web:admin-excluir-partida", args=[partida.pk]))
        self.assertRedirects(resposta, reverse("web:admin-partidas"), fetch_redirect_response=False)

    def test_ninguem_alem_do_admin_mexe_nas_partidas(self):
        partida = criar_partida()
        for usuario in (self.membro, self.embaixador):
            self.client.force_login(usuario)
            self.assertEqual(self.client.get(reverse("web:admin-nova-partida")).status_code, 403)
            self.assertEqual(self.client.get(reverse("web:admin-editar-partida", args=[partida.pk])).status_code, 403)
            self.assertEqual(self.client.post(reverse("web:admin-excluir-partida", args=[partida.pk])).status_code, 403)
        self.assertTrue(Partida.objects.filter(pk=partida.pk).exists())
