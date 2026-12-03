"""Membros do consulado com nome e foto: visível para todos os integrantes, protegido para quem é de fora."""
from __future__ import annotations

import io
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from core.models import MembroConsulado, TipoUsuario
from core.tests.factories import criar_consulado, criar_usuario

MEDIA_TESTE = tempfile.mkdtemp(prefix="coral-media-membros-")


def tearDownModule():
    shutil.rmtree(MEDIA_TESTE, ignore_errors=True)


def imagem_png() -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new("RGB", (40, 40), (11, 11, 11)).save(buffer, format="PNG")
    return SimpleUploadedFile("foto.png", buffer.getvalue(), content_type="image/png")


@override_settings(MEDIA_ROOT=MEDIA_TESTE)
class MembrosComFotoTests(TestCase):
    def setUp(self):
        self.embaixador = criar_usuario(TipoUsuario.RESPONSAVEL_CONSULADO, nome="Rubens Sousa")
        self.consulado = criar_consulado(responsavel=self.embaixador, nome="Consulado CoralJampa")
        MembroConsulado.objects.create(usuario=self.embaixador, consulado=self.consulado)
        self.tesoureiro = criar_usuario(nome="Altair Juba", foto=imagem_png())
        MembroConsulado.objects.create(usuario=self.tesoureiro, consulado=self.consulado, cargo="Tesoureiro(a)")
        self.comum = criar_usuario(nome="Maju Guerra")
        MembroConsulado.objects.create(usuario=self.comum, consulado=self.consulado)
        self.url = reverse("web:consulado", args=[self.consulado.pk])

    def test_membro_sem_cargo_ve_todos_com_nome_e_foto(self):
        self.client.force_login(self.comum)
        resposta = self.client.get(self.url)
        self.assertTrue(resposta.context["ve_membros"])
        self.assertContains(resposta, "Membros do consulado")
        self.assertContains(resposta, self.tesoureiro.foto.url)  # foto do perfil
        self.assertContains(resposta, 'title="Rubens Sousa">Rubens<')
        self.assertContains(resposta, ">Você<")  # o próprio usuário
        # Só nome e foto: nada de e-mail nem telefone.
        self.assertNotContains(resposta, self.tesoureiro.email)

    def test_ordem_embaixador_cargos_e_depois_os_demais(self):
        self.client.force_login(self.comum)
        nomes = [p["nome"] for p in self.client.get(self.url).context["membros_visiveis"]]
        self.assertEqual(nomes, ["Rubens Sousa", "Altair Juba", "Maju Guerra"])

    def test_iniciais_nas_cores_preto_branco_vermelho_para_quem_nao_tem_foto(self):
        self.client.force_login(self.comum)
        pessoas = self.client.get(self.url).context["membros_visiveis"]
        sem_foto = [p for p in pessoas if not p["foto"]]
        self.assertEqual([p["cor"] for p in sem_foto], ["preto", "branco"])
        self.assertEqual(sem_foto[0]["iniciais"], "RS")

    def test_mostra_oito_e_o_restante_em_ver_todos(self):
        for i in range(8):
            u = criar_usuario(nome=f"Torcedor {i:02d}")
            MembroConsulado.objects.create(usuario=u, consulado=self.consulado)
        self.client.force_login(self.comum)
        resposta = self.client.get(self.url)
        self.assertEqual(len(resposta.context["membros_visiveis"]), 8)
        self.assertEqual(len(resposta.context["membros_ocultos"]), 3)
        self.assertContains(resposta, "Ver todos (11)")

    def test_quem_e_de_fora_ve_so_a_equipe_e_o_convite(self):
        self.client.force_login(criar_usuario(nome="Visitante"))
        resposta = self.client.get(self.url)
        self.assertFalse(resposta.context["ve_membros"])
        self.assertContains(resposta, "Equipe do consulado")
        self.assertContains(resposta, "A lista de membros com nome e foto é exclusiva para quem faz parte.")
        self.assertNotContains(resposta, self.tesoureiro.foto.url)
        self.assertNotContains(resposta, "Maju Guerra")

    def test_conta_bloqueada_nao_aparece(self):
        self.comum.is_active = False
        self.comum.save(update_fields=["is_active"])
        self.client.force_login(self.embaixador)
        nomes = [p["nome"] for p in self.client.get(self.url).context["membros_visiveis"]]
        self.assertNotIn("Maju Guerra", nomes)
