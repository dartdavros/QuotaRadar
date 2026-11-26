"""Classifier v6 keeps v5 rules and recognizes Google Antigravity quota resets."""

from django.db import migrations

PROVIDERS_OLD = "доверенных X-источников OpenAI и Anthropic"
PROVIDERS_NEW = "доверенных X-источников OpenAI, Anthropic и Google"
PRODUCTS_OLD = "для Codex или Claude Code"
PRODUCTS_NEW = "для Codex, Claude Code или Antigravity"

ANCHOR = "Если связь публикации с изменением пользовательских лимитов отсутствует"

CLARIFICATIONS = """Уточнения для публикаций Google об Antigravity:
- @_mohansolo — утверждённый источник событий пользовательских квот Antigravity;
  @antigravity — официальный аккаунт продукта.
- Прямое объявление о массовом сбросе квот моделей в Antigravity относится к Antigravity,
  даже если в тексте говорится про Gemini или отдельные модели: квоты моделей Gemini
  внутри Antigravity — это квоты Antigravity.
- Пример: «Resetting Gemini quotas for everyone on Antigravity because we're upgrading
  models across tiers!» — релевантный quota_reset для Antigravity.
- Автоматический периодический цикл обновления квот (например, раз в несколько часов)
  и недельный лимит без публичного объявления не являются событием. Событием считается
  только публичное объявление о сбросе.
- В title_ru для событий Antigravity используй префикс «🟢[ANTIGRAVITY] ».
- Само по себе слово reset недостаточно: вопросы, предположения, сброс отдельного
  аккаунта и публикации без изменения квот нерелевантны.

"""


def _upgrade(text: str) -> str:
    text = text.replace("\r\n", "\n")
    text = text.replace(PROVIDERS_OLD, PROVIDERS_NEW, 1)
    text = text.replace(PRODUCTS_OLD, PRODUCTS_NEW, 1)
    if ANCHOR in text:
        return text.replace(ANCHOR, CLARIFICATIONS + ANCHOR, 1)
    return text.rstrip() + "\n\n" + CLARIFICATIONS.rstrip()


def install(apps, schema_editor):
    Prompt = apps.get_model("configuration", "PromptTemplate")
    Config = apps.get_model("configuration", "SystemConfiguration")
    previous = Prompt.objects.filter(code="quota_event_classifier", version=5).first()
    if previous is None:
        return
    prompt, _ = Prompt.objects.get_or_create(
        code="quota_event_classifier",
        version=6,
        defaults={
            "system_prompt": _upgrade(previous.system_prompt),
            "user_prompt_template": previous.user_prompt_template,
            "is_active": True,
        },
    )
    Config.objects.filter(active_prompt_id=previous.pk).update(active_prompt_id=prompt.pk)


def uninstall(apps, schema_editor):
    Prompt = apps.get_model("configuration", "PromptTemplate")
    Config = apps.get_model("configuration", "SystemConfiguration")
    previous = Prompt.objects.filter(code="quota_event_classifier", version=5).first()
    current = Prompt.objects.filter(code="quota_event_classifier", version=6).first()
    if previous is not None and current is not None:
        Config.objects.filter(active_prompt_id=current.pk).update(active_prompt_id=previous.pk)


class Migration(migrations.Migration):
    dependencies = [("configuration", "0010_remove_reset_alert_chat_id")]
    operations = [migrations.RunPython(install, uninstall)]
