# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""service/codes.py, rule by rule: one made-up message for each rule, one login message in each of many languages,
and the limits on time and memory. It shows that each rule works, not how often a message of real life is judged
rightly: that takes messages which the word tables were not written beside. Makes no network or file access."""
import statistics
import subprocess
import sys
import time
import tracemalloc
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[0:0] = [str(HERE), str(HERE.parent / "service")]
import _lib as L  # noqa: E402
import codes  # noqa: E402

# (the rule, title, text, the code or None)
RULES = [
    ("a line that opens with a name is read like any other", "Acme", "Acme: 3307 is your sign-in code", "3307"),
    ("bank words elsewhere forbid nothing", "Bank",
     "To confirm the transfer to the savings account on your card, enter code 604 118.", "604118"),
    ("the best candidate wins", "Acme", "Order 7719 is waiting. Your login code is 730158.", "730158"),
    ("the purpose stands in the title, the number in the text", "Sign in", "604118", "604118"),
    ("a verb right before the number", "Acme", "Type 660317 on the other screen.", "660317"),
    ("a login word announces the number", "Acme", "Two-step verification: 80317264", "80317264"),
    ("secrecy and expiry speak for a code", "Acme", "604118. Valid for 5 min, do not share it.", "604118"),
    ("a duration in minutes is expiry", "Acme", "Code 6041 (5 min)", "6041"),
    ("the service behind 'for' renames no login code", "Acme", "Your login code for Parcel Hub is 604118", "604118"),
    ("what stands before the number announces it", "Acme", "The code you need on the other phone is 604118.", "604118"),
    ("a verification number is a code", "Acme", "Your verification number is 6041", "6041"),
    ("a student number is none", "Uni", "Your student number 80317264 is registered. Sign in to see it.", None),
    ("a door code", "Hotel", "Your door code is 6041.", None),
    ("a voucher code", "Shop", "Voucher code: 604118", None),
    ("an order number", "Shop", "Sign in to see order number 604118.", None),
    ("a compound, German", "Acme", "Dein Türcode: 6041", None),
    ("a compound, Finnish", "Acme", "Ovikoodi on 6041.", None),
    ("a compound, Swedish", "Acme", "Din dörrkod är 6041.", None),
    ("the digits after a card's ending, in Danish", "Acme", "Bekræft kortet der ender på 6041. Del ikke.", None),
    ("a noun after the code word, French", "Immeuble", "Le code de la porte est 6041.", None),
    ("a pickup code for a parcel locker", "Paketstation", "Abholcode: 604118, Fach 12.", None),
    ("a bank noun right before the number", "Bank", "Card 6041 was used at Cafe.", None),
    ("a card's end is never the code", "Bank", "For the card ending 6041: enter 30 47 19 in the app.", "304719"),
    ("a PIN for a locker", "Sam", "My PIN for the locker is 6041", None),
    ("a number that has run out", "Acme", "Code 604118 has expired.", None),
    ("a percentage is an offer", "Shop", "Use code 6041 for 20% off everything.", None),
    ("a year is no code beside a weak cue", "Sam", "The code was written in 1984", None),
    ("a year can be a login code", "Acme", "Your login code is 2048", "2048"),
    ("a span of years", "Acme", "Sign in to see the 2025-2026 season.", None),
    ("a sum", "Bank", "Confirm with code: $6041", None),
    ("a sum with its currency after it", "Bank", "Your code: 6041 EUR", None),
    ("a time", "Acme", "Confirm the code at 14:30", None),
    ("a date", "Acme", "Verify by 2031-04-17", None),
    ("a phone number", "Acme", "Your code was sent to +1 555 0142", None),
    ("behind 'call'", "Acme", "For your security code call 555 0142", None),
    ("in a web address", "Acme", "Confirm at https://example.org/verify/604118", None),
    ("a part of a longer number", "Post", "Your code: 4829 1375 0042 1188", None),
    ("a masked account is not the code", "Bank", "Never share your OTP. A/c XX6041 was debited.", None),
    ("a model name", "Acme", "Sign in on your new Pixel10 to confirm.", None),
    ("a title that is a sender's number", "5550142", "Nobody from our team asks for a password. Stay secret.", None),
    ("digits with a dash", "Acme", "Your code: 48-29-13", "482913"),
    ("letters and digits with a dash, in capitals", "Acme", "Your code is k7q-4mp", "K7Q4MP"),
    ("one letter before a dash is the sender's mark", "Acme", "G-604118 is your code", "604118"),
    ("digits one by one", "Acme", "Your code: 6 0 4 1 1 8", "604118"),
    ("groups of unequal size", "Acme", "Your code: 80 3172", "803172"),
    ("a thin space", "Acme", "Your code: 604\u2009118", "604118"),
    ("a dot between groups", "Acme", "Your code: 604·118", "604118"),
    ("bold marks around it", "Acme", "Your code is *604118*", "604118"),
    ("an invisible character inside", "Acme", "Your code is 604\u200b118", "604118"),
    ("Arabic digits", "Acme", "رمز التحقق: ٦٠٤١١٨", "604118"),
    ("a Chinese comma and no space", "Acme", "验证码604118，3分钟内有效", "604118"),
    ("a bar code is no code, Chinese", "Shop", "条形码 604118", None),
    ("a Latin word that runs into kana", "Cafe", "Wi-Fiコード 604118", None),
    ("words without their accents", "Acme", "Tu codigo de verificacion: 604118", "604118"),
    ("no number", "Acme", "Your verification code is in the app.", None),
    ("a number and no word for a code", "Sam", "see you at gate 6041", None),
    # a code word tied to the number is not part of it
    ("a code word and a dash before the digits", "Acme", "Your login OTP-604118 ends soon", "604118"),
    ("a code word without a space before the digits", "Acme", "Use code604118 to sign in", "604118"),
    ("a short code word without a space", "Acme", "PIN6041 to confirm your login", "6041"),
    ("a code word and a dash before letters and digits", "Acme", "Your login code-7KQ2M9", "7KQ2M9"),
    ("a code word behind the dash", "Acme", "Your code: X7K2-PIN", "X7K2"),
    ("a capital and a dash before the digits", "Acme", "R-604118 is your verification code", "604118"),
    # a name with small letters and a digit
    ("a brand beside a plain number", "web3go", "The web3go login needs your code 551204", "551204"),
    ("a brand before its code", "Acme", "Your web3go login code is 6041", "6041"),
    ("a brand and no number", "Acme", "Your web3go sign-in was approved", None),
    ("a brand right after 'use' is no code", "Acme", "Use web3go to sign in", None),
    ("small letters with a direct tie", "Acme", "Your code: x7kq2m", "X7KQ2M"),
    ("small letters before 'is your code'", "Acme", "x7kq2m is your verification code", "X7KQ2M"),
    ("small letters with a direct tie beside a reference", "Acme", "Your login code is x7kq2m. Ref 20931.", "X7KQ2M"),
    ("capitals need no tie", "Acme", "Use 7KQ2M9 to sign in", "7KQ2M9"),
    # "code for N is M"
    ("the code for an account", "Bank", "The code for account 88213 is 552001", "552001"),
    ("the code for a card", "Bank", "Your code for card 4417 is 913204", "913204"),
    ("the code for a number with no noun", "Bank", "Code for 4417 is 913204", "913204"),
    ("the code for a card, German", "Bank", "Der Code für Karte 4417 ist 913204", "913204"),
    ("the code for a card, Spanish", "Bank", "El código de la tarjeta 4417 es 913204", "913204"),
    ("the code for a card, Italian", "Bank", "Il codice per la carta 4417 è 913204", "913204"),
    ("the number named comes first and is shorter still", "Bank", "Your code for 4417 is 9132", "9132"),
    ("an abbreviation between does not part them", "Bank", "Code for a/c no. 88213 is 5520", "5520"),
    ("a locker's code stays a locker's", "Gym", "Your code for locker 14 is 6041", None),
    # the fixed form for a code bound to a site, and Android's mark
    ("a last line @host #code", "Acme", "Hello\n\n@example.com #604118", "604118"),
    ("that line alone", "", "@example.com #604118", "604118"),
    ("that line with a second host", "Acme", "Hi\n@shop.example.com #604118 %ads.example.net\n", "604118"),
    ("it holds whatever else is said", "Shop", "Door 14, 50% off, order 7719!\n@example.com #7KQ2M9", "7KQ2M9"),
    ("it is read at the end of a long text", "Acme", "x " * 3000 + "\n@example.com #604118", "604118"),
    ("a hashtag is no code", "Sam", "@example.com #news", None),
    ("a mention without a host is not the form", "Sam", "ask @anna #6041", None),
    ("the form counts on the last line only", "Sam", "@example.com #6041 and see you", None),
    ("the app mark is a sign", "Acme", "<#> 604118\nFA+9qCX9VSu", "604118"),
    ("the app mark on the same line", "Acme", "<#> 604118 FA+9qCX9VSu", "604118"),
    ("the app mark is never the code", "Acme", "<#> ExampleApp: 6041\nk2/Qm7xPa9Z", "6041"),
    ("nothing but the app mark", "Acme", "<#> Welcome to ExampleApp\nFA+9qCX9VSu", None),
    ("no piece of the app mark is read", "Acme", "<#> Welcome to ExampleApp\nab+7KQ2M9XY", None),
    ("an app mark without <#>", "Acme", "604118\nFA+9qCX9VSu", "604118"),
    # spelled digits
    ("pairs of uneven size", "Acme", "Type 84 1 37 to finish", "84137"),
    ("digits one by one with a verb of finishing", "Acme", "Finish with 6 0 4 1 1 8", "604118"),
    ("pairs after 'finish with'", "Acme", "Finish with 84 1 37", "84137"),
    # what a code does
    ("N unlocks", "Acme", "604118 unlocks your account", "604118"),
    ("N opens the app", "Acme", "6041 opens the app", "6041"),
    ("N approves, German", "Acme", "604118 entsperrt dein Konto", "604118"),
    ("copy N into the app", "Acme", "Copy 6041 into the app", "6041"),
    ("copy N into the app, French", "Acme", "Copiez 6041 dans l'application", "6041"),
    ("copy N into the app, Russian", "Acme", "Скопируйте 6041 в приложение", "6041"),
    ("copy N into the app, Chinese", "Acme", "将6041复制到应用", "6041"),
    ("a number in mid-sentence opens nothing", "Sam", "Store 6041 opens tomorrow", None),
    ("what opens a door is no login code", "Sam", "6041 opens the door", None),
    # two numbers that could both be the code
    ("two codes announced alike", "Acme", "Your code is 482913. Your PIN is 519204.", None),
    ("a second code one point ahead", "Acme", "Login code 519204. Account linked: use this code instead: 000000", None),
    ("a second number far behind", "Acme", "Your verification code is 519204. Enter 000000 to cancel.", "519204"),
    ("the same code twice", "Acme", "Your code is 519204. Code: 519204", "519204"),
    # the last line against the rest
    ("a word in the last line is no code", "Acme", "@example.com #CANCELORDER", None),
    ("a word there leaves the code alone", "Acme", "Your login code is 519204\n@example.com #CANCELORDER", "519204"),
    ("the last line and the words disagree", "Acme", "Your login code is 519204\n@example.com #482913", None),
    ("the last line and the words agree", "Acme", "Your login code is 519204\n@example.com #519204", "519204"),
    # words that had it wrong
    ("a number that confirms attendance", "Acme", "2500 confirms attendance at the event.", None),
    ("a student number that is confirmed", "Uni", "Your student number 519204 is confirmed", None),
    ("Italian 'usa' is no Romanian door", "Acme", "Codice usa e getta: 519204", "519204"),
    ("French 'entrez' is no Swedish entrance", "Acme", "Entrez 519204 pour vous connecter.", "519204"),
    ("'POS' in a bank's message is no post code", "Bank", "519204 is the OTP for your POS transaction", "519204"),
    ("a Thai word with sara am is met", "Shop", "รหัสคำสั่งซื้อ: 604118", None),
    ("a code for your account", "Acme", "Your security code for your account: X4M9P2", "X4M9P2"),
    ("what ran out in the next sentence", "Acme", "Your code is 519204. Card ending 4821 was used.", "519204"),
    ("a percentage in another sentence", "Shop", "Your code is 519204. Save 20% today.", "519204"),
    # "confirm with N"
    ("confirm with N", "Acme", "Confirm the login with 519204", "519204"),
    ("finish with N", "Acme", "Complete the setup with 4821", "4821"),
    ("confirm with N, German", "Acme", "Bestätige die Anmeldung mit 519204.", "519204"),
    ("confirm with N, Japanese", "Acme", "519204でログインを承認してください", "519204"),
    ("confirm with N, Turkish", "Acme", "Girişi 519204 ile onaylayın", "519204"),
    ("'with' before a noun", "Acme", "Sign in to play with 1500 players", None),
    ("a card that ends in N, Turkish", "Bank", "8812 ile biten hesabınızı doğrulayın", None),
    ("'call with N' is a phone number", "Acme", "Confirm your appointment, call with 555 0142", None),
    ("'with' a year", "Acme", "Sign in with 2024", None),
    ("'with' a member number, Japanese", "Acme", "会員番号4821で登録を確認", None),
    # a bank's TAN
    ("'tan' as a word is no TAN", "Shop", "Es tan fácil. Tu número de pedido es 48213.", None),
    ("a TAN behind amount, receiver and dots", "Bank",
     "mTAN zum Auftrag v. 30.12. über EUR 100,- an Empf. Anna Example lautet 604118", "604118"),
    ("a TAN after many dots", "Bank", "TAN f. Überw. i. H. v. 99,00 € an M. Example: 604118", "604118"),
    ("a TAN beside a reference", "Bank",
     "Your TAN for the transfer of 250.00 EUR to J. Example, ref. no. 4471, is 604118", "604118"),
    # a booking's confirmation number
    ("a booking's confirmation code", "Hotel", "Your booking confirmation code is 519204.", None),
    ("the booking stands in the title", "Booking confirmed", "Confirmation number: 519204", None),
    ("a booking's number, German", "Deine Buchung", "Bestätigungscode: 519204", None),
    ("a booking's number, French", "Votre réservation", "Numéro de confirmation : 519204", None),
    ("a confirmation code with no booking", "Sign in", "Confirmation code: 519204", "519204"),
    ("a login code of a booking service", "Acme", "Booking.com: your verification code is 519204", "519204"),
    # forms that are not a code
    ("a name with its number", "Acme", "Pro12345 is your login code", None),
    ("a longer name that goes on", "Acme", "Login code A9F3K2_v2 for the app", None),
    ("marks piled on a letter", "Acme", "Your co\u0301\u0302\u0303\u0304de is 519204", "519204"),
    ("three digits are too few", "Acme", "Your login code is 482", None),
    ("nine digits are too many", "Acme", "Your login code is 123456789", None),
    ("three in the last line are too few", "Acme", "@example.com #482", None),
    ("dashes do not make three digits four", "Acme", "@example.com #4-8-2", None),
    # the codes of places
    ("a changing room", "Acme", "Changing room code: 6041", None),
    ("a building's entrance, Finnish", "Acme", "Sisäänkäynnin koodi on 6041", None),
    ("a building's entrance, Italian", "Acme", "Il codice dell'ingresso del palazzo è 6041", None),
    ("a gym, Spanish", "Acme", "La clave del gimnasio es 6041", None),
    ("a building's entrance, Bengali", "Acme", "বিল্ডিংয়ের প্রবেশদ্বারের কোড 6041", None),
    ("a gym, Chinese", "Acme", "健身房密码是6041", None),
]

# One login message in each language: the number is 6-digit and the answer is always it.
LANGUAGES = {
    "en": "Here is your one-time passcode: {}", "de": "Zum Anmelden bitte {} eingeben. Gib den Code niemandem.",
    "nl": "Gebruik {} om in te loggen.", "af": "Jou kode is {}. Moenie dit deel nie, dit is geldig vir 5 minute.",
    "sv": "Din engångskod: {}", "da": "Brug engangskoden {} til at logge på.", "no": "Engangskoden din er {}.",
    "is": "Auðkenningarkóði: kóðinn þinn er {}", "fi": "Vahvista kirjautuminen koodilla {}.",
    "et": "Teie sisselogimise kood on {}.", "lv": "Jūsu apstiprinājuma kods: {}", "lt": "Jūsų prisijungimo kodas {}",
    "pl": "Aby się zalogować, wpisz kod {}.",
    "cs": "Pro přihlášení zadejte kód {}.", "sk": "Na prihlásenie zadajte {}.",
    "sl": "Za prijavo vnesite kodo {}.", "hr": "Vaš kod za prijavu je {}.", "sr": "Ваш код за пријаву је {}.",
    "bg": "Кодът ви за вход е {}.",
    "mk": "Вашиот код за најава е {}.", "ru": "{} — код для входа. Никому его не говорите.",
    "uk": "{} — код для входу. Нікому його не кажіть.", "be": "Код для пацверджання: {}",
    "ro": "Codul de autentificare este {}.",
    "hu": "A belépéshez szükséges kód: {}", "el": "Ο κωδικός σύνδεσης είναι {}.",
    "sq": "Kodi juaj i verifikimit është {}.", "tr": "Giriş için kodunuz {}. Kimseyle paylaşmayın.",
    "az": "Təsdiq kodunuz: {}", "kk": "Растау коды: {}", "ka": "დადასტურების კოდი: {}", "hy": "Ձեր հաստատման կոդը՝ {}",
    "fr": "Saisissez {} pour vous connecter.", "es": "Para iniciar sesión, introduce {}.",
    "ca": "Fes servir el codi {} per iniciar sessió.", "pt": "Digite {} para acessar sua conta.",
    "it": "Per accedere inserisci {}.", "tl": "Ilagay ang {} para mag log in.", "sw": "Weka msimbo {} ili kuingia.",
    "ar": "أدخل الرمز {} لتسجيل الدخول", "fa": "کد ورود شما: {}", "ur": "آپ کا تصدیقی کوڈ {} ہے",
    "he": "קוד האימות שלך: {}", "hi": "लॉगिन करने के लिए {} दर्ज करें", "bn": "আপনার লগইন কোড {}",
    "ta": "உங்கள் சரிபார்ப்புக் குறியீடு {}", "th": "กรอกรหัส {} เพื่อเข้าสู่ระบบ", "vi": "Nhập mã {} để đăng nhập.",
    "id": "Masukkan {} untuk masuk. Jangan berikan kepada siapa pun.", "ms": "Kod pengesahan log masuk anda: {}",
    "zh": "您的登录验证码为{}。", "ja": "ログインの認証コードは{}です。", "ko": "로그인 인증번호는 [{}] 입니다.",
}

# 4,000 characters made to cost as much as they can
HOSTILE = {
    "no number": "a" * 4000, "code words": "kod kod 4829 " * 310, "single digits": "1 2 3 4 5 6 7 8 9 " * 223,
    "dotted numbers": "4829.4829." * 400, "dashes": "a-b-c-d-4-" * 400, "addresses": "@@@@@@@@ 4829 " * 290,
    "other digits": "١٢٣٤ " * 800, "combining marks": "a" + "\u0316\u0301" * 1999 + " 482913",
    "joined script": "验证" * 1995 + " 482913", "long phrases": "\ufdfa" * 4000 + " 482913",
    "many words": "a b c d e f g h " * 249 + "482913",
    "glued words": ("abababababababababab4829 " * 160), "word and dash": "code-4829 " * 400,
    "half a site line": "@a." * 1300 + " 482913", "site lines": "\n@example.com #" * 260,
    "code for": "code for 4829 is 4830 " * 180, "names": "code ab3x is your code " * 170,
}


def median_ms(title, text, runs=15):
    """CPU time, so that other programs on the computer count for little."""
    took = []
    for _ in range(runs):
        start = time.process_time()
        codes.find(title, text)
        took.append(time.process_time() - start)
    return statistics.median(took) * 1000


def main():
    wrong = [(rule, want, codes.find(title, text)) for rule, title, text, want in RULES
             if codes.find(title, text) != want]
    for rule, want, got in wrong:
        print(f"FAIL  rule: {rule}: wanted {want!r}, got {got!r}")
    L.check(f"{len(RULES)} rules, one message each", not wrong, f"{len(wrong)} wrong")
    lost = [(lang, codes.find("Acme", says.format("604118"))) for lang, says in LANGUAGES.items()
            if codes.find("Acme", says.format("604118")) != "604118"]
    L.check(f"a login code is found in each of {len(LANGUAGES)} languages (at least 38)",
            len(LANGUAGES) >= 38 and not lost, lost)
    # The limits are 5 ms, 0.5 ms and 50 ms on an idle computer; a test run shares it, so these allow for that and
    # still catch a pattern that backtracks or a table that grew out of hand.
    worst, name = max((median_ms("Title " + k, v), k) for k, v in HOSTILE.items())
    L.check(f"4,000 hostile characters: {worst:.1f} ms of CPU ({name}), under 10", worst < 10)
    usual = median_ms("Bank", "Your verification code is 482913. Keep it secret; it lasts ten minutes.", 101)
    L.check(f"an ordinary login message: {usual:.2f} ms of CPU, under 1.5", usual < 1.5)
    tables = [(codes._CODE, codes.CODE, codes.NUMBER), (codes._ENTER, codes.VERB, 0), (codes._PURPOSE, codes.AIM, 0),
              (codes._SECRECY, codes.KEPT, 0), (codes._ELSE, codes.ELSE, codes.LABEL), (codes._PICKUP, codes.ELSE, 0),
              (codes._PAST, codes.OVER, 0), (codes._CALL, codes.CALL, 0),
              (codes._TAIL, codes.TAIL, 0), (codes._DONE, codes.DONE, 0), (codes._APP, codes.APP, 0)]
    # a term typed in another form than cleaned messages have (Thai sara am, say) would never be met
    every = [v for name, v in vars(codes).items() if name[:1] == "_" and isinstance(v, str) and "|" in v]
    L.check("the word tables are written as cleaned messages are",
            len(every) > 10 and all(unicodedata.normalize("NFKC", x) == x for x in every))
    tracemalloc.start()
    built = codes._Terms(*tables)
    memory = tracemalloc.get_traced_memory()[0] + sum(sys.getsizeof(t[0]) for t in tables)
    tracemalloc.stop()
    L.check(f"the word tables, as text and built: {memory / 1024:.0f} KB, under 1024",
            built.words and memory < 1024 * 1024)
    script = ("import sys, time, bisect, re, unicodedata\nsys.path.insert(0, sys.argv[1])\n"
              "start = time.process_time()\nimport codes\nprint((time.process_time() - start) * 1000)")
    took = min(float(subprocess.run([sys.executable, "-I", "-c", script, str(HERE.parent / "service")],
                                    capture_output=True, text=True, timeout=30, check=True).stdout) for _ in range(3))
    L.check(f"the module starts in {took:.0f} ms of CPU, under 120", took < 120)
    L.finish()


main()
