from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("advertising", "0003_campaign_emoji_fallbacks")]

    operations = [
        migrations.AddField(
            model_name="campaign", name="contact",
            field=models.TextField(blank=True, verbose_name="Контакт"),
        ),
        migrations.AddField(
            model_name="campaign", name="price_per_post",
            field=models.PositiveIntegerField(default=1200, verbose_name="Стоимость 1 публикации, ₽"),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="placement", name="cost",
            field=models.PositiveIntegerField(default=1200, editable=False, verbose_name="Стоимость размещения, ₽"),
            preserve_default=False,
        ),
    ]
