from importlib import import_module

from django.apps import apps
from django.test import TestCase

from apps.configuration.models import PromptTemplate, SystemConfiguration

install = import_module(
    "apps.configuration.migrations.0011_antigravity_prompt"
).install

OWNER_V5 = (
    "Правило владельца.\n\n"
    "Ты классифицируешь публикации доверенных X-источников OpenAI и Anthropic.\n"
    "Определи, содержит ли публикация прямое фактическое объявление о массовом сбросе "
    "квоты для Codex или Claude Code.\n\n"
    "Если связь публикации с изменением пользовательских лимитов отсутствует, отклони."
)


class AntigravityMigrationTests(TestCase):
    def setUp(self):
        self.cfg = SystemConfiguration.load()
        self.previous = PromptTemplate.objects.get(code="quota_event_classifier", version=5)
        # The suite runs on a migrated database: move the shipped v6 aside and start from v5.
        PromptTemplate.objects.filter(pk=self.cfg.active_prompt_id).update(version=60)
        SystemConfiguration.objects.filter(pk=self.cfg.pk).update(active_prompt_id=self.previous.pk)

    def select_v5_with(self, system_prompt):
        PromptTemplate.objects.filter(pk=self.previous.pk).update(
            system_prompt=system_prompt,
            user_prompt_template="Собственный шаблон: {normalized_text}",
        )

    def test_customized_v5_is_preserved_when_v6_is_created_and_selected(self):
        self.select_v5_with(OWNER_V5)

        install(apps, None)

        self.cfg.refresh_from_db()
        self.assertEqual(self.cfg.active_prompt.version, 6)
        text = self.cfg.active_prompt.system_prompt
        self.assertIn("Правило владельца.", text)
        self.assertIn("доверенных X-источников OpenAI, Anthropic и Google", text)
        self.assertIn("для Codex, Claude Code или Antigravity", text)
        self.assertIn("@_mohansolo", text)
        self.assertIn("🟢[ANTIGRAVITY]", text)
        self.assertIn("Если связь публикации", text)
        self.assertEqual(
            self.cfg.active_prompt.user_prompt_template,
            "Собственный шаблон: {normalized_text}",
        )
        self.previous.refresh_from_db()
        self.assertNotIn("@_mohansolo", self.previous.system_prompt)

    def test_prompt_without_the_opening_sentence_keeps_every_owner_rule(self):
        self.select_v5_with("Только правило владельца.")

        install(apps, None)

        self.cfg.refresh_from_db()
        self.assertEqual(self.cfg.active_prompt.version, 6)
        text = self.cfg.active_prompt.system_prompt
        self.assertIn("Только правило владельца.", text)
        self.assertIn("@_mohansolo", text)
        self.assertIn("🟢[ANTIGRAVITY]", text)

    def test_custom_prompt_selection_is_not_overwritten(self):
        custom = PromptTemplate.objects.create(
            code="owner_classifier", version=1, system_prompt="Другой промпт",
            user_prompt_template="{normalized_text}", is_active=True,
        )
        SystemConfiguration.objects.filter(pk=self.cfg.pk).update(active_prompt_id=custom.pk)

        install(apps, None)

        self.cfg.refresh_from_db()
        self.assertEqual(self.cfg.active_prompt_id, custom.pk)
