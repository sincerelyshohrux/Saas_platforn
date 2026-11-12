# ruff: noqa: E501 - message templates read better unwrapped
"""Bot message texts (uz / ru / en). Values are HTML (parse_mode=HTML): escape every user-provided part."""

from html import escape

TEXTS: dict[str, dict[str, str]] = {
    "uz": {
        "welcome": (
            "Assalomu alaykum! Bu <b>Karvon</b> — ulgurji do'konlar uchun buyurtma tizimining boti.\n\n"
            "Buyurtma berish uchun do'koningizdan <b>taklif havolasini</b> so'rang."
        ),
        "shops": "Do'konlaringiz — buyurtma berish uchun tugmani bosing:",
        "staff_linked": "✅ {name}, Telegram <b>{shop}</b> hisobingizga ulandi.",
        "staff_admin_hint": "Endi yangi buyurtmalar va muhim xabarlar shu yerga keladi.",
        "staff_field_hint": (
            "Reys yoki ish vaqtida 📎 → <b>Joylashuv</b> → <b>Jonli joylashuvni ulashish</b> ni tanlang "
            "(8 soatgacha). Telefon qulflangan bo'lsa ham joylashuvingiz boradi."
        ),
        "link_invalid": "❌ Havola yaroqsiz yoki muddati tugagan. Yangi havola so'rang.",
        "invite_ok": "✅ {name}, siz <b>{shop}</b> do'koniga ulandingiz.\nBuyurtma berish uchun tugmani bosing:",
        "invite_taken": (
            "❌ Bu Telegram akkaunt ushbu do'konda boshqa mijozga ulangan. Do'kon administratoriga murojaat qiling."
        ),
        "open_shop": "🛒 Buyurtma berish",
        "location_ok": "📍 Jonli joylashuv qabul qilinmoqda. To'xtatish uchun Telegramda «Ulashishni to'xtatish».",
        "location_saved": "📍 Joylashuv saqlandi.",
        "location_denied": "Joylashuv faqat ulangan haydovchi va agentlardan qabul qilinadi.",
        "new_order": "🛒 <b>Yangi buyurtma #{number}</b>\nMijoz: {customer}\nSumma: {total} so'm\nManba: {source}",
        "new_order_by": "Kim: {author}",
        "new_order_location": "📍 Mijoz lokatsiya yubordi",
        "source_telegram": "Telegram",
        "source_agent": "Agent",
        "source_admin": "Admin",
        "subscription": "⏳ <b>{shop}</b> obunasi {days} kundan keyin ({date}) tugaydi. Uzaytirish uchun bog'laning.",
        "pay_approved": "✅ To'lov tasdiqlandi ({ref}). <b>{shop}</b> obunasi {date} gacha uzaytirildi.",
        "pay_rejected": "❌ To'lov ({ref}) rad etildi: {reason}. Sozlamalar → Obuna bo'limida qayta yuboring.",
    },
    "ru": {
        "welcome": (
            "Здравствуйте! Это бот <b>Karvon</b> — системы заказов для оптовых магазинов.\n\n"
            "Чтобы заказывать, попросите у своего поставщика <b>ссылку-приглашение</b>."
        ),
        "shops": "Ваши поставщики — нажмите кнопку, чтобы сделать заказ:",
        "staff_linked": "✅ {name}, Telegram подключён к аккаунту <b>{shop}</b>.",
        "staff_admin_hint": "Теперь новые заказы и важные уведомления будут приходить сюда.",
        "staff_field_hint": (
            "Во время рейса нажмите 📎 → <b>Геопозиция</b> → <b>Транслировать геопозицию</b> "
            "(до 8 часов). Местоположение передаётся даже при заблокированном экране."
        ),
        "link_invalid": "❌ Ссылка недействительна или устарела. Запросите новую.",
        "invite_ok": "✅ {name}, вы подключены к магазину <b>{shop}</b>.\nНажмите кнопку, чтобы сделать заказ:",
        "invite_taken": "❌ Этот Telegram уже привязан к другому клиенту этого магазина. Обратитесь к администратору.",
        "open_shop": "🛒 Сделать заказ",
        "location_ok": "📍 Трансляция геопозиции принимается. Чтобы остановить — «Остановить трансляцию».",
        "location_saved": "📍 Геопозиция сохранена.",
        "location_denied": "Геопозиция принимается только от подключённых водителей и агентов.",
        "new_order": "🛒 <b>Новый заказ #{number}</b>\nКлиент: {customer}\nСумма: {total} сум\nИсточник: {source}",
        "new_order_by": "Кто: {author}",
        "new_order_location": "📍 Клиент отправил геопозицию",
        "source_telegram": "Telegram",
        "source_agent": "Агент",
        "source_admin": "Админ",
        "subscription": "⏳ Подписка <b>{shop}</b> закончится через {days} дн. ({date}). Свяжитесь для продления.",
        "pay_approved": "✅ Оплата подтверждена ({ref}). Подписка <b>{shop}</b> продлена до {date}.",
        "pay_rejected": "❌ Оплата ({ref}) отклонена: {reason}. Отправьте заново в Настройки → Подписка.",
    },
    "en": {
        "welcome": (
            "Hello! This is the <b>Karvon</b> bot — an ordering system for wholesale shops.\n\n"
            "To place orders, ask your supplier for an <b>invite link</b>."
        ),
        "shops": "Your suppliers — tap a button to place an order:",
        "staff_linked": "✅ {name}, Telegram is now linked to your <b>{shop}</b> account.",
        "staff_admin_hint": "New orders and important alerts will arrive here.",
        "staff_field_hint": (
            "During a trip tap 📎 → <b>Location</b> → <b>Share Live Location</b> (up to 8 hours). "
            "Your location keeps updating even with the screen locked."
        ),
        "link_invalid": "❌ This link is invalid or has expired. Ask for a new one.",
        "invite_ok": "✅ {name}, you are connected to <b>{shop}</b>.\nTap the button to place an order:",
        "invite_taken": "❌ This Telegram account is already linked to another customer of this shop. Contact the shop.",
        "open_shop": "🛒 Place an order",
        "location_ok": "📍 Live location is being received. Stop it with «Stop sharing» in Telegram.",
        "location_saved": "📍 Location saved.",
        "location_denied": "Locations are accepted only from linked drivers and agents.",
        "new_order": "🛒 <b>New order #{number}</b>\nCustomer: {customer}\nTotal: {total} UZS\nSource: {source}",
        "new_order_by": "By: {author}",
        "new_order_location": "📍 The customer sent a location",
        "source_telegram": "Telegram",
        "source_agent": "Agent",
        "source_admin": "Admin",
        "subscription": "⏳ The <b>{shop}</b> subscription ends in {days} days ({date}). Contact us to renew.",
        "pay_approved": "✅ Payment confirmed ({ref}). The <b>{shop}</b> subscription now runs until {date}.",
        "pay_rejected": "❌ Payment ({ref}) was rejected: {reason}. Send it again in Settings → Subscription.",
    },
}


def lang_of(code: str | None) -> str:
    code = (code or "").lower()[:2]
    return code if code in TEXTS else "uz"


def text(lang: str, key: str, **values) -> str:
    template = TEXTS[lang_of(lang)][key]
    return template.format(**{name: escape(str(value)) for name, value in values.items()})


def money(value) -> str:
    """52000.40 → '52 000,40', 6000.00 → '6 000' (same look as the dashboard)."""
    whole, _, frac = f"{value:.2f}".partition(".")
    sign = "-" if whole.startswith("-") else ""
    digits = whole.lstrip("-")
    grouped = " ".join(digits[max(i - 3, 0) : i] for i in range(len(digits), 0, -3)[::-1])
    return f"{sign}{grouped}" + ("" if frac == "00" else f",{frac}")
