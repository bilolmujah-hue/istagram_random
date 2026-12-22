"""Foydalanuvchiga ko'rinadigan barcha xatolar: sarlavha, izoh va keyingi qadam."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ErrorText:
    title: str
    message: str
    action: str  # frontend tugmasi: new_link | retry | wait | reopen | edit_filters | restart
    status: int = 400


ERRORS: dict[str, ErrorText] = {
    "bad_link": ErrorText(
        "Havola noto‘g‘ri",
        "Bu Instagram post yoki reel havolasiga o‘xshamaydi. Instagram’da «Ulashish» → «Havolani nusxalash»ni bosing.",
        "new_link", 422,
    ),
    "profile_link": ErrorText(
        "Bu profil havolasi",
        "Profilni emas, uning ichidagi bitta post yoki reel havolasini yuboring.",
        "new_link", 422,
    ),
    "story_link": ErrorText(
        "Bu story havolasi",
        "Story’da ochiq kommentlar bo‘lmaydi. Post yoki reel havolasini yuboring.",
        "new_link", 422,
    ),
    "share_link": ErrorText(
        "Bu qisqartirilgan havola",
        "Havolani brauzerda oching va manzil satridagi /p/ yoki /reel/ bor havolani nusxalang.",
        "new_link", 422,
    ),
    "post_unavailable": ErrorText(
        "Post ochilmadi",
        "Post o‘chirilgan yoki akkaunt yopiq. Ochiq akkauntdagi post havolasini yuboring.",
        "new_link", 404,
    ),
    "no_comments": ErrorText(
        "Komment topilmadi",
        "Bu postda ko‘rinadigan komment yo‘q. Komment yozilgandan keyin qayta urinib ko‘ring.",
        "new_link", 404,
    ),
    "comments_disabled": ErrorText(
        "Kommentlar yopilgan",
        "Post egasi kommentlarni o‘chirib qo‘ygan. Boshqa post havolasini yuboring.",
        "new_link", 404,
    ),
    "user_limit": ErrorText(
        "Bugungi limitingiz tugadi",
        "Yangi tahlil ertaga ochiladi. Oldingi tahlillaringizdan hozir ham foydalansangiz bo‘ladi.",
        "wait", 429,
    ),
    "global_limit": ErrorText(
        "Bugungi umumiy limit tugadi",
        "Bugun juda ko‘p tahlil qilindi. Ertaga qayta urinib ko‘ring.",
        "wait", 429,
    ),
    "apify_balance": ErrorText(
        "Xizmat vaqtincha to‘xtadi",
        "Komment yig‘ish xizmatining balansi tugagan. Adminga xabar berildi, keyinroq urinib ko‘ring.",
        "wait", 503,
    ),
    "apify_config": ErrorText(
        "Xizmat hali sozlanmagan",
        "Komment yig‘ish xizmatiga ulanib bo‘lmadi. Adminga xabar berildi, keyinroq urinib ko‘ring.",
        "wait", 503,
    ),
    "timeout": ErrorText(
        "Vaqt tugadi",
        "Instagram 5 daqiqada javob bermadi. Birozdan keyin qayta urinib ko‘ring.",
        "retry", 504,
    ),
    "network": ErrorText(
        "Aloqa uzildi",
        "Komment yig‘ish xizmati bilan aloqa uzildi. Qayta urinib ko‘ring.",
        "retry", 502,
    ),
    "internal": ErrorText(
        "Kutilmagan xato",
        "Xato yozib olindi. Qayta urinib ko‘ring.",
        "retry", 500,
    ),
    "auth": ErrorText(
        "Sessiya eskirgan",
        "Ilovani yoping va botdan qaytadan oching.",
        "reopen", 401,
    ),
    "bot_missing": ErrorText(
        "Bot hali ulanmagan",
        "Ilova sozlanmoqda. Birozdan keyin qayta oching.",
        "wait", 503,
    ),
    "blocked": ErrorText(
        "Kirish yopilgan",
        "Akkauntingiz admin tomonidan bloklangan.",
        "wait", 403,
    ),
    "forbidden": ErrorText("Ruxsat yo‘q", "Bu sahifa faqat admin uchun.", "new_link", 403),
    "not_found": ErrorText(
        "Topilmadi",
        "Bu ma’lumot yo‘q yoki sizga tegishli emas.",
        "new_link", 404,
    ),
    "not_ready": ErrorText("Hali tayyor emas", "Kommentlar yig‘ilib bo‘lishini kuting.", "wait", 409),
    "expired": ErrorText(
        "Kommentlar o‘chirilgan",
        "Kommentlar 7 kun saqlanadi. Davom etish uchun postni yangilang.",
        "restart", 410,
    ),
    "no_participants": ErrorText(
        "Mos ishtirokchi yo‘q",
        "Bu shartlarga birorta ham komment mos kelmadi. Shartlarni yumshating.",
        "edit_filters", 422,
    ),
    "too_many_winners": ErrorText(
        "Ishtirokchi yetarli emas",
        "G‘olib va zaxiralar soni mos ishtirokchilardan ko‘p. Sonini kamaytiring yoki shartlarni yumshating.",
        "edit_filters", 422,
    ),
    "all_drawn": ErrorText(
        "Hamma chiqib bo‘ldi",
        "Mos ishtirokchilarning hammasi oldingi urinishlarda chiqqan. Shartlarni o‘zgartiring yoki tanlovni boshidan boshlang.",
        "edit_filters", 409,
    ),
    "bot_blocked": ErrorText(
        "Rasm yuborilmadi",
        "Bot sizga yoza olmayapti. Botni oching, /start bosing va qayta ulashing.",
        "retry", 409,
    ),
    "too_fast": ErrorText("Juda tez", "Bir necha soniya kutib, qayta bosing.", "wait", 429),
    "bad_request": ErrorText("Ma’lumot noto‘g‘ri", "Kiritilgan qiymatlarni tekshiring.", "edit_filters", 422),
}


class AppError(Exception):
    def __init__(self, code: str, message: str | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.text = ERRORS[code]
        self.message = message or self.text.message

    def payload(self) -> dict[str, str]:
        return error_payload(self.code, self.message)


def error_payload(code: str, message: str | None = None) -> dict[str, str]:
    text = ERRORS.get(code, ERRORS["internal"])
    return {"code": code, "title": text.title, "message": message or text.message, "action": text.action}
