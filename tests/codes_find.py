# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""service/codes.py: login codes are found, and other numbers are left alone. Made-up messages
in more than twelve languages; about half of them are numbers that are not codes: prices, dates, times, orders,
phone numbers, flights, rooms, amounts, years and scores. A false code is worse than none, so every miss in the
second half is a FAIL. Makes no network or file access."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import codes  # noqa: E402

# (language, title, text, the code, or None when the message has none)
CODES = [
    ("en", "Google", "G-482913 is your Google verification code.", "482913"),
    ("en", "Google", "482913 is your Google verification code.", "482913"),
    ("en", "Bank", "Your login code: 519 204", "519204"),
    ("en", "Shop", "Use this one-time passcode: 730158 to sign in.", "730158"),
    ("en", "Mail", "Your code is 402 791. Do not share it.", "402791"),
    ("en", "Acme", "Security code 2841 for your account", "2841"),
    ("en", "Acme", "Your OTP is 730 591", "730591"),
    ("en", "Tool", "Your sign-in code is 6602", "6602"),
    ("en", "Tool", "Your PIN is 7294.", "7294"),
    ("en", "Cloud", "Your one-time password is A9F3K2", "A9F3K2"),
    ("en", "Cloud", "Your code expires in 10 minutes: 473910", "473910"),
    ("en", "Mail", "Use code 4821 to sign in", "4821"),
    ("en", "Mail", "Use 582 117 to verify your account.", "582117"),
    ("en", "Mail", "482913 - verification code", "482913"),
    ("en", "Phone", "Verification code for Acme: 648205", "648205"),
    ("en", "Bank", "Your temporary access code is 4821", "4821"),
    ("de", "Bank", "Dein Bestätigungscode lautet 615284.", "615284"),
    ("de", "Bank", "Ihr Anmeldecode: 908134", "908134"),
    ("de", "Bank", "Ihr TAN ist 552913", "552913"),
    ("de", "Shop", "Code: 418 396", "418396"),
    ("de", "Bank", "Ihr Verifizierungscode lautet 209814.", "209814"),
    ("fr", "Mail", "Votre code de vérification est 774315.", "774315"),
    ("fr", "Mail", "Code de connexion : 831952", "831952"),
    ("fr", "Shop", "Votre code d'accès est 1837.", "1837"),
    ("fr", "Mail", "Code de confirmation : 6604", "6604"),
    ("es", "Mail", "Tu código de verificación es 219846.", "219846"),
    ("es", "Mail", "Su código de acceso: 6041", "6041"),
    ("es", "Mail", "Código de confirmación 1048", "1048"),
    ("es", "Bank", "Tu clave de verificación es 480317.", "480317"),
    ("it", "Mail", "Il tuo codice di verifica è 357120.", "357120"),
    ("it", "Mail", "Codice di accesso: 927504", "927504"),
    ("pt", "Mail", "Seu código de confirmação é 905417.", "905417"),
    ("pt", "Mail", "Seu código de acesso: 113058", "113058"),
    ("nl", "Mail", "Je verificatiecode is 470286.", "470286"),
    ("pl", "Mail", "Twój kod weryfikacyjny to 318745.", "318745"),
    ("sv", "Mail", "Din verifieringskod är 642019.", "642019"),
    ("sv", "Mail", "Din inloggningskod: 720614", "720614"),
    ("ru", "Mail", "Ваш код подтверждения: 738205", "738205"),
    ("ru", "Mail", "Код для входа 4417", "4417"),
    ("ru", "Bank", "Одноразовый пароль: 540918", "540918"),
    ("uk", "Mail", "Ваш код: 826143", "826143"),
    ("tr", "Mail", "Doğrulama kodunuz: 185630", "185630"),
    ("id", "Mail", "Kode verifikasi Anda adalah 260391.", "260391"),
    ("vi", "Mail", "Mã xác minh của bạn là 914072.", "914072"),
    ("ar", "Mail", "رمز التحقق الخاص بك هو 508163", "508163"),
    ("hi", "Mail", "आपका ओटीपी 275904 है", "275904"),
    ("zh", "Mail", "您的验证码是 384617，请勿泄露。", "384617"),
    ("zh", "Mail", "验证码 929384", "929384"),
    ("zh", "Bank", "动态密码 603291", "603291"),
    ("ja", "Mail", "認証コード: 618093", "618093"),
    ("ja", "Bank", "確認コード 540217を入力してください", "540217"),
    ("ko", "Mail", "인증번호는 473825입니다.", "473825"),
    ("ko", "Mail", "인증 번호 : 105833", "105833"),
    ("ko", "Bank", "인증코드 482007", "482007"),
    ("fi", "Mail", "Vahvistuskoodi: 591207", "591207"),
    ("da", "Mail", "Din bekræftelseskode er 347802.", "347802"),
    ("en", "Mail", "Use 1999 as your login code", "1999"),
]

