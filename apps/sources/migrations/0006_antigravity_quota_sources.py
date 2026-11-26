"""Trusted Google Antigravity quota sources for reset notifications."""
from django.db import migrations

ANTIGRAVITY_SOURCES = (
    {"provider": "google", "username": "_mohansolo", "enabled": True},
    {"provider": "google", "username": "antigravity", "enabled": True},
)


def create_antigravity_quota_sources(apps, schema_editor):
    Source = apps.get_model("sources", "Source")
    Subscription = apps.get_model("sources", "SourceSubscription")
    for source in ANTIGRAVITY_SOURCES:
        created, _ = Source.objects.get_or_create(
            username=source["username"],
            defaults=source,
        )
        Subscription.objects.get_or_create(
            source=created,
            feed="quota",
            defaults={"enabled": True},
        )


class Migration(migrations.Migration):
    dependencies = [("sources", "0005_alter_source_provider_sourcesubscription")]

    operations = [
        migrations.RunPython(create_antigravity_quota_sources, migrations.RunPython.noop)
    ]
