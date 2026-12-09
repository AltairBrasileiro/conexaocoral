"""Configuração do Django Admin."""
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm

from core.models import (
    Aliado,
    BolaoConsulado,
    Carona,
    Consulado,
    Evento,
    FotoConsulado,
    MembroConsulado,
    LembreteBolao,
    PalpiteBolao,
    Partida,
    PremioBolao,
    PresencaEvento,
    Reporte,
    ReservaCarona,
    SolicitacaoMembro,
    StatusAprovacao,
    TokenWhitelist,
    Usuario,
)
from core.services import ConsuladoService


class UsuarioCreationForm(UserCreationForm):
    """Formulário de criação sem o campo username do auth.User."""

    class Meta(UserCreationForm.Meta):
        model = Usuario
        fields = ("email", "nome", "tipo_usuario")
        field_classes = {}


class UsuarioChangeForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = Usuario
        fields = "__all__"
        field_classes = {}


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    """UserAdmin adaptado para login por e-mail (sem username/first/last name)."""

    form = UsuarioChangeForm
    add_form = UsuarioCreationForm

    ordering = ("nome",)
    list_display = ("nome", "email", "tipo_usuario", "is_active", "criado_em")
    list_filter = ("tipo_usuario", "is_active", "is_staff")
    search_fields = ("nome", "email")
    readonly_fields = ("criado_em", "last_login")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Dados pessoais", {"fields": ("nome", "data_nascimento", "cpf", "telefone", "endereco", "foto", "tipo_usuario", "mostrar_aniversario")}),
        ("Permissões", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Datas", {"fields": ("last_login", "criado_em")}),
    )
    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": ("email", "nome", "tipo_usuario", "password1", "password2"),
        }),
    )


@admin.action(description="Aprovar selecionados")
def aprovar(modeladmin, request, queryset):
    queryset.update(status_aprovacao=StatusAprovacao.APROVADO)


@admin.action(description="Rejeitar selecionados")
def rejeitar(modeladmin, request, queryset):
    fields = {"status_aprovacao": StatusAprovacao.REJEITADO}
    if queryset.model is Aliado:
        fields["selo_verificado"] = False  # respeita a CheckConstraint do selo
    queryset.update(**fields)


@admin.action(description="Aprovar selecionados (o solicitante torcedor vira embaixador)")
def aprovar_consulados(modeladmin, request, queryset):
    # Passa pelo serviço para promover o solicitante, como na aba "Solicitações" do painel.
    servico = ConsuladoService()
    for consulado in queryset.exclude(status_aprovacao=StatusAprovacao.APROVADO).select_related("responsavel"):
        servico.aprovar_solicitacao(consulado, moderador=request.user)


@admin.action(description="Rejeitar selecionados")
def rejeitar_consulados(modeladmin, request, queryset):
    servico = ConsuladoService()
    for consulado in queryset.exclude(status_aprovacao=StatusAprovacao.REJEITADO):
        servico.rejeitar_solicitacao(consulado, moderador=request.user)


class MembroInline(admin.TabularInline):
    model = MembroConsulado
    extra = 0
    raw_id_fields = ("usuario",)
    readonly_fields = ("data_filiacao",)


class FotoInline(admin.TabularInline):
    model = FotoConsulado
    extra = 1


@admin.register(Consulado)
class ConsuladoAdmin(admin.ModelAdmin):
    list_display = ("nome", "responsavel", "status_aprovacao", "criado_em")
    list_filter = ("status_aprovacao",)
    search_fields = ("nome", "endereco")
    raw_id_fields = ("responsavel",)
    actions = (aprovar_consulados, rejeitar_consulados)
    inlines = (FotoInline, MembroInline)


@admin.register(Partida)
class PartidaAdmin(admin.ModelAdmin):
    list_display = ("adversario", "mando_campo", "campeonato", "data_hora")
    list_filter = ("mando_campo", "campeonato")
    date_hierarchy = "data_hora"


@admin.register(Evento)
class EventoAdmin(admin.ModelAdmin):
    list_display = ("titulo", "consulado", "data_hora_inicio", "exclusivo_membros", "status_aprovacao")
    list_filter = ("status_aprovacao", "exclusivo_membros")
    search_fields = ("titulo",)
    actions = (aprovar, rejeitar)


@admin.register(PresencaEvento)
class PresencaEventoAdmin(admin.ModelAdmin):
    list_display = ("usuario", "evento", "data_confirmacao")
    raw_id_fields = ("usuario", "evento")


class ReservaCaronaInline(admin.TabularInline):
    model = ReservaCarona
    extra = 0
    raw_id_fields = ("usuario", "checkin_por")
    readonly_fields = ("reservado_em",)


@admin.register(Carona)
class CaronaAdmin(admin.ModelAdmin):
    list_display = ("__str__", "consulado", "motorista", "data_hora_encontro", "expira_em", "vagas")
    list_filter = ("consulado",)
    search_fields = ("descricao", "motorista__nome", "consulado__nome")
    raw_id_fields = ("consulado", "motorista")
    date_hierarchy = "data_hora_encontro"
    inlines = (ReservaCaronaInline,)


@admin.register(Aliado)
class AliadoAdmin(admin.ModelAdmin):
    list_display = ("nome_negocio", "usuario", "categoria", "status_aprovacao", "selo_verificado")
    raw_id_fields = ("usuario",)
    list_filter = ("status_aprovacao", "categoria", "selo_verificado")
    search_fields = ("nome_negocio",)
    actions = (aprovar, rejeitar)


@admin.register(TokenWhitelist)
class TokenWhitelistAdmin(admin.ModelAdmin):
    list_display = ("usuario", "tipo_token", "criado_em", "expira_em")
    list_filter = ("tipo_token",)
    search_fields = ("usuario__email", "jti")
    readonly_fields = ("usuario", "jti", "tipo_token", "criado_em", "expira_em")


@admin.register(BolaoConsulado)
class BolaoConsuladoAdmin(admin.ModelAdmin):
    list_display = ("consulado", "criado_por", "criado_em")
    raw_id_fields = ("consulado", "criado_por")


@admin.register(PalpiteBolao)
class PalpiteBolaoAdmin(admin.ModelAdmin):
    list_display = ("usuario", "bolao", "partida", "gols_santa_cruz", "gols_adversario", "atualizado_em")
    list_filter = ("bolao__consulado", "partida__campeonato")
    raw_id_fields = ("bolao", "usuario", "partida")


@admin.register(LembreteBolao)
class LembreteBolaoAdmin(admin.ModelAdmin):
    list_display = ("usuario", "partida", "enviado_em")
    raw_id_fields = ("usuario", "partida")


@admin.register(PremioBolao)
class PremioBolaoAdmin(admin.ModelAdmin):
    list_display = ("consulado", "mes", "ano", "descricao")
    raw_id_fields = ("consulado", "atualizado_por")


@admin.register(SolicitacaoMembro)
class SolicitacaoMembroAdmin(admin.ModelAdmin):
    list_display = ("usuario", "consulado", "status_aprovacao", "criado_em", "respondido_por")
    list_filter = ("status_aprovacao",)
    search_fields = ("usuario__nome", "usuario__email", "consulado__nome")
    raw_id_fields = ("usuario", "consulado", "respondido_por")


@admin.register(Reporte)
class ReporteAdmin(admin.ModelAdmin):
    list_display = ("__str__", "usuario", "tipo", "status", "criado_em")
    list_filter = ("status", "tipo")
    search_fields = ("mensagem", "usuario__nome", "usuario__email")
    raw_id_fields = ("usuario", "resolvido_por")