# Numbers that are not codes. Some sit next to a word that is close to a code word, which is the hard case.
NOT_CODES = [
    ("en", "Acme", "Your verification code was sent. Total: $4821 for 2 tickets"),
    ("en", "Shop", "Order 482913 has shipped. Tracking 77102938."),
    ("en", "Airline", "Your flight 4821 departs at 1230 from gate 12."),
    ("en", "Hotel", "Room 4821 is ready. Check-in at 1400."),
    ("en", "Bill", "Your bill is 1,234.56 EUR"),
    ("en", "Table", "Dinner for 4 at 19:30 on 12/30/2026"),
    ("en", "Calendar", "Meeting moved to 2026-12-30 at 0900."),
    ("en", "Sport", "Score: Lions 21 - Tigers 17"),
    ("en", "Mail", "Your code will arrive by phone: +1 555 0142"),
    ("en", "Clinic", "Call 555-0142 for your reservation 4821"),
    ("en", "Promo", "Promo code 4821 gives 20% off."),
    ("en", "Repo", "Code review: 4821 files changed"),
    ("en", "Scan", "Barcode 482913 scanned"),
    ("en", "Post", "Zip code 90210 saved"),
    ("en", "Phone", "Error code 4821 while syncing"),
    ("en", "Store", "Use code 4821 at checkout to get 10% off"),
    ("en", "Store", "Use code SAVE20 today"),
    ("en", "Store", "Use code 4821 for 20% off everything"),
    ("en", "Shop", "Product code 4821 on aisle 3"),
    ("en", "Shop", "Color code 4821 for paint"),
    ("en", "Shop", "Reference code 482913 for your booking"),
    ("en", "Metric", "Your balance is 4821 points"),
    ("en", "Metric", "2026 was 4821 km"),
    ("en", "Build", "Build 482913 is ready"),
    ("en", "Build", "Version 4.8.2913 installed"),
    ("en", "Sport", "You scored 4821 points in the code challenge"),
    ("en", "Ticket", "Ticket 482913 for room 4821"),
    ("en", "Airport", "Gate 12 closes at 1230"),
    ("en", "Bill", "Invoice 482913 total 4821.00"),
    ("en", "Bank", "Card ending 4821 was charged"),
    ("en", "Cafe", "Table 12 for 4821 guests"),
    ("en", "Weather", "Temperature 482.9 degrees"),
    ("en", "Office", "The meeting room code 4821 was changed"),
    ("de", "Shop", "Deine Bestellung 482913 wurde versandt."),
    ("de", "Shop", "Rabattcode 4821 eingelöst"),
    ("de", "Post", "Sendung 482913 unterwegs. Paket-Nr. 77102938."),
    ("fr", "Shop", "Votre commande 482913 est expédiée."),
    ("fr", "Shop", "Prix : 4 821 € TTC"),
    ("es", "Airline", "Vuelo 4821 sale a las 12:30"),
    ("es", "Hotel", "Habitación 4821 lista"),
    ("it", "Shop", "Ordine 482913 spedito. Tracking 77102938."),
    ("pt", "Shop", "Seu pedido 482913 chegou"),
    ("nl", "Shop", "Je bestelling 482913 is verzonden."),
    ("pl", "Shop", "Zamówienie 482913 wysłane. Cena 4821 zł"),
    ("sv", "Post", "Ditt paket 482913 är på väg"),
    ("ru", "Shop", "Заказ 482913 отправлен. Цена 4821 руб."),
    ("tr", "Shop", "Sipariş 482913 kargoda. Toplam 4821 TL"),
    ("id", "Shop", "Pesanan 482913 dikirim. Total Rp 482.913"),
    ("vi", "Shop", "Đơn hàng 482913 đã giao. Tổng 4821 đ"),
    ("ar", "Shop", "تم شحن الطلب 482913"),
    ("hi", "Shop", "आपका ऑर्डर 482913 भेजा गया"),
    ("zh", "Shop", "订单 482913 已发货"),
    ("ja", "Shop", "注文 482913 を発送しました"),
    ("ko", "Shop", "주문 482913 발송 완료"),
    ("uk", "Shop", "Замовлення 482913 відправлено"),
    ("fi", "Shop", "Tilaus 482913 lähetetty"),
    ("da", "Shop", "Din ordre 482913 er afsendt"),
    ("no", "Shop", "Bestilling 482913 er sendt"),
    ("en", "Mail", "Your verification code was sent to +1 555-0123"),
    ("de", "Shop", "Dein Paket 482913 kommt um 1430 an"),
    ("fr", "Shop", "Il est 19h30, code postal 75001"),
    ("es", "Airline", "El tren 4821 sale a las 1230"),
    ("ru", "Shop", "Счёт 4821 рублей"),
    ("en", "Sport", "Score 2 to 1, 4821 fans"),
    ("en", "Shop", "Enter code at checkout 4821"),
    ("en", "Mail", "Your order code 482913 is ready for pickup"),
    ("en", "Post", "Tracking code 77102938 for your parcel"),
    ("en", "Mail", "Your code is 2048"),
    ("en", "Mail", "Your PIN is 2048"),
]


