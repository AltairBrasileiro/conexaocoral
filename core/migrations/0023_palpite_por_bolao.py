"""
Palpites passam a pertencer ao bolão de um consulado.

Os palpites antigos (um por jogo, que valiam em todos os consulados da pessoa)
são copiados para o bolão de cada consulado de que o autor é integrante. Esses
consulados ganham o seu bolão, para não perder o que já foi palpitado.
"""
import django.db.models.deletion
from django.db import migrations, models
from django.db.models import Q


def separar_por_consulado(apps, schema_editor):
    Palpite = apps.get_model("core", "PalpiteBolao")
    Bolao = apps.get_model("core", "BolaoConsulado")
    Consulado = apps.get_model("core", "Consulado")
    for palpite in list(Palpite.objects.filter(bolao__isnull=True)):
        consulados = Consulado.objects.filter(status_aprovacao="APROVADO").filter(
            Q(responsavel_id=palpite.usuario_id) | Q(filiacoes__usuario_id=palpite.usuario_id)
        ).distinct()
        for consulado in consulados:
            bolao, _ = Bolao.objects.get_or_create(consulado=consulado)
            Palpite.objects.get_or_create(
                bolao=bolao, usuario_id=palpite.usuario_id, partida_id=palpite.partida_id,
                defaults={"gols_santa_cruz": palpite.gols_santa_cruz, "gols_adversario": palpite.gols_adversario},
            )
        palpite.delete()


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0022_bolao_do_consulado"),
    ]

    operations = [
        migrations.RemoveConstraint(model_name="palpitebolao", name="uq_palpite_usuario_partida"),
        migrations.AddField(
            model_name="palpitebolao",
            name="bolao",
            field=models.ForeignKey(
                null=True, on_delete=django.db.models.deletion.CASCADE, related_name="palpites",
                to="core.bolaoconsulado", verbose_name="bolão",
            ),
        ),
        migrations.RunPython(separar_por_consulado, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="palpitebolao",
            name="bolao",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE, related_name="palpites",
                to="core.bolaoconsulado", verbose_name="bolão",
            ),
        ),
        migrations.AddConstraint(
            model_name="palpitebolao",
            constraint=models.UniqueConstraint(
                fields=("bolao", "usuario", "partida"), name="uq_palpite_bolao_usuario_partida",
            ),
        ),
    ]
