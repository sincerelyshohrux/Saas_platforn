# ruff: noqa: E501 - message templates read better unwrapped
"""Bot message texts (uz / ru / en). Values are HTML (parse_mode=HTML): escape every user-provided part."""

from html import escape

TEXTS: dict[str, dict[str, str]] = {
    "uz": {
        "daily_title": "📊 <b>{shop}</b> — kun yakuni, {date}",
        "daily_sales": "🛒 Bugun <b>{count}</b> ta buyurtma: <b>{revenue} so'm</b>\nTo'landi: {paid} so'm · nasiyaga: {credit} so'm",
        "daily_no_sales": "🛒 Bugun buyurtma bo'lmadi.",
        "daily_collected": "💵 Qarzdan to'lov olindi: <b>{amount} so'm</b>",
        "daily_overdue": "⏰ Muddati o'tgan nasiya: <b>{count}</b> ta mijoz, jami <b>{total} so'm</b>",
        "daily_overdue_line": "• {name} — {amount} so'm ({days} kun kechikdi)",
        "daily_due_tomorrow": "📅 Ertaga to'lov kuni: {count} ta mijoz, {total} so'm",
        "daily_stock": "📦 Tez orada tugaydi:",
        "daily_stock_line": "• {name} — {stock} {unit} qoldi (~{days} kunga yetadi)",
        "daily_stock_out": "• {name} — <b>tugagan</b>, lekin so'rov bor",
        "bot_paused": "⏸ Bot texnik ishlar sababli vaqtincha to'xtatilgan. Birozdan keyin qayta urinib ko'ring.",
        "shop_paused": "⏸ Bu do'kon Telegram botini vaqtincha o'chirgan. Do'kon bilan bog'laning.",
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
        "debt_reminder_tomorrow": "🔔 <b>{shop}</b>\nQarzingiz: <b>{amount} so'm</b>.\nTo'lov muddati — ertaga, {date}.",
        "debt_reminder_today": "🔔 <b>{shop}</b>\nQarzingiz: <b>{amount} so'm</b>.\nTo'lov muddati — bugun, {date}.",
        "debt_reminder_overdue": "⚠️ <b>{shop}</b>\nQarzingiz: <b>{amount} so'm</b>.\nTo'lov muddati {date} edi, {days} kun o'tdi.",
        "debt_reminder_contact": "To'lov bo'yicha do'kon bilan bog'laning: {phone}",
        "pay_approved": "✅ To'lov tasdiqlandi ({ref}). <b>{shop}</b> obunasi {date} gacha uzaytirildi.",
        "pay_rejected": "❌ To'lov ({ref}) rad etildi: {reason}. Sozlamalar → Obuna bo'limida qayta yuboring.",
        "pay_submitted_owner": "🧾 <b>Yangi to'lov cheki</b>\n<b>{shop}</b> — {months} oylik obuna, {amount} so'm ({ref}).\nTekshirish: Super admin → To'lovlar.",
        "owner_linked": "✅ {name}, Telegram ulandi. Endi do'konlar to'lov cheki yuborganda shu yerga xabar keladi.",
        "choose_language": "🌐 Tilni tanlang · Выберите язык · Choose a language",
        "language_set": "✅ Til: O'zbekcha. O'zgartirish uchun /lang",
        "receipt_title": "🧾 <b>Chek · buyurtma #{number}</b>\n{shop} · {date}",
        "receipt_line": "{name}\n   {quantity} × {price} = <b>{total}</b>",
        "receipt_bonus": "🎁 {name} — {quantity} (bonus)",
        "receipt_more": "… va yana {count} ta mahsulot (to'liq ro'yxat PDF chekda)",
        "receipt_total": "Jami: <b>{total} so'm</b>",
        "receipt_paid": "To'landi: {paid} so'm",
        "receipt_credit": "Nasiyaga: {debt} so'm",
        "receipt_debt": "Umumiy qarzingiz: <b>{amount} so'm</b>",
        "receipt_advance": "Avansingiz: <b>{amount} so'm</b>",
        "receipt_clear": "Qarzingiz yo'q ✅",
        "receipt_pdf": "🧾 Buyurtma #{number} — PDF chek",
        "new_order_phone": "📞 {phone}",
        "new_order_address": "🏠 {address}",
        "new_order_map": '🗺 <a href="{url}">Xaritada ochish</a>',
        "new_order_no_location": "⚠️ Mijozning lokatsiyasi yo'q",
        "receipt_shop_debt": "Mijozning umumiy qarzi: <b>{amount} so'm</b>",
        "receipt_shop_advance": "Mijoz avansi: <b>{amount} so'm</b>",
        "receipt_shop_clear": "Mijozning qarzi yo'q",
        "trip_assigned": "🚚 <b>Sizga reys #{number} berildi</b> · {date}\n{count} ta manzil",
        "trip_vehicle": "🚛 {vehicle}",
        "trip_stop": "{sequence}. <b>{customer}</b> — buyurtma #{order} · {total} so'm",
        "trip_more": "… va yana {count} ta manzil (ilovada)",
        "trip_open": '📱 <a href="{url}">Reysni ochish</a>',
    },
    "ru": {
        "daily_title": "📊 <b>{shop}</b> — итоги дня, {date}",
        "daily_sales": "🛒 Сегодня <b>{count}</b> заказов: <b>{revenue} сум</b>\nОплачено: {paid} сум · в долг: {credit} сум",
        "daily_no_sales": "🛒 Сегодня заказов не было.",
        "daily_collected": "💵 Получено в счёт долга: <b>{amount} сум</b>",
        "daily_overdue": "⏰ Просроченный долг: <b>{count}</b> клиентов, всего <b>{total} сум</b>",
        "daily_overdue_line": "• {name} — {amount} сум (просрочка {days} дн.)",
        "daily_due_tomorrow": "📅 Завтра срок оплаты: {count} клиентов, {total} сум",
        "daily_stock": "📦 Скоро закончится:",
        "daily_stock_line": "• {name} — осталось {stock} {unit} (~на {days} дн.)",
        "daily_stock_out": "• {name} — <b>закончился</b>, но спрос есть",
        "bot_paused": "⏸ Бот временно остановлен на технические работы. Попробуйте чуть позже.",
        "shop_paused": "⏸ Магазин временно отключил Telegram-бота. Свяжитесь с магазином.",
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
        "debt_reminder_tomorrow": "🔔 <b>{shop}</b>\nВаш долг: <b>{amount} сум</b>.\nСрок оплаты — завтра, {date}.",
        "debt_reminder_today": "🔔 <b>{shop}</b>\nВаш долг: <b>{amount} сум</b>.\nСрок оплаты — сегодня, {date}.",
        "debt_reminder_overdue": "⚠️ <b>{shop}</b>\nВаш долг: <b>{amount} сум</b>.\nСрок оплаты был {date}, прошло {days} дн.",
        "debt_reminder_contact": "По оплате свяжитесь с магазином: {phone}",
        "pay_approved": "✅ Оплата подтверждена ({ref}). Подписка <b>{shop}</b> продлена до {date}.",
        "pay_rejected": "❌ Оплата ({ref}) отклонена: {reason}. Отправьте заново в Настройки → Подписка.",
        "pay_submitted_owner": "🧾 <b>Новый чек об оплате</b>\n<b>{shop}</b> — подписка на {months} мес., {amount} сум ({ref}).\nПроверить: Суперадмин → Платежи.",
        "owner_linked": "✅ {name}, Telegram подключён. Сюда будут приходить чеки об оплате от магазинов.",
        "choose_language": "🌐 Tilni tanlang · Выберите язык · Choose a language",
        "language_set": "✅ Язык: русский. Сменить — /lang",
        "receipt_title": "🧾 <b>Чек · заказ #{number}</b>\n{shop} · {date}",
        "receipt_line": "{name}\n   {quantity} × {price} = <b>{total}</b>",
        "receipt_bonus": "🎁 {name} — {quantity} (бонус)",
        "receipt_more": "… и ещё {count} товаров (полный список в PDF-чеке)",
        "receipt_total": "Итого: <b>{total} сум</b>",
        "receipt_paid": "Оплачено: {paid} сум",
        "receipt_credit": "В долг: {debt} сум",
        "receipt_debt": "Ваш общий долг: <b>{amount} сум</b>",
        "receipt_advance": "Ваш аванс: <b>{amount} сум</b>",
        "receipt_clear": "Долга нет ✅",
        "receipt_pdf": "🧾 Заказ #{number} — PDF-чек",
        "new_order_phone": "📞 {phone}",
        "new_order_address": "🏠 {address}",
        "new_order_map": '🗺 <a href="{url}">Открыть на карте</a>',
        "new_order_no_location": "⚠️ У клиента нет геопозиции",
        "receipt_shop_debt": "Общий долг клиента: <b>{amount} сум</b>",
        "receipt_shop_advance": "Аванс клиента: <b>{amount} сум</b>",
        "receipt_shop_clear": "У клиента нет долга",
        "trip_assigned": "🚚 <b>Вам назначен рейс #{number}</b> · {date}\n{count} адрес(ов)",
        "trip_vehicle": "🚛 {vehicle}",
        "trip_stop": "{sequence}. <b>{customer}</b> — заказ #{order} · {total} сум",
        "trip_more": "… и ещё {count} адрес(ов) (в приложении)",
        "trip_open": '📱 <a href="{url}">Открыть рейс</a>',
    },
    "en": {
        "daily_title": "📊 <b>{shop}</b> — end of day, {date}",
        "daily_sales": "🛒 Today <b>{count}</b> orders: <b>{revenue} UZS</b>\nPaid: {paid} UZS · on credit: {credit} UZS",
        "daily_no_sales": "🛒 No orders today.",
        "daily_collected": "💵 Debt payments received: <b>{amount} UZS</b>",
        "daily_overdue": "⏰ Overdue credit: <b>{count}</b> customers, <b>{total} UZS</b> in total",
        "daily_overdue_line": "• {name} — {amount} UZS ({days} days late)",
        "daily_due_tomorrow": "📅 Due tomorrow: {count} customers, {total} UZS",
        "daily_stock": "📦 Running out soon:",
        "daily_stock_line": "• {name} — {stock} {unit} left (~{days} days)",
        "daily_stock_out": "• {name} — <b>sold out</b>, still in demand",
        "bot_paused": "⏸ The bot is paused for maintenance. Please try again a bit later.",
        "shop_paused": "⏸ This shop has paused its Telegram bot. Please contact the shop.",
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
        "debt_reminder_tomorrow": "🔔 <b>{shop}</b>\nYour debt: <b>{amount} UZS</b>.\nPayment is due tomorrow, {date}.",
        "debt_reminder_today": "🔔 <b>{shop}</b>\nYour debt: <b>{amount} UZS</b>.\nPayment is due today, {date}.",
        "debt_reminder_overdue": "⚠️ <b>{shop}</b>\nYour debt: <b>{amount} UZS</b>.\nPayment was due {date}, {days} days ago.",
        "debt_reminder_contact": "Contact the shop about the payment: {phone}",
        "pay_approved": "✅ Payment confirmed ({ref}). The <b>{shop}</b> subscription now runs until {date}.",
        "pay_rejected": "❌ Payment ({ref}) was rejected: {reason}. Send it again in Settings → Subscription.",
        "pay_submitted_owner": "🧾 <b>New payment receipt</b>\n<b>{shop}</b> — {months}-month subscription, {amount} UZS ({ref}).\nReview it: Super admin → Payments.",
        "owner_linked": "✅ {name}, Telegram is linked. Payment receipts from shops will arrive here.",
        "choose_language": "🌐 Tilni tanlang · Выберите язык · Choose a language",
        "language_set": "✅ Language: English. To change it, send /lang",
        "receipt_title": "🧾 <b>Receipt · order #{number}</b>\n{shop} · {date}",
        "receipt_line": "{name}\n   {quantity} × {price} = <b>{total}</b>",
        "receipt_bonus": "🎁 {name} — {quantity} (bonus)",
        "receipt_more": "… and {count} more items (full list in the PDF receipt)",
        "receipt_total": "Total: <b>{total} UZS</b>",
        "receipt_paid": "Paid: {paid} UZS",
        "receipt_credit": "On credit: {debt} UZS",
        "receipt_debt": "Your total debt: <b>{amount} UZS</b>",
        "receipt_advance": "Your advance: <b>{amount} UZS</b>",
        "receipt_clear": "No debt ✅",
        "receipt_pdf": "🧾 Order #{number} — PDF receipt",
        "new_order_phone": "📞 {phone}",
        "new_order_address": "🏠 {address}",
        "new_order_map": '🗺 <a href="{url}">Open on the map</a>',
        "new_order_no_location": "⚠️ The customer has no location",
        "receipt_shop_debt": "Customer's total debt: <b>{amount} UZS</b>",
        "receipt_shop_advance": "Customer's advance: <b>{amount} UZS</b>",
        "receipt_shop_clear": "The customer has no debt",
        "trip_assigned": "🚚 <b>Trip #{number} is assigned to you</b> · {date}\n{count} stop(s)",
        "trip_vehicle": "🚛 {vehicle}",
        "trip_stop": "{sequence}. <b>{customer}</b> — order #{order} · {total} UZS",
        "trip_more": "… and {count} more stop(s) (in the app)",
        "trip_open": '📱 <a href="{url}">Open the trip</a>',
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