def main():
    hits = [(lang, title, text, want, codes.find(title, text)) for lang, title, text, want in CODES]
    bad = [h for h in hits if h[4] != h[3]]
    for lang, title, text, want, got in bad:
        print(f"FAIL  a code was not found ({lang}): {text[:60]!r} gave {got!r}")
    L.check(f"{len(CODES)} messages with a code: each code found exactly", not bad, f"{len(bad)} missed")
    langs = {lang for lang, *_ in CODES}
    L.check(f"the code messages are in {len(langs)} languages (at least 12)", len(langs) >= 12, sorted(langs))
    wrong = [(lang, text, codes.find(title, text)) for lang, title, text in NOT_CODES if codes.find(title, text)]
    for lang, text, got in wrong:
        print(f"FAIL  a false code ({lang}): {text[:60]!r} gave {got!r}")
    L.check(f"{len(NOT_CODES)} numbers that are not codes: none taken for one", not wrong, f"{len(wrong)} false")
    total = len(CODES) + len(NOT_CODES)
    L.check(f"{total} messages in all, at least 120, about half not codes",
            total >= 120 and 0.4 <= len(NOT_CODES) / total <= 0.6, f"{len(NOT_CODES)} of {total}")
    L.check("the empty message gives no code", codes.find("", "") is None)
    L.check("a title and a text join: a word in the title counts for a number in the text",
            codes.find("Verification code", "Your number is 482913") == "482913")
    L.check("a very long message ends in time", codes.find("x" * 50000, "code 482913") is None)
    L.finish()


if __name__ == "__main__":
    main()
