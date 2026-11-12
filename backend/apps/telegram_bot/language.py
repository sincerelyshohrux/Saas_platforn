"""The language a chat picked in the bot: it wins over the Telegram app language and the dashboard
language for everything the bot sends to that chat (and for the Mini App)."""

from collections.abc import Iterable

from .models import TelegramChat

LABELS = {"uz": "🇺🇿 O'zbekcha", "ru": "🇷🇺 Русский", "en": "🇬🇧 English"}
CALLBACK_PREFIX = "lang:"


def chat_language(chat_id: int | None) -> str | None:
    if not chat_id:
        return None
    return TelegramChat.objects.filter(chat_id=chat_id).values_list("language", flat=True).first()


def chat_languages(chat_ids: Iterable[int]) -> dict[int, str]:
    ids = [chat_id for chat_id in chat_ids if chat_id]
    if not ids:
        return {}
    return dict(TelegramChat.objects.filter(chat_id__in=ids).values_list("chat_id", "language"))


def set_chat_language(chat_id: int, language: str) -> None:
    TelegramChat.objects.update_or_create(chat_id=chat_id, defaults={"language": language})


def picker_markup() -> dict:
    return {
        "inline_keyboard": [
            [{"text": label, "callback_data": f"{CALLBACK_PREFIX}{code}"} for code, label in LABELS.items()]
        ]
    }
