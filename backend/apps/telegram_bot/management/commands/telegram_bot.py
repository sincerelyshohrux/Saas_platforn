"""Bot operations.

manage.py telegram_bot info                       # who am I + webhook status
manage.py telegram_bot poll                       # development: long polling (no public URL needed)
manage.py telegram_bot set-webhook https://host   # production: Telegram → /api/v1/telegram/webhook/<secret>/
manage.py telegram_bot delete-webhook
"""

import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.telegram_bot.bot_api import TelegramError, call, is_configured
from apps.telegram_bot.handlers import handle_update

ALLOWED_UPDATES = ["message", "edited_message", "callback_query"]
COMMANDS = {
    "uz": [
        {"command": "start", "description": "Boshlash / do'konlarim"},
        {"command": "lang", "description": "Tilni o'zgartirish"},
    ],
    "ru": [
        {"command": "start", "description": "Начать / мои магазины"},
        {"command": "lang", "description": "Сменить язык"},
    ],
    "en": [
        {"command": "start", "description": "Start / my shops"},
        {"command": "lang", "description": "Change language"},
    ],
}


class Command(BaseCommand):
    help = "Telegram bot: info, poll (dev), set-webhook, delete-webhook"

    def add_arguments(self, parser):
        parser.add_argument("action", choices=["info", "poll", "set-webhook", "delete-webhook"])
        parser.add_argument("base_url", nargs="?", help="Public https origin for set-webhook")

    def handle(self, *args, **options):
        if not is_configured():
            raise CommandError("TELEGRAM_BOT_TOKEN is not set (backend/.env).")
        action = options["action"]
        try:
            if action == "info":
                self._info()
            elif action == "set-webhook":
                self._set_webhook(options.get("base_url"))
            elif action == "delete-webhook":
                call("deleteWebhook", {"drop_pending_updates": False})
                self.stdout.write(self.style.SUCCESS("Webhook removed."))
            else:
                self._poll()
        except TelegramError as exc:
            raise CommandError(f"Telegram refused: {exc.code} {exc.description}") from None

    def _info(self):
        me = call("getMe")
        hook = call("getWebhookInfo")
        self.stdout.write(f"Bot: @{me['username']} (id {me['id']})")
        self.stdout.write(f"Webhook: {hook.get('url') or '— (none, use poll in development)'}")
        if hook.get("pending_update_count"):
            self.stdout.write(f"Pending updates: {hook['pending_update_count']}")
        self.stdout.write(
            f"Mini App URL: {settings.TELEGRAM_MINIAPP_URL or '— (TELEGRAM_MINIAPP_URL not set)'}"
        )

    def _set_commands(self):
        for lang, commands in COMMANDS.items():
            payload = {"commands": commands}
            if lang != "uz":
                payload["language_code"] = lang
            call("setMyCommands", payload)

    def _set_webhook(self, base_url: str | None):
        if not base_url or not base_url.startswith("https://"):
            raise CommandError("Give the public https origin, e.g. https://karvon.uz")
        secret = settings.TELEGRAM_WEBHOOK_SECRET
        if len(secret) < 16:
            raise CommandError("TELEGRAM_WEBHOOK_SECRET must be at least 16 characters.")
        url = f"{base_url.rstrip('/')}/api/v1/telegram/webhook/{secret}/"
        call("setWebhook", {"url": url, "secret_token": secret, "allowed_updates": ALLOWED_UPDATES})
        self._set_commands()
        self.stdout.write(self.style.SUCCESS("Webhook set (the secret is not printed)."))

    def _poll(self):
        call("deleteWebhook", {"drop_pending_updates": False})
        self._set_commands()
        me = call("getMe")
        self.stdout.write(self.style.SUCCESS(f"Polling as @{me['username']} — Ctrl+C to stop."))
        offset = None
        while True:
            try:
                payload = {"timeout": 25, "allowed_updates": ALLOWED_UPDATES}
                if offset is not None:
                    payload["offset"] = offset
                updates = call("getUpdates", payload, timeout=35)
            except TelegramError as exc:
                self.stderr.write(f"getUpdates failed ({exc.code}); retrying in 5 s")
                time.sleep(5)
                continue
            except KeyboardInterrupt:
                return
            for update in updates:
                offset = update["update_id"] + 1
                try:
                    handle_update(update)
                except Exception as exc:  # noqa: BLE001 - keep polling
                    self.stderr.write(f"update {update.get('update_id')} failed: {type(exc).__name__}")
