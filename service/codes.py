# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Finds a login code in a notification's words: the code itself, or None.

First every number (or short mix of letters and digits) that has the form of a code is taken as a candidate, unless
the place it stands in says what it is: a sum, a time, a date, a phone number, a web address, a longer number. Then
each candidate gets points for what the words say about it, and the best one wins if it reaches THRESHOLD and leads
every other number by LEAD: a wrong code is worse than none. Title and text are one message: the purpose may stand in
one and the number in the other. Two forms made for machines are read first: the last line "@host #code" is the code
unless the rest gives another, and Android's app mark is never one.

The words are in one table for each idea, a line or so for each language or group of close languages; a word that
several share is written once. A term is a whole word; `word*` is a stem (any ending); `*part` may stand inside a
compound word; `~term` is the weaker sense of the table. Terms in scripts that join words to their neighbours
(Chinese, Japanese, Korean, Thai, Arabic, Hebrew) are found anywhere. Matching ignores capitals and the accents of
Latin and Greek letters, as short messages often leave them out. Reads at most LIMIT characters, looks at NUMBERS
numbers and reads the words around them, so a long hostile text costs little."""
import bisect
import re
import unicodedata

LIMIT = 4000            # characters read of a title and of a text
NUMBERS = 40            # places looked at that hold a digit
CANDIDATES = 12         # of them, the ones that are judged
AROUND = 200            # characters of words read on each side of a candidate
WORDS = 1200            # characters of words read in all

# The points. A candidate is a code from THRESHOLD on.
THRESHOLD = 5
LEAD = 2            # the best number is this far ahead of every other one, or there is no code
TIE_DIRECT = 5      # a code word says of this number that it is the code: "code: N", "N is your code"
TIE_NEAR = 3        # a code word stands in the same sentence
TIE_FAR = 1         # a code word stands somewhere in the message
NUMBER_WORD = -2    # the word only says "number", which names many things: a "verification number"
BARE_NUMBER = -4    # and no word for signing in stands before it: a "student number"
ENTER = 2           # a verb of typing or using stands by the number
AT_ONCE = 1         # the verb stands right before it: "Enter N"
PURPOSE = 2         # the message is about signing in, confirming, approving
SECRECY = 2         # the message speaks of secrecy, one use or running out, as messages with codes do
SHAPE = 1           # six digits, 3+3, letters and digits with a dash: forms of codes
SPELLED = 2         # digits one by one, or pairs with a single one, "84 1 37": hardly anything but a code
FINISHES = 4        # "N unlocks your account": the number does what a code does
APP_MARKED = 5      # "<#>" at the start: the message is written for an app to read its code
APP_SIGNED = 2      # an app's mark of 11 characters stands on the last line, without "<#>"
ONLY = 1            # no other number in the message could be meant
HEADING = 2         # "Two-step verification: N": a login word in the words that announce the number
ALONE = 1           # the number is a sentence by itself, or ends one after a colon, as apps show a code
PERCENT = -4        # a percentage speaks of an offer, not of a login
YEAR = -2           # four digits that read as a year
OTHER = -7          # a noun says that this number is something else: a door code, an order number
OTHER_NEAR = -2     # such a noun stands in the same sentence, not tied to the number
OTHER_FAR = -1      # such a noun stands somewhere
UNBACKED = -2       # and more so where nothing speaks of signing in or of secrecy
PAST = -4           # the number has run out or has been used

_CODE = """
en|*code|*codes|passcode|pass code|one time pass|one time pin|pin|password|otp|tan|~number
de|*passwort|*kennwort|mtan|pushtan|smstan|chiptan|phototan|kennzahl|~*nummer|~zahl
nl af sv|*wachtwoord|*kode|wagwoord|~nommer|*kod|*koden|*lösenord|*lösenordet
da no is|*passord|*passordet|*kóði|*kóðinn|*kóða|*kóðann|lykilorð*|~númer*
fi|tunnuksesi|kertakäyttötunnus*|*koodi|*koodisi|*koodinne|*koodilla|*koodia|*koodiasi|*salasana|salasanasi|tunnusluku*
|~*numero
et lv|*kood|*parool|*parooli|~number*|kods|kodu|koda|*kods|parol*|~numur*
lt pl|kodas|slaptažod*|kod|kodem|hasło|hasła
cs sk sl hr sr|heslo|hesla|~čísl*|kódom|kodo|kode|geslo|~števil*|lozink*|zaporka|~broj*|код*|лозинк*|шифр*|šifr*|~број*
bg mk ru be|парол*|пин|~номер*|пін|~нумар*
ro|cod|codul|codului|~număr|~numărul
hu el|*kódja|*kódod|*kódot|*kódodat|*kódját|*kóddal|jelszó*|*jelszó|jelszava*|~szám|~száma|κωδικ*|συνθηματικ*|~αριθμ*
sq tr az|kodi|kodin|fjalëkalim*|~numr*|kodun*|kodum|kodla|~numara*|~nömrə*
kk ka hy|құпиясөз*|құпия сөз*|~нөмір*|კოდ*|პაროლ*|პინ*|~ნომერ*|կոդ*|ծածկագ*|գաղտնաբառ*|~համար*
fr es gl|code|codes|mot de passe|~numéro|código|códigos|clave|contraseña|contrasinal
ca pt|codi|codis|contrasenya|clau|senha|palavra passe|chave
it tl sw|codice|codici|kodigo|msimbo|nambari ya siri|neno la siri|~nambari
ar fa ur|رمز|كود|كلمة المرور|كلمة السر|~رقم|کد|گذرواژه|~شماره|کوڈ|پاس ورڈ|پن کوڈ|او ٹی پی|~نمبر
he|קוד|סיסמה|סיסמא|~מספר
hi bn ta|कोड|पासवर्ड|पिन|ओटीपी|~नंबर|~संख्या|কোড|পাসওয়ার্ড|পিন|ওটিপি|~নম্বর|குறியீ*|கடவுச்சொல்*|ஒடிபி|~எண்
th|รหัส|พิน|โอทีพี|~หมายเลข
vi|bằng mã|mã dùng|mã otp|mã xác|mã pin|mã bảo|mã đăng|mã của|mã số|mã là|nhập mã|dùng mã|mật khẩu|mật mã
id ms zh|kodenya|kata sandi|sandi|~nomor|kata laluan|~nombor|码|碼|密码|密碼|口令|验证码|驗證碼|代码|代碼|~号码|~號碼|~编号
ja ko|コード|パスワード|パスコード|暗証番号|認証番号|確認番号|~番号|코드|인증번호|인증 번호|비밀번호|암호|승인번호|확인번호|~번호
"""

_ENTER = """
en|enter|entering|use|using|type|input|key in|paste|submit|provide|copy|tap in|fill in
de|gib|geben sie|gebe|eingeben|eingib|verwende*|nutze|nutzen|benutze*|tippe|kopiere|kopier|kopieren|trage
nl af sv|voer|vul|gebruik|invoeren|typ|tik|kopieer|plak|ange|skriv|använd|uppge|mata in|kopiera|klistra in
da no is|indtast|brug|angiv|skriv inn|tast inn|bruk|oppgi|angi|indsæt|lim inn|sláðu|notaðu
fi et|syötä|käytä|kirjoita|näppäile|sisesta*|kasuta*
lv lt|ievad*|izmanto*|įvesk*|naudok*
pl|wpisz|wprowadź|podaj|użyj|wpisać|wprowadzić|skopiuj|wklej
cs sk|zadejte|zadej|použijte|použij|vložte|opište|zadajte|zadaj|použite|zkopírujte|skopírujte
sl hr sr|vnesite|vnesi|vnosom|uporabite|vpišite|unesite|unesi|upišite|koristite|iskoristite|унесите|унеси|користите
|ukucajte|kopirajte|копирајте|zalijepite
bg mk|въведете|въведи|използвайте|внесете|користете|копирайте
ru be|введите|введи|используйте|укажите|ввести|впишите|увядзіце|скопируйте|вставьте|копируйте
uk|введіть|використайте|використовуйте|вкажіть|увести|скопіюйте|вставте
ro|introdu|introduceți|folosiți|folosește|utilizați|copiază|copiați|lipește
hu|írja be|írd be|adja meg|add meg|használja|használd|másolja|illessze be
el sq|εισάγετε|εισαγάγετε|πληκτρολογήστε|χρησιμοποιήστε|καταχωρήστε|αντιγράψτε|επικολλήστε|shkruani|përdorni|vendosni
tr az|girin*|kullanın*|yazın|girerek|daxil edin|istifadə edin|kopyala*|yapıştır*
kk ka hy|енгізіңіз|შეიყვან*|გამოიყენ*|մուտքագր*
fr|saisissez|saisir|entrez|entrer|tapez|utilisez|utiliser|indiquez|renseignez|copiez|copier|recopiez|collez
es gl|introduce|introduzca|ingresa|ingrese|escribe|usa|utiliza|utilice|teclea|introduza|copia|copie|pega|pegue
ca pt|introdueix|introduïu|escriu|fes servir|utilitza|digite|insira|utilize|informe|cole
it tl sw|inserisci|inserire|digita|utilizza|immetti|incolla|ilagay|gamitin|ipasok|weka|tumia|ingiza
ar fa ur|أدخل|ادخل|إدخال|استخدم|انسخ|الصق|وارد|استفاده کنید|درج|استعمال|کپی|کاپی
he|הזן|הזינו|הקלד|הקלידו|השתמש|העתק|הדבק
hi bn ta|दर्ज|डालें|उपयोग|प्रयोग|इस्तेमाल|লিখুন|ব্যবহার|প্রবেশ করান|உள்ளிட*|பயன்படுத்த*|कॉपी|কপি|நகலெடு*
th vi|กรอก|ใส่รหัส|ใช้รหัส|ป้อน|คัดลอก|nhập|sử dụng|dùng|sao chép
id ms zh|masukkan|gunakan|ketik|taip|salin|tempel|输入|輸入|填写|填寫|使用|复制|複製|粘贴|填入
ja ko|入力|ご利用|使用して|コピー|貼り付け|입력|사용하|복사|붙여넣
"""

_PURPOSE = """
en|sign in|signing in|signin|log in|logging in|logon|verif*|confirm*|authenticat*|authoris*|authoriz*|approv*|reset*
|regist*|2fa|mfa|two factor|two step|new device|sign up|signup|security|identity|it s you
de|anmeld*|anzumelden|einlogg*|einzulogg*|bestätig*|freigabe|freizugeben|zurücksetz*|zurückzusetz*|aktivier*
|zweifaktor*|neues gerät|neuen gerät|zugang*|sicherheit*|identität
nl af|inlog*|in te loggen|aanmeld*|bevestig*|goedkeur*|herstel*|nieuw apparaat|toegang*|tweestaps*|beveilig*|teken in
sv|logga in|bekräft*|godkänn*|återställ*|aktiver*|ny enhet|säkerhet*|tvåstegs*|tvåfaktor*
da no|log ind|logge ind|login*|bekræft*|godkend*|nulstil*|ny enhed|sikkerhed*|totrins*|tofaktor*|logg inn|logge inn
|innlogg*|pålogg*|bekreft*|godkjen*|tilbakestill*|sikkerhet*|totrinns*
is|innskrá*|skrá þig inn|staðfest*|auðkenn*
fi|kirjaudu*|kirjautu*|sisäänkirj*|vahvist*|varmist*|todenn*|tunnistau*|hyväksy*|nollaa|nollaus*|aktivoi*|rekister*
|uusi laite|turva*|kaksivaihe*
et|logimis*|logige|sisselog*|kinnit*|autendi*|lähtesta*|aktiveeri*|uus seade
lv|divpakāpj*|divfaktor*|pārbaud*|pieslēg*|pieteik*|apstiprin*|autentifi*|atiestat*|aktiviz*|jauna ierīce|drošīb*
lt|prisijung*|patvirtin*|atkūrim*|aktyv*|naujas įrenginys|saugum*
pl|zalog*|logowani*|potwierd*|weryfik*|uwierzytel*|autoryz*|zatwierd*|odzysk*|aktyw*|rejestr*|nowe urządzenie
|bezpiecze*|dostęp*
cs sk|přihlá*|ověř*|potvr*|autoriz*|obnov*|aktivac*|aktivuj*|nové zařízení|bezpečnost*|přístup*|nové zariadenie
sl hr sr|dvostopenj*|dvofaktor*|prijav*|potrd*|potrjev*|preverj*|preverit*|ponastav*|aktivir*|nova naprava|varnost*
|provjer*|novi uređaj|sigurnost*|двофактор*|пријав*|потврд*|верифи*|провер*|активир*|регистр*|безбедност*
bg mk|двуфактор*|двуетапн*|влез*|вписван*|потвърд*|удостовер*|ново устройство|сигурност*|најав*
ru be|вход*|войти|авториз*|подтвер*|аутентиф*|восстанов*|сброс*|активац*|двухэтапн*|двухфакторн*|новое устройство
|новом устройстве|безопасн*|личност*|доступ*|уваход*|увайсці|пацвердж*|пацвярдж*
uk|вхід|увійти|підтвер*|верифі*|автентиф*|віднов*|скидан*|активув*|реєстр*|двоетапн*|новий пристрій|безпек*
ro|acces|accesare|doi pași|doi factori|conect*|logare|aprob*|înregistr*|dispozitiv nou|securitat*
hu|bejelentkez*|belép*|megerősít*|igazol*|ellenőrz*|hitelesít*|azonosít*|jóváhagy*|visszaállít*|aktivál*|regisztr*
|új eszköz|biztonság*
el|συνδε*|επιβεβαί*|επαλήθευ*|ταυτοποί*|έγκρισ*|επαναφορ*|ενεργοποί*|εγγραφ*|νέα συσκευή|ασφαλεία*|δύο βημάτων
|δύο παραγόντων
sq|hyrje*|hyr në|kyç*|konfirm*|regjistr*|siguri*
tr az|giriş*|oturum*|doğrula*|onayla*|onay|kimlik*|sıfırla*|etkinleştir*|aktivasyon|kayıt*|yeni cihaz|güvenlik*
|daxil olma*|təsdiq*|qeydiyyat*
kk ka hy|кіру|растау*|тіркел*|შესვლ*|ავტორიზ*|დადასტურ*|ვერიფიკ*|რეგისტრაც*|մուտք|մուտքի|հաստատ*|նույնականաց*
fr|connexion|connecter|connectez|identifi*|authentifi*|valider|validation|validez|autoris*|double facteur|deux étapes
|deux facteurs|réinitialis*|activ*|inscription|inscrire|nouvel appareil|sécurité
es gl|iniciar sesión|inicio de sesión|inicia sesión|acceder|acceso|ingresar|autentic*|dos pasos|doble factor|validar
|nuevo dispositivo|seguridad|identidad
ca|dos passos|iniciar sessió|inici de sessió|inicia sessió|accedir|autoritz*|restabl*|nou dispositiu|seguretat
pt|entrar|iniciar sessão|acesso|acessar|aceder|aprovar|redefin*|recuper*|ativ*|duas etapas|dois fatores|cadastr*
|novo dispositivo|segurança|identidade
it|accesso|accedere|accedi|conferm*|reimposta*|ripristin*|attiva*|due passaggi|due fattori|nuovo dispositivo|sicurezza
|identità
tl sw|pag log in|mag log in|kumpirma*|beripika*|pagpapatunay|ingia|kuingia|thibitisha|uthibitisho|sajili*|usalama
ar|خطوتين|الثنائية|تسجيل الدخول|الدخول|تحقق|تأكيد|توثيق|المصادقة|تفعيل|إعادة تعيين|التسجيل|جهاز جديد|الأمان|هويتك
fa ur|دو مرحله|دو عاملی|ورود|تأیید|تایید|احراز|فعال‌سازی|بازیابی|ثبت نام|امنیت|لاگ ان|سائن ان|تصدیق|توثیق|رجسٹر
|سیکیورٹی
he|דו שלבי|שלבי|התחבר|כניסה|אימות|לאמת|לאשר|אישור|הפעלה|איפוס|הרשמה|מכשיר חדש|אבטחה|זהות
hi bn ta|दो चरण|दो कारक|लॉगिन|लॉग इन|साइन इन|सत्यापन|सत्यापित|पुष्टि|प्रमाणीकरण|रीसेट|सक्रिय|पंजीकरण|रजिस्ट्रेशन|वेरिफ*
|सुरक्षा|লগইন|লগ ইন|যাচাই|নিশ্চিত|ভেরিফ*|রেজিস্ট্রেশন|নিরাপত্তা|உள்நுழை*|சரிபார்*|உறுதி*|பதிவு*
th|สองขั้นตอน|สองปัจจัย|เข้าสู่ระบบ|ยืนยัน|ตรวจสอบ|เปิดใช้|ลงทะเบียน|รีเซ็ต|ความปลอดภัย
vi|hai bước|hai yếu tố|đăng nhập|xác minh|xác nhận|xác thực|đăng ký|kích hoạt|đặt lại|bảo mật|thiết bị mới
id ms|dua langkah|dua faktor|masuk|autentikasi|aktivasi|daftar|pendaftaran|atur ulang|perangkat baru|keamanan|log masuk
|pengesahan|sahkan|keselamatan|peranti baharu
zh|两步|兩步|双重|雙重|二次|登录|登入|登陆|登錄|验证|驗證|认证|認證|确认|確認|注册|註冊|激活|啟用|重置|绑定|綁定|安全|身份|授权|授權
ja|二要素|多要素|ログイン|サインイン|認証|本人|登録|有効化|再設定|リセット|承認|セキュリティ|2段階|二段階
ko|이중 인증|로그인|인증|본인|확인|가입|등록|승인|재설정|보안|2단계
"""

_SECRECY = """
en|never share|do not share|don t share|dont share|don t give|do not give|never ask|will not ask|secret|confidential
|valid for|valid until|expires|expiring|expiry|one time|onetime|single use|otp|mins|did not request|didn t request
|did not ask|didn t ask|not you|wasn t you|with anyone|to anyone
de|niemand*|nicht weiter*|nicht teilen|geheim*|vertraulich|gültig*|läuft ab|verfällt|einmal*|nicht angefordert
nl af|deel deze|geldig*|verloopt|eenmalig*|niet aangevraagd|negeer*|verval*
sv|dela inte|dela aldrig|ingen|hemlig*|giltig*|går ut|engångs*|inte begärt|bortse
da no|del ikke|del aldrig|hemmelig*|gyldig*|udløber|ikke anmodet|se bort|ikke del|del aldri|utløper|ikke bedt
is|ekki deila|gildir|rennur út
fi|älä jaa|älä kerro|älä anna|kenellekään|salainen|voimassa|vanhenee|vanhentuu|kertakäyt*|minuut*
et|ära jaga|ära avalda|kellelegi|salajane|kehtib|aegub|ühekordne|minut*
lv|neizpaud*|nevienam|nesaki*|derīgs|beidzas|vienreiz*
lt|niekam|nesidalin*|neatskleis*|galioja|vienkartin*
pl|nikomu|nie udostępniaj|nie podawaj|tajn*|poufn*|ważny|ważne|wygasa|jednorazow*|zignoruj
cs sk|nesdělujte|nesdílejte|platný|platnost*|vyprší|jednorázov*|ignorujte|nezdieľajte|neposkytujte
sl hr sr|nikomur|ne delite|velja*|poteče|enkratn*|nikome|nemojte dijeliti|ne dijelite|vrijedi|istječe|jednokratn*
|zanemarite|никоме|важи|истиче|једнократн*|ističe
bg mk|не споделяйте|валиден|валидна|изтича|еднократ*|игнорирайте|не споделувајте|истекува
ru be|никому|не сообщайте|не говорите|действ*|истекает|однораз*|минут*|проигнорируйте|не запрашивали|секрет*|дзейнічае
|аднараз*
uk|нікому|не повідомляйте|не кажіть|дійсний|дійсна|діє|спливає|хвилин*|проігноруйте|не запитували
ro|nu comunica|nu distribui*|nimănui|valabil*|expiră|unică folosință|o singură utilizare
hu|ne adja|ne add|ne ossza|senki*|titk*|érvényes|lejár|egyszer használatos|egyszeri|perc|percig|percen
el|μην το κοινοποι*|μη μοιρα*|μην μοιρα*|κανέν*|μυστικ*|ισχύει|λήγει|μίας χρήσης|λεπτά|αγνοήστε
sq|mos e ndani|askujt|vlen|skadon|një përdorim
tr az|paylaşmayın|paylaşmayınız|kimseyle|söylemeyin|gizli|geçerli*|tek kullanım*|dakika*|süresi|heç kim*|etibarlı
|dəqiqə*|birdəfəlik
kk ka hy|ешкімге|жарамды|бір реттік|არავის|მოქმედ*|წუთ*|ერთჯერად*|որեւէ|վավեր|րոպե*|մեկանգամ*
fr|ne partagez|ne le partagez|ne communiquez|à personne|confidentiel*|valable|valide|expire|usage unique
es gl|no lo compartas|no compartas|no comparta|no lo comparta|nadie|confidencial|válido|vigente|caduca|vence
|un solo uso|si no has|si no solicit*|non o compartas|ninguén
ca|no el comparteixis|no comparteixis|ningú|vàlid|un sol ús
pt|não compartilh*|não partilh*|ninguém|sigilo|válida|uso único|única vez
it|non condividere|non comunicare|non condividerlo|nessuno|riservato|scade|monouso|usa e getta
tl sw|huwag ibahagi|huwag ibigay|mag expire|usishiriki|usimpe
ar|لا تشارك|لأحد|سري|صالح|تنتهي|صلاحية|لمرة واحدة|دقيقة|دقائق|تجاهل
fa ur|در اختیار|به اشتراک|محرمانه|معتبر|منقضی|اعتبار|یکبار|یک بار|دقیقه|شیئر نہ|کسی|منٹ|ایک بار
he|אל תשתף|אל תמסור|לאף אחד|סודי|תקף|יפוג|חד פעמי|דקות
hi bn ta|साझा न|शेयर न|किसी|गोपनीय|मान्य|समाप्त|एक बार|वन टाइम|मिनट|শেয়ার করবেন না|কাউকে|গোপন|মেয়াদ|বৈধ|মিনিট|பகிர*
|யாரிடமும்|செல்லுபடி*|நிமிட*
th|ห้าม|อย่าเปิดเผย|อย่าแชร์|หมดอายุ|นาที|ครั้งเดียว
vi|không chia sẻ|không cung cấp|tuyệt đối|bí mật|hiệu lực|hết hạn|một lần|phút
id ms|jangan bagikan|jangan berikan|jangan beri|rahasia|berlaku|kedaluwarsa|sekali pakai|menit|jangan kongsi|rahsia
|sah selama|tamat tempoh|sekali guna|minit
zh|请勿|請勿|切勿|泄露|洩露|告知|有效|失效|过期|過期|分钟|分鐘|一次性|本人操作
ja|他人|教えない|共有しない|知らせない|有効|期限|分間|分以内|ワンタイム|心当たり
ko|타인|공유하지|알려주지|유효|만료|일회용|분 이내|분간|절대
"""

# What else a number can be. `~` marks the nouns that banks and shops write beside real codes: they count only
# where they stand right before the number.
_ELSE = """
en|student|sort code|sortcode|exit|return|source|dress|conduct|shed|cellar|basement|storage|mailbox|suitcase|office
|draw|lottery|issue|bug|commit|pr|path|queue|meter|prescription|gift card|checkout|check out|review|door|gate|entry
|lock|padlock|locker|bike|safe|alarm|garage|wifi|wi fi|network|hotspot|router|guest*|printer|parcel|package|delivery
|shipment|shipping|tracking|pickup|pick up|collection|coupon|promo*|discount|gift*|referral|ticket|flight|train|bus
|seat|room|table|meeting|zip*|post|postcode|area|country|error|status|build|invoice|receipt|reference|ref|product|item
|article|serial|model|bar|barcode|qr|color|colour|flat|apartment|unit|house|building|station|platform|route|line|bib
|~card|~payment|~transfer|~customer|~member*|~policy|~case|~claim|~file|~ending|~iban|~total|~amount|entrance
|front door|changing room*|locker room*|dressing room*|cloakroom*|gym|gymnasium|lobby|stairwell|elevator|laundry|sauna
|lockbox|key box|keybox|warehouse|clubhouse
de|schuppen*|keller*|büro*|briefkasten*|tür|türen|tor|haustür*|schloss|schließfach*|spind|fahrrad*|rad|tresor|garagen*
|wlan|park*|auftrag*|paket*|sendung*|versand*|liefer*|abhol*|gutschein*|aktion*|einlad*|buchung*|reservier*|flug*|zug
|bahn|sitz*|zimmer*|raum|tisch*|plz|postleit*|fehler*|version*|rechnung*|beleg*|artikel*|produkt*|serien*|modell*
|strich*|haus|wohnung*|gleis|linie|~konto*|~karte*|~zahlung*|~überweisung*|~kunden*|~mitglied*|~vertrag*|~aktenzeichen
|~endziffer*|~betrag|eingang|eingangs|eingangstür*|hauseingang*|umkleide*|garderobe*|fitnessstudio*|turnhalle*|gebäude*
|treppenhaus*|aufzug|waschküche*|schwimmbad*|hoftor*|schlüsselbox*|schlüsselkasten*
nl af|schuur*|kelder*|kantoor*|brievenbus*|deur*|poort|slot|kluis*|fiets*|gast*|bestel*|order*|zending*|verzend*
|bezorg*|afhaal*|cadeau*|korting*|actie|actiecode|uitnodig*|boeking*|reserver*|vlucht*|trein*|stoel*|kamer*|tafel*
|fout*|factuur*|~rekening*|~kaart*|~betaling*|~klant*|hek*|pakkie*|koepon*|afslag*|bespreking*|vlug|poskode|ingang*
|voordeur*|kleedkamer*|sportschool*|sportskool*|gimnasium|gebouw*|gebou|portiek*|trappenhuis|lift
sv|hämt|hämtning*|uthämtning*|utlämning*|port|porten|låskod|skåp|skåpet|cykel*|beställ*|försändelse*|leverans*
|spårning*|upphämt*|present|presentkort|kampanj*|inbjud*|boknings*|flyg*|tåg|tåget|plats|rum|bord|fel|felkod|~kort*
|~betalning*|~kund*|entrén|entrédörr*|ingång*|omklädningsrum*|gymmet|byggnad*|trapphus*|tvättstug*|förråd*|grind*
da no|dør*|låsekode|skab|skabet|gæste*|ordre*|bestil*|pakke*|forsendelse*|levering*|sporing*|afhent*|rabat*|gavekort
|kampagne*|invit*|booking*|fly|flyet|tog|plads|værelse|fejl*|vare|varer|~kunde*|sykkel*|gjeste*|sendingen|hente*|sete
|rom|feil*|indgang*|inngang*|omklædningsrum*|fitnesscenter*|træningscenter*|treningssenter*|bygning*|opgang*|oppgang*
|vaskerum*|vaskerom*|kælder*|kjeller*
is|hurð*|dyra|pöntun*|pakka*|sendingin|afslátt*|bókun*|herberg*|~reikning*|búningsklef*|líkamsrækt*|byggingar*|hlið
|hliðið
fi|ovi*|oven|portti*|portin|lukko*|lukon|kaappi*|pyörä*|vieras*|pysäköin*|tilaus*|tilaukse*|lähetys*|lähetyksen
|toimitus*|seuranta*|nouto*|alennus*|lahja*|kutsu*|varaus*|varaukse*|lento*|lennon|juna*|paikka|huone*|pöytä*|posti*
|virhe*|lasku*|tuote*|~tili*|~kortti*|~kortin|~maksu*|~asiakas*|sisäänkäyn*|pukuhuone*|pukukaap*|kuntosali*|salikoodi
|salin koodi|salin ovikoodi|salille|rakennu*|rappu|rapun|porrashuone*|porraskäytäv*|alaov*|ulko ov*|pesutup*|varasto*
|talon|kellari*|autotall*
et|uks*|värav*|luku*|kapp|ratta*|külalis*|tellimu*|paki*|saadetis*|jälgim*|soodus*|kingi*|broneering*|lennu*|rongi*|toa
|laua*|veakood|arve*|toote*|~kaardi*|~makse*|~kliendi*|sissepääs*|riietusruum*|jõusaal*|spordiklubi*|hoone*|trepikoja
|trepikoda|välisuks*|panipai*
lv|durvju|vārtu|slēdzen*|velosipēd*|viesu|stāvviet*|pasūtījum*|paka|pakas|paku|sūtījum*|atlaid*|dāvan*|lidojum*
|vilcien*|istab*|pasta|kļūd*|rēķin*|~konta|~kartes|~maksājum*|~klienta|ieejas|ģērbtuv*|sporta zāl*|trenažier*|ēkas
|kāpņu|noliktav*|pagrab*
lt|durų|spynos|dviračio|svečių|užsakym*|siunt*|nuolaid*|dovan*|skryd*|traukin*|kambar*|pašto|klaid*|sąskait*|~paskyros
|~kortel*|~mokėjim*|~kliento|įėjimo|persirengimo|sporto salė*|sporto salės|sporto klub*|pastato|laiptin*|vartų|rūsio
pl|kod kreskowy|kod pocztowy|drzwi|brama|bramy|bramk*|domofon*|zamek|zamka|kłódk*|szafk*|skrytk*|rower*|gości*
|zamówieni*|paczk*|przesyłk*|dostaw*|odbior*|zniżk*|kupon*|bon|zaprosz*|rezerwacj*|bilet*|lotu|pociąg*|miejsc*|stolik*
|poczt*|błąd|błędu|faktur*|~karty|~płatność|~płatności|~przelew*|~klient*|wejściow*|wejścia|wejścia do|szatni*|siłowni*
|budynk*|budynek|klatk*|furtk*|piwnic*|garaż*
cs sk|dveř*|brán*|zámku|skříňk*|kolo|kola|hostů|hosty|objednáv*|zásilk*|balík*|sledov*|vyzvednut*|slev*|dárk*|poukaz*
|pozvánk*|rezervac*|letu|vlak*|místo|místa|pokoj*|stůl|psč|chyb*|zboží|~účtu|~platb*|~zákazn*|zámok|bicyk*|zásielk*
|vyzdvihnut*|zľav*|darček*|miest*|izba|izby|izbu|stôl|~zákazní*|vchod*|vstupní dveř*|šatn*|posilovn*|posilňovn*|budov*
|sklepa|sklepní|pivnic*|garáž*|brank*
sl hr sr|vrata|vrat|ključavnic*|kolesa|gost*|naroč*|pošiljk*|dostav*|sledil*|popust*|darilni|soba|sobe|sobi|miza|mizo
|poštn*|napak*|račun*|~kartic*|~plačil*|portun*|brava|ormarić*|narudžb*|praćenj*|preuzimanj*|poklon*|pozivnic*|leta
|sjedal*|stola|poštansk*|grešk*|~uplat*|капиј*|брав*|бицикл*|гост*|паркинг*|поруџбин*|пакет*|пошиљк*|достав*|праћењ*
|попуст*|поклон*|купон*|воз|соб*|сто|поштанск*|грешк*|рачун*|~картиц*|~уплат*|porudžbin*|vhodn*|vhod|ulazn* vrat*
|garderob*|svlačionic*|slačilnic*|teretan*|fitnes*|zgrad*|stavb*|stubišt*|podrum*|klet|garaž*|гардероб*|свлачиониц*
|теретан*|зград*|подрум*
bg mk|врата*|портал*|ключалк*|шкафч*|колел*|поръчк*|пратк*|проследяв*|отстъпк*|ваучер*|промо*|подар*|покан*|резерваци*
|полет*|влак*|стая*|маса|пощенск*|фактур*|~сметк*|~карт*|~плащан*|порачк*|~картичк*|входна врата|входната врата
|съблекалн*|соблекувалн*|фитнес*|сград*|мазе*|гараж*|асансьор*
ru be|двер*|ворот*|калитк*|домофон*|подъезд*|замка|замок|ячейк*|велосипед*|парков*|заказ*|посылк*|отслежив*|трек*
|скидк*|приглаш*|брон*|билет*|рейс*|поезд*|вагон*|мест*|комнат*|столик*|почтов*|индекс*|ошиб*|накладн*|товар*|артикул*
|~счет*|~платеж*|~перевод*|~клиент*|~договор*|дзвяр*|замов*|пасылк*|зніжк*|~рахун*|~картк*|входной двери|раздевалк*
|спортзал*|тренажерн*|здани*|подвал*|пад езд*|шлагбаум*
uk|хвіртк*|під їзд*|шафк*|комірк*|посилк*|відстеж*|знижк*|запрошенн*|квит*|поїзд*|потяг*|місц*|кімнат*|поштов*|помилк*
|~платіж*|~клієнт*|роздягальн*|будівл*|будинк*|підвал*|вхідних дверей
ro|uşii|poartă|interfon*|lacăt*|dulap*|oaspeți*|parcare*|comandă|comenzii|colet*|livrare*|urmărire*|ridicare*|reducere*
|cadou*|voucher*|cupon*|rezervare*|zbor*|tren*|loc|camera*|poștal*|eroare*|factur*|produs*|~cont|~contul|~card*|~plată
|~transfer*|~client*|intrarea|vestiar*|sala de fitness|sala de sport|clădir*|blocului|scara|subsol*|garaj*
hu|ajtó*|kapu*|zár|zárkód*|szekrény*|kerékpár*|vendég*|rendelés*|csomag*|szállít*|kézbesít*|nyomkövet*|átvétel*|átvevő*
|kedvezmény*|ajándék*|meghív*|foglalás*|jegy*|járat*|vonat*|ülés*|szoba*|asztal*|irányító*|hiba*|számla*|termék*|cikk*
|~fiók*|~kártya*|~fizetés*|~utalás*|~ügyfél*|bejárat*|öltöző*|edzőterem*|edzőterm*|konditerem*|konditerm*|épület*
|lépcsőház*|pince*|garázs*|kiskapu*
el|πόρτ*|πύλ*|κλειδαρι*|ποδήλατ*|επισκεπτ*|στάθμευσ*|παραγγελ*|δέμα*|πακέτ*|αποστολ*|παράδοσ*|παρακολούθησ*|παραλαβ*
|έκπτωσ*|δώρ*|κουπόν*|προσκλ*|κράτησ*|εισιτήρ*|πτήσ*|τρέν*|θέσ*|δωμάτι*|τραπέζ*|ταχυδρομ*|σφάλμ*|τιμολόγ*|προϊόν*
|~λογαριασμ*|~κάρτ*|~πληρωμ*|~πελάτ*|κεντρική είσοδ*|αποδυτήρι*|γυμναστήρι*|κτίρι*|κτήρι*|πολυκατοικ*|υπόγει*|γκαράζ
sq|dera|derës|porta|porosi*|pako*|dërges*|zbritj*|rezervim*|fluturim*|dhom*|~llogari*|~kart*|ndërtes*|palestr*
|zhveshtor*|bodrum*|garazh*|pallati*
tr az|kapı*|bahçe|kilit*|dolap*|dolab*|bisiklet*|misafir*|otopark*|sipariş*|kargo*|gönderi*|teslim*|takip*|indirim*
|hediye*|kampanya*|davet*|rezervasyon*|uçuş*|sefer*|koltuk*|oda|odası|odanız|posta|hata*|fatura*|ürün*|~hesap*|~hesab*
|~ödeme*|~müşteri*|qapı*|sifariş*|bağlama*|endirim*|rezervasiya*|otaq*|bina|binanın|apartman*|bina giriş|apartman giriş
|soyunma|spor salon*|idman zal*|asansör*
kk ka hy|есік*|тапсырыс*|сәлемдеме*|жеңілдік*|бөлме*|~шот*|~карта*|კარ*|შეკვეთ*|ამანათ*|ფასდაკლებ*|ჯავშ*|ფრენ*|ოთახ*
|~ანგარიშ*|~ბარათ*|դուռ|դռան|պատվեր*|ծանրոց*|զեղչ*|ամրագր*|թռիչք*|սենյակ*|~հաշիվ*|~քարտ*|кіреберіс*|ғимарат*|жертөле*
|შესასვლ*|გასახდელ*|სპორტდარბაზ*|შენობ*|სარდაფ*|ჭიშკ*|մուտքի դռ*|հանդերձարան*|մարզասրահ*|շենք*|նկուղ*|դարպաս*
fr|cave|abri|bureau|porte|portail|immeuble|interphone|digicode|cadenas|casier|vélo|coffre|commande*|colis|livraison*
|expédition*|suivi|retrait|réduction*|remise|parrainage|billet*|vol|siège|chambre|salle|erreur|produit|barres|~compte
|~carte|~paiement|~virement|~dossier|~montant|entrée|vestiaire*|salle de sport|bâtiment*|hall|cage d escalier|ascenseur
|parking|portillon|boîte à clés
es gl|trastero|garaje|oficina|buzón|puerta|portón|candado|taquilla|casillero|bici*|aparcamiento|estacionamiento|pedido*
|envío*|entrega*|seguimiento|rastreo|recogida|retiro|descuento*|regalo|referido|reserva*|boleto*|vuelo|asiento
|habitación|sala|mesa|referencia|artículo|producto|barras|~cuenta|~tarjeta|~pago|~transferencia|~cliente|~expediente
|~importe|voo|~conta|~tarxeta|entrada|del portal|el portal|vestuario*|vestiario*|vestidor*|gimnasio*|ximnasio|edificio
|cochera|verja|rellano|ascensor|lavandería|piscina
ca|cadenat|convidat*|aparcament|paquet*|enviament|lliurament|seguiment|recollida|descompte*|regal|seient|habitació
|taula|~targeta|vestuari*|gimnàs|edifici|porteria|garatge*
pt|portão|cadeado|cacifo|armário|convidado*|estacionamento|encomenda*|pacote*|rastreio|rastreamento|rastreador
|levantamento|retirada|desconto*|cupom|cupão|presente|convite|indicação|bilhete*|passagem|trem|comboio|assento|lugar
|quarto|erro|produto|~cartão|~pagamento|~processo|~valor|portaria|vestiário*|balneário*|ginásio*|da academia
|na academia|prédio*|edifício*|garagem|elevador
it|cantina|ufficio|portone|cancello|citofono|lucchetto|armadietto|ospiti|parcheggio|ordine*|pacco*|spedizione*
|consegna*|tracciamento|ritiro|sconto*|buono|prenotazione*|biglietto*|volo|posto|stanza|tavolo|errore|fattura*
|riferimento|articolo|prodotto|barre|~conto|~carta|~bonifico|~pratica|~importo|ingresso|spogliatoi*|palestra*
|condominio|palazzo|cancelletto|androne|ascensore|box auto
tl sw|pinto|padala|diskwento|reserba*|mlango|kifurushi|punguzo|tiketi|~akaunti|~kadi|pasukan|bihisan|gusali|lango|jengo
|chumba cha kubadilishia
ar|الباب|باب|البوابة|قفل|واي فاي|الضيوف|موقف|الطلب|طلبك|طلبية|الشحنة|شحنتك|الطرد|طرد|التتبع|تتبع|الاستلام|خصم|الخصم
|قسيمة|كوبون|ترويجي|هدية|دعوة|الإحالة|حجز|الحجز|تذكرة|رحلة|القطار|مقعد|غرفة|طاولة|البريدي|خطأ|فاتورة|~حساب|~بطاقة|~دفعة
|~تحويل|~العميل|المدخل|مدخل|غرفة تبديل|غرفة الملابس|النادي الرياضي|الصالة الرياضية|الجيم|المبنى|العمارة|المصعد|الكراج
|المرآب
fa ur|درب|وای‌فای|مهمان|پارکینگ|سفارش|مرسوله|بسته|پیگیری|رهگیری|تحویل|تخفیف|هدیه|دعوت|معرف|رزرو|بلیط|پرواز|قطار|صندلی
|اتاق|میز|پستی|خطا|فاکتور|~کارت|~پرداخت|~مشتری|دروازہ|گیٹ|آرڈر|پارسل|ٹریکنگ|ڈسکاؤنٹ|رعایت|واؤچر|بکنگ|ٹکٹ|فلائٹ|کمرہ
|~اکاؤنٹ|~کارڈ|درب ورودی|ورودی ساختمان|رختکن|باشگاه|ساختمان|آسانسور|انباری|داخلی دروازہ|عمارت|جم کا
he|דלת|שער|מנעול|אורח|חניה|הזמנה|הזמנת|משלוח|חבילה|מעקב|איסוף|הנחה|קופון|מתנה|הטבה|טיסה|רכבת|חדר|שולחן|מיקוד|שגיאה
|חשבונית|~חשבון|~כרטיס|~תשלום|~לקוח|חדר הלבשה|מלתחה|מלתחות|מכון כושר|חדר כושר|בניין|לובי|מעלית|מחסן|חניון
hi bn ta|दरवाज़ा|गेट|ताला|वाईफाई|वाई फाई|मेहमान|पार्किंग|ऑर्डर|आर्डर|पार्सल|डिलीवरी|ट्रैकिंग|छूट|डिस्काउंट|कूपन|वाउचर
|ऑफर|प्रोमो|बुकिंग|आरक्षण|टिकट|फ्लाइट|ट्रेन|सीट|कमरा|कमरे|टेबल|पिनकोड|त्रुटि|बिल|~खाता|~खाते|~कार्ड|~भुगतान|~ग्राहक
|पीएनआर|দরজা|অর্ডার|পার্সেল|ডেলিভারি|ট্র্যাকিং|ছাড়|কুপন|ভাউচার|বুকিং|টিকিট|ফ্লাইট|ট্রেন|সিট|রুম|~অ্যাকাউন্ট|~কার্ড
|கதவு*|ஆர்டர்*|பார்சல்*|டெலிவரி*|தள்ளுபடி*|கூப்பன்*|முன்பதிவு*|டிக்கெட்*|ரயில்*|அறை*|~கணக்கு*|~அட்டை*|प्रवेश द्वार
|मुख्य द्वार|चेंजिंग रूम|जिम|इमारत|बिल्डिंग|लिफ्ट|गैराज|প্রবেশদ্বার*|প্রবেশপথ*|প্রবেশ দ্বার*|ভবন|ভবনের|বিল্ডিং*
|চেঞ্জিং*|পোশাক ঘর*|জিম|জিমের|জিমে|লকার*|দরজার|গেট|গেটের|তালা|তালার|আলমারি*|গ্যারেজ*|লিফট*|সিঁড়ি*|நுழைவாயில*
|உடை மாற்றும்|உடற்பயிற்சி*|ஜிம்*|கட்டிட*
th|ประตู|ไวไฟ|คําสั่งซื้อ|ออเดอร์|พัสดุ|จัดส่ง|ติดตาม|ส่วนลด|คูปอง|โปรโมชั่น|ของขวัญ|การจอง|ตั๋ว|เที่ยวบิน|รถไฟ|ที่นั่ง
|ห้อง|โต๊ะ|ไปรษณีย์|ใบแจ้งหนี้|สินค้า|~บัญชี|~บัตร|~ชําระ|ทางเข้า|ห้องเปลี่ยน|ฟิตเนส|ยิม|อาคาร|คอนโด|ลิฟต์|โรงรถ
vi|cổng|khóa|đơn hàng|bưu kiện|kiện hàng|vận đơn|giao hàng|giảm giá|khuyến mãi|ưu đãi|quà tặng|đặt chỗ|đặt phòng
|chuyến bay|mã vé|chuyến tàu|ghế|số phòng|số bàn|bưu chính|mã lỗi|hóa đơn|sản phẩm|giới thiệu|~tài khoản|~thẻ
|~giao dịch|lối vào|phòng thay đồ|phòng gym|phòng tập|tòa nhà|chung cư|thang máy|nhà xe|tủ đồ
id ms|pintu|gerbang|gembok|loker|sepeda|tamu|pesanan|pengiriman|resi|pelacakan|ambil|diskon|hadiah|undangan|pemesanan
|tiket|penerbangan|kereta|kursi|kamar|meja|kode pos|produk|~rekening|~akun|~kartu|~pembayaran|~pelanggan|pagar|jejak
|penjejakan|bungkusan|penghantaran|diskaun|baucar|tempahan|bilik|poskod|~akaun|~kad|ruang ganti|bilik persalinan
|pusat kebugaran|gedung|bangunan|lobi|lif|garasi|garaj
zh|取餐|取号|取號|排队|排隊|门|門|门禁|門禁|开锁|開鎖|柜|櫃|订单|訂單|单号|單號|快递|快遞|包裹|取件|取货|取貨|运单|運單|物流|优惠|優惠|折扣|券|促销|兑换|兌換|邀请|邀請|推荐|礼品|禮品|预订|预约
|預訂|預約|航班|车次|車次|座位|房间|房間|桌|邮编|郵編|电话|電話|邮政|条形码|二维码|条码|错误|錯誤|发票|發票|型号|商品|会议|會議|停车|停車|访客|訪客|~账户|~帳戶|~账号|~帳號|~卡号|~卡號|~尾号
|~尾號|~金额|~客服|入口|更衣室|健身房|大楼|大樓|楼栋|樓棟|单元|單元|电梯|電梯|车库|車庫|储物|儲物
ja|ドア|玄関|ロッカー|宅配ボックス|注文|荷物|配送|追跡|お問い合わせ番号|伝票|受け取り|受取|割引|クーポン|プロモーション|キャンペーン|紹介|招待|予約|チケット|フライト|便名|列車|座席|部屋|テーブル|郵便番号
|エラー|請求|製品|会議|駐車|~口座|~カード|~会員|~金額|入り口|エントランス|ジム|建物|マンション|エレベーター|倉庫
ko|현관|출입문|도어|자물쇠|사물함|보관함|주문|택배|배송|운송장|수령|할인|쿠폰|프로모션|추천인|초대|예약|항공편|열차|좌석|객실|테이블|우편번호|오류|청구|상품|제품|회의|주차|와이파이|게스트|~계좌|~카드
|~회원|~금액|입구|출입|탈의실|헬스장|체육관|건물|아파트|엘리베이터|차고|창고
"""

# Parcel lockers and the codes for fetching a parcel, which look most like login codes.
_PICKUP = """
|to pincode|at pincode|delivery pincode|parcel locker|paketomat*|pakketautomaat|packautomat*|packstation|paczkomat*
|pakomāt*|paštomat*|pakiautomaat*|csomagautomat*|почтомат*|поштомат*|пакетомат*|koda za prevzem|prevzemite
|код за взимане|код получения|код выдачи|пункт выдачи|код отримання|код для отримання|atsiėmimo|kättesaamise|saņemšanas
|kód na vyzdvihnutie|kód pro vyzvednutí|kod odbioru|átvételi|код за получаване|preuzimanje|nhận hàng|รับพัสดุ|পিকআপ
|पिकअप|픽업|取件码|取件碼|受取コード|paketfach|fach|ophaal*|hente*|fack|lokero*|nodalījum*|skyriuje|skyriaus|přihrádk*|schránk*
|priečink*|predal*|pretinac|pretincu|преузимањ*|прегратк*|подигањ*|бокс|клетка|постамат*|sertar*|easybox|rekesz*|θυρίδ*
|tërheqj*|consigne*|consigna|scomparto|خزانة|صندوق|کمد|لاکر|לוקר|लॉकर|লকার|ล็อกเกอร์|ตู้พัสดุ|tủ khóa|ngăn tủ|laci|自提
|提货|提貨|驿站|驛站|택배함
"""

# A number that is past, and a word before a phone number. These ideas need few words, so a line holds several
# languages.
_PAST = """
|has expired|have expired|was used|already used|already been used|has been used|no longer valid|abgelaufen
|bereits verwendet|wurde verwendet|is verlopen|al gebruikt|har löpt ut|er udløbet|har utløpt|vanhentunut|on aegunud
|wygasł|vypršel|vypršal|je istekao|истек|уже использован|вже використано|a expiré|déjà utilisé|ha caducado|ha expirado
|ya se usó|expirou|já foi utilizado|è scaduto|già utilizzato|a expirat|lejárt|έχει λήξει|süresi doldu|kullanıldı|已过期
|已過期|已失效|已使用|期限切れ|使用済み|만료되었|만료됐|หมดอายุแล้ว|đã hết hạn|đã được sử dụng|sudah kedaluwarsa|telah digunakan|انتهت صلاحية
|منقضی شده|פג תוקף
"""
_CALL = """
|call|calling|hotline|helpline|phone|telephone|tel|fax|whatsapp|dial|anruf*|rufen sie|ruf|telefon*|bel|ring|ringa|soita
|appelez|appeler|llama|llame|llámanos|chiama|chiamare|numero verde|ligue|zadzwoń|infolini*|volejte|zavolejte|sunați
|hívja|pozovite|позвоните|звоните|телефон*|τηλέφων*|arayın|hubungi|telepon|gọi|拨打|撥打|致电|致電|电话|電話|热线|전화|고객센터|โทร|اتصل
|هاتف|تماس|התקשר|फ़ोन|कॉल
"""

# What a code is said to do: "N unlocks your account", "finish with N".
_DONE = """
en|unlock|unlocks|will unlock|opens|approve|approves|will approve|finish|finishes|will finish|complete|completes
|verifies|authorizes|authorises|activates|signs you in|logs you in
de|entsperrt|entsperren|öffnet|bestätigt|genehmigt|schließt|abschließen|aktiviert
nl sv|ontgrendelt|opent|voltooit|bevestigt|voltooien|afronden|låser upp|öppnar|godkänner|slutför|bekräftar
da no fi et|låser op|låser opp|åbner|åpner|godkender|godkjenner|fuldfører|fullfører|bekræfter|bekrefter|avaa|hyväksyy
|viimeistelee|vahvistaa|avab|kinnitab
lv lt pl|atbloķē|apstiprina|atrakina|patvirtina|odblokuje|odblokowuje|otwiera|zatwierdza|potwierdza|dokończy
cs sl hr sr|odemkne|otevře|schválí|potvrdí|dokončí|odomkne|otvorí|odklene|odpre|potrdi|dokonča|otključava|otvara
|potvrđuje|откључава|потврђује
bg ru uk|отключва|отваря|потвърждава|одобрява|завършва|разблокирует|открывает|подтверждает|завершает|одобряет|розблокує
|відкриває|підтверджує|завершує
ro hu el|deblochează|deschide|aprobă|finalizează|feloldja|megnyitja|jóváhagyja|befejezi|megerősíti|ξεκλειδώνει|ανοίγει
|εγκρίνει|ολοκληρώνει|επιβεβαιώνει
sq tr kk ka hy|zhbllokon|miraton|përfundon|açar|onaylar|tamamlar|təsdiqləyir|ашады|растайды|ხსნის|ადასტურებს|բացում է
fr es ca pt it|débloque|déverrouille|ouvre|approuve|valide|confirme|termine|finalise|desbloquea|abre|aprueba|completa
|confirma|finaliza|autoriza|desbloqueja|obre|aprova|desbloqueia|conclui|sblocca|apre|approva|conferma
tl sw id vi|magbubukas|inafungua|inathibitisha|membuka|menyetujui|menyelesaikan|mở khóa|hoàn tất|phê duyệt
ar fa he|يفتح|يؤكد|يكمل|يوافق|باز می|تکمیل می|کھولتا|פותח|מאשר|משלים
hi bn ta th|खोलता|अनलॉक|আনলক|খুলবে|திறக்கும்|ปลดล็อก|อนุมัติ
zh ja ko|解锁|解鎖|批准|完成|で解除|で承認|で完了|解除|승인|완료|해제
"""

# Where a code is copied to: "copy N into the app".
_APP = """
|into the app|in the app|in your app|to the app|in die app|in der app|in de app|dans l application|dans l appli
|dans l app|en la app|en la aplicación|en tu app|no aplicativo|na app|nell app|nella app|na aplicação|в приложение
|в приложении|в додаток|в додатку|w aplikacji|do aplikacji|uygulamaya|uygulamada|i appen|sovellukseen|应用|應用|アプリ|앱
|ke aplikasi|di aplikasi|التطبيق|ऐप|ứng dụng|แอป
"""

# The words for "ending in": the digits beside them are the end of a card or account number.
_TAIL = """
|ending|ending in|ends in|ending with|last digits|last four|endet auf|endend auf|endziffern|eindigend op|eindigt op
|slutar på|slutter på|ender på|loppunumero|loppunumerot|lõpunumbrid|beigas|skaitmenys|kończącą się na|kończy się na
|zakończon*|końcówk*|končící na|končiacej na|končiacu na|koncovk*|končnic*|ki se konča na|završava na|završava sa
|završetk*|végződ*|terminată în|care se termină în|που λήγει σε|λήγει σε|τελειώνει σε|заканчивается на|оканчивается на
|окончанием|закінчується на|завершва на|sonu|biten|finissant par|finissant|terminant par|terminée par|se terminant par
|terminada en|terminado en|que termina en|acabada en|final|che termina con|che finisce con|terminado em|terminada em
|com final|de final|berakhir|berakhiran|nagtatapos sa|inayoishia|đuôi|số cuối|المنتهية بـ|تنتهي ب|پایان‌یافته به
|منتهی به|آخری ہندسے|שמסתיים ב|המסתיים ב|अंतिम अंक|শেষ সংখ্যা|ลงท้าย|ลงท้ายด้วย|末尾|下4桁|尾号|尾號|后四位|끝자리|뒷자리|নম্বর কার্ড
|पर खत्म|पर समाप्त|loppunumerot ovat|loppunumero on|ile biten|で終わる|로 끝나는|से समाप्त|से शुरू|দিয়ে শেষ|结尾|結尾
"""

# Right after a number these say that it is a sum or a measure; right before it, the signs and currency codes do.
_UNITS = ("eur usd gbp chf sek nok dkk isk pln czk huf ron bgn rsd rub uah inr idr myr thb vnd jpy cny krw aed sar "
          "egp zar brl mxn rmb hkd twd kr kc zl ft lei lv лв руб грн tl rp rm rs km m cm mm kg g mg l ml gb mb "
          "tb mah h hr hrs hours uhr min mins points pts punkte punten poäng puntos punti pontos puan баллов очков "
          "steps schritte kcal calories miles sq qm m2 kwh hz mhz ghz px days tage jours dias").split()
_SIGNS = "%‰€$£¥₹₽₩₺₴₫฿₪₱₦₡₸°"
_UNIT_AFTER = re.compile(r"[ -]?(?:[" + _SIGNS + r"٪×]|(?:" + "|".join(sorted(set(_UNITS), key=len, reverse=True))
                         + r")(?![^\W\d_])|元|円|원|บาท|ریال|ريال|تومان|درهم|جنيه|ש\"ח|रुपये|টাকা|点|點|件|人)")
_MONEY_BEFORE = re.compile(r"(?:[" + _SIGNS + r"]|(?<![a-z])(?:eur|usd|gbp|chf|inr|idr|rp|rs|rm|r\$|sek|nok|dkk|pln"
                           r"|czk|huf|zar|aed|sar|egp|brl|jpy|cny|krw|thb|vnd))\.? ?$")
_CLOCK_BEFORE = re.compile(r"(?<![a-z])(?:at|um|à|a las|alle|às|as|om|kl|kello|klo|jam|pukul|saat|luc|o|в|о) $")
_MASK_BEFORE = re.compile(r"(?:\*\*|x{2}|•|…|\.\.)[ -]?$")
_PHONE_BEFORE = re.compile(r"\+[\d ()-]{0,9}$|\(\d{1,5}\) ?$")
_DATE = re.compile(r"(?:19|20)\d\d([ -])(?:0?[1-9]|1[0-2])\1(?:0?[1-9]|[12]\d|3[01])"
                   r"|(?:0?[1-9]|[12]\d|3[01])([ -])(?:0?[1-9]|1[0-2])\2(?:19|20)\d\d|(?:19|20)\d\d[ -](?:19|20)\d\d")
_URL = re.compile(r"://|www\.|@[^@]*\.[a-z]|\.[a-z]{2,6}/")
# Letters and digits that are a word and not a code: a model, an ordinal, a measure, "covid-19".
_WORDLIKE = re.compile(r"[a-z]{4,}\d{1,4}|\d{1,3}[a-z]{2,}|\d+(?:st|nd|rd|th|er|e|k|m|x|h|s|d|g|p|v|w|a|am|pm|gb|mb)"
                       r"|[a-z]{1,2}\d{1,2}|x+\d+|(?:[a-z]+-)+\d{1,2}|\d{1,2}(?:-[a-z]+)+")

_MINUTES = re.compile(r"(?<!\d)\d{1,2} ?(?:min(?![^\W\d_])|minut|мин|хв|хвил|分[钟鐘間间]|분|นาที|دقيق|دقائق|دقیق|דק|मिनट"
                      r"|মিনিট|phut|menit|minit|λεπτ|perc(?![a-z])|percig|percen(?!t))")    # "valid 5 min": how long
# "the code for this step is N": what stands before the number says that it is the thing announced
_IS = re.compile(r"(?::|=|(?<![a-z])(?:is|ist|lautet|est|es|er|ar|on|je|este|to|adalah|ialah|la)|是|为|為|هو|است) ?$")
_CHUNK = re.compile(r"[0-9a-z]+")
_DIGIT = re.compile(r"\d")
_PRINTED = re.compile(r"[!-~]+")
_LONG = re.compile(r"(?:[ -]\d+)*")
_GLUED = re.compile(r"([a-z]{2,})\d{4,8}")                # "code482913": a word and a number without a space
# The fixed form for a code bound to a site, as Apple and Google read it: "@host #code", maybe " %host".
_BOUND = re.compile(r"(?:^|\n)[ \t]*@(?:[\w-]{1,63}\.){1,8}[\w-]{2,63} #([0-9A-Za-z-]{4,12})(?: %[\w.-]{1,253})?$")
_APP_MARK = re.compile(r"[A-Za-z0-9+/]{11}")               # Android's name for the app that a message is for
_ENDS = re.compile(r" ?(?:[.!](?=\s|$)|。|\n|$)")          # the sentence ends here
_NAMELIKE = re.compile(r"[A-Z][a-z]+-?\d+")                # "Windows11": a name with its number
_GOES_ON = re.compile(r"[_-]\w|\.\w")                       # a longer name, or a file

# Marks of a term, one bit each.
CODE, NUMBER, VERB, AIM, KEPT, ELSE, LABEL, OVER, CALL, TAIL, DONE, APP = (1 << i for i in range(12))

# Scripts whose words join their neighbours: Hebrew, Arabic and Thai, and from _HAN on kana, Chinese and Korean.
# Large ranges in a pattern are slow to compile, so the second group is cut off a word in the code.
_SHORT_RANGES = "\u0590-\u06ff\u0e00-\u0eff"
_HAN = "\u3040"
_WORD = re.compile(r"""[^\s\d.,:;!?()\[\]{}<>"«»“”„‘’'`~^|/\\+*=#_@&%$€£…。、，！？：；「」『』（）【】؟،।"""
                   + _SHORT_RANGES + "-]+")
_BETWEEN = re.compile(r"[ '’-]{1,2}")                   # what may stand between the words of one term
_BREAK = re.compile(r"[.!?;؟।](?=\s|$)|[。！？\n]")
_NOT_WORD = re.compile(r"[\W_]+")
# what may stand between "order" and its number: "order no. 4829"
_LABELLED = re.compile(r"[\s:#=.-]*(?:(?:is|no|nr|n°|n|num|number|nummer|numero|numer)\b\.?[\s:#=]*){0,2}")
_OF = re.compile(r"[ -]?|['’ ](?:de|del|dell|della|dello|dei|delle|di|da|do|du|des|d|for|to|of|al|alla|pour|para|per"
                 r"|za|fur|von|vom|zur|zum|voor|van|till|til|dla|для|на)['’ ]"
                 r"(?:(?:the|your|my|la|le|el|il|l|los|las|der|die|das|den|dem|de|het)['’ ]?)?")   # "code" for what
# "code for card N is M": the words after the code word, and what hands over the code.
_FOR = re.compile(r" (?:for|of|fur|voor|pour|para|per|de|del|della|dello|dell|des|du|di|da|do|till|til|dla|pro|za"
                  r"|untuk|для|за)(?![^\W\d_])")
_GIVEN = re.compile(r"(?::|=|(?<![a-z])(?:is|ist|lautet|est|es|e|er|ar|on|je|este|to|adalah|ialah)|是|为|為|هو|است) ?$")
_SAYS = re.compile(r" ?(?:(?:is|ist|est|es|er|ar|on|je|e|to|adalah|ialah)(?![a-z])|是|为|為|هو| - )")    # "N is your …"
_WITH = re.compile(r" ?(?:: ?|(?:with|using|mit|con|avec|com|med|met) )")    # "finish with N"
# "confirm with N": the number is what confirms. The word for "with" stands before it or, in some languages, behind.
_BY = re.compile(r"(?:(?<![^\W\d_])(?:with|using|mit|met|med|avec|con|com|amb|cu|με|с|със|с помощью|за допомогою"
                 r"|za pomoca|pomoci|pomocou|pomocu|dengan|bang)|باستخدام|با|עם|באמצעות|ด้วย) ?$")
_BY_JOINED = re.compile(r"用 ?$")
_BY_BEHIND = re.compile(r" ?(?:ile(?![^\W\d_])|से|\u09a6\u09bf\u09af\u09bc\u09c7|で|으?로)")
_CLOSES = re.compile(r" ?(?:$|[^\w ]|\w{1,3}(?![^\W\d_]))")        # no noun follows: "with 2000 friends"
# A "confirmation number" is a login's or a booking's: a word of booking in the sentence or the title decides.
_CONFIRMATION = re.compile(r"confirmation|bestatigungs|bevestigings|bekraft|bekræft|bekreft|vahvistus|potwierdz"
                           r"|potvrzovac|подтвержден|确认|確認|확인")
_OF_CONFIRMATION = re.compile(r" (?:de |di |da )?(?:(?:tu|su|votre|sua) )?(?:confirmation|confirmacion|confirmacao"
                              r"|conferma)")
_BOOKING = re.compile(r"booking|booked|reservation|buchung|reservier|boeking|reservering|reserva(?!d)|prenotazion"
                      r"|bokning|bestilling|rezerv|брон|broneering|varauk|varaus|foglal|κρατησ|予約|预订|預訂|预约|預約"
                      r"|예약|حجز|הזמנ|बुकिंग|การจอง|dat phong|dat cho|pemesanan|tempahan")
_UNSEEN = re.compile("[\u00ad\u061c\u180e\u200b\u200d-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\ufffd"
                     "\ufdf0-\ufdfb]")    # and the signs that NFKC writes out as whole phrases
_CONTROL = re.compile("[\x00-\x09\x0b-\x1f\x7f-\x9f]")
_DASH = re.compile("[\u2010-\u2015\u2212\ufe58\ufe63]|[·•‧∙・](?<=\\d.)(?=\\d)")
_PILE = re.compile("[\u0300-\u036f\u0591-\u05c7\u064b-\u065f\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff]{4,}")


_ACCENTS = re.compile("[\u0640\u064b-\u065f\u0670\u093c]")  # Arabic vowel marks, stretching line, Hindi dot


def _folding():
    """Latin and Greek letters without their accents, one character for one."""
    table = {ord(a): b for a, b in zip("łøđħıŧ", "lodhit")}
    table.update({ord("ё"): "е", ord("\u200c"): " "})
    for lo, hi in ((0xC0, 0x250), (0x370, 0x400), (0x1E00, 0x1F00)):
        for cp in range(lo, hi):
            parts = unicodedata.normalize("NFD", chr(cp))
            if len(parts) > 1:
                table[cp] = parts[0]
    return table


_FOLD = _folding()


def _fold(text):
    return text.lower().translate(_FOLD)


_TERM = re.compile(r"\|([^|\n]+)")                        # one term of a table


class _Terms:
    """All tables as dictionaries: whole words, stems, phrases, parts of compounds, and terms of joined scripts."""

    def __init__(self, *tables):
        self.words, self.stems, self.phrases, self.parts, joined = {}, {}, {}, {}, {}
        words, stems, parts = self.words, self.stems, self.parts
        for table, mark, weak in tables:
            for term in _TERM.findall(_fold(_ACCENTS.sub("", table))):
                bit = mark
                if term[0] == "~":
                    term, bit = term[1:], weak or mark
                stem = term[-1] == "*"
                if term[0] == "*":
                    into, term = parts, term.strip("*")
                elif stem:
                    into, term = stems, term[:-1]
                else:
                    into = words
                first = term[0]
                if first >= "\u0590" and (first <= "\u06ff" or "\u0e00" <= first <= "\u0eff" or first >= _HAN):
                    joined[term] = joined.get(term, 0) | bit
                elif " " in term:
                    head, *rest = term.split()
                    self.phrases.setdefault(head, []).append((rest, stem, bit))
                else:
                    into[term] = into.get(term, 0) | bit
        # Only the longest term at a place is read, so a term also says what its beginning says: 验证码 and 验证.
        self.joined, self.lengths = {}, {}
        for term, bit in joined.items():
            for n in range(1, len(term)):
                bit |= joined.get(term[:n], 0) & (VERB | AIM | KEPT)
            self.joined[term] = bit
            self.lengths.setdefault(term[0], set()).add(len(term))
        self.lengths = {c: sorted(n, reverse=True) for c, n in self.lengths.items()}
        self.stem_lengths = sorted({len(s) for s in self.stems})
        self.starts = re.compile("[" + "".join(map(re.escape, self.lengths)) + "]")
        self.part = re.compile("|".join(sorted(map(re.escape, self.parts), key=len, reverse=True)))

    def word(self, w):
        mark = self.words.get(w, 0)
        for n in self.stem_lengths:
            if n > len(w):
                break
            mark |= self.stems.get(w[:n], 0)
        return mark

    def compound(self, w):
        """The marks of one word, also as a compound: its code word, and what its first part says it is for."""
        mark = self.word(w)
        part = self.part.search(w)
        if part and not mark & (ELSE | LABEL):
            head = self.word(w[:part.start()]) if part.start() else 0
            mark |= self.parts[part[0]] | (head & (AIM | KEPT)) | (ELSE if head & (ELSE | LABEL) else 0)
        return mark


_TERMS = _Terms((_CODE, CODE, NUMBER), (_ENTER, VERB, 0), (_PURPOSE, AIM, 0), (_SECRECY, KEPT, 0),
                (_ELSE, ELSE, LABEL), (_PICKUP, ELSE, 0), (_PAST, OVER, 0), (_CALL, CALL, 0),
                (_TAIL, TAIL, 0), (_DONE, DONE, 0), (_APP, APP, 0))


def _spans(numbers, size):
    """The stretches of text whose words are read: around each candidate, in turn, WORDS characters at most."""
    spans, left = [], WORDS
    for s, e, *_ in numbers:
        a, b = max(0, s - AROUND), min(size, e + AROUND)
        if spans and a <= spans[-1][1]:
            a = spans[-1][1]
        b = min(b, a + left)
        if b <= a:
            continue
        left -= b - a
        if spans and a == spans[-1][1]:
            spans[-1][1] = b
        else:
            spans.append([a, b])
    return spans


def _hits(t, spans):
    """Every term in these stretches of the text, as (start, end, marks)."""
    found, known = [], {}
    tokens = []
    for a, b in spans:
        for m in _WORD.finditer(t, a, b):
            s, w = m.start(), m[0]
            if w[-1] >= _HAN:                            # "wi-fiコード": the Latin word ends where kana begins
                w = w[:next(k for k, c in enumerate(w) if c >= _HAN)]
            if w:
                tokens.append((s, s + len(w), w))
    for i, (s, e, w) in enumerate(tokens):
        mark = known.get(w)
        if mark is None:
            mark = known[w] = _TERMS.compound(w)
        if mark:
            found.append((s, e, mark))
        for rest, stem, bit in _TERMS.phrases.get(w, ()):
            end, j = e, i
            for k, want in enumerate(rest):
                j += 1
                if j >= len(tokens) or not _BETWEEN.fullmatch(t, end, tokens[j][0]):
                    break
                got = tokens[j][2]
                if got != want and not (stem and k == len(rest) - 1 and got.startswith(want)):
                    break
                end = tokens[j][1]
            else:
                found.append((s, end, bit))
    for a, b in spans:
        for m in _TERMS.starts.finditer(t, a, b):
            p = m.start()
            for n in _TERMS.lengths[m[0]]:
                mark = _TERMS.joined.get(t[p:p + n])
                if mark:
                    found.append((p, p + n, mark))
                    break
    return found


def _numbers(t, orig):
    """(start, end, value, shaped like a code) for each candidate whose form and place allow a code."""
    # runs of letters and digits; a word of letters only matters where a dash joins it to the next one
    chunks = [(a, b) for a, b in (m.span() for m in _CHUNK.finditer(t))
              if not t[a:b].isalpha() or t[b:b + 1] == "-" or t[a - 1:a] == "-"]
    links = [m.span() for m in _PRINTED.finditer(t) if _URL.search(m[0])] if _URL.search(t) else []
    i, looked, freed = 0, 0, -1
    while i < len(chunks) and looked < NUMBERS:
        s, e = chunks[i]
        i += 1
        word = t[s:e]
        if word.isalpha() and not (i < len(chunks) and t[e:chunks[i][0]] == "-"):
            continue
        looked += 1
        glued = _GLUED.fullmatch(word)
        if glued and _word_of(glued[1]):
            s += glued.end(1)
            word = t[s:e]
        elif word.isalpha() and len(word) > 1 and _word_of(word):
            freed = chunks[i][0]                        # "OTP-482913": what follows the dash stands for itself
            continue
        if word.isdigit():
            groups, value = [word], word
            while i < len(chunks) and len(value) <= 8:
                a, b = chunks[i]
                sep = t[e:a]
                if sep not in (" ", "-") or not t[a:b].isdigit() or _UNIT_AFTER.match(t, b) or t[b:b + 1] in (":", "/"):
                    break
                x, y = sorted((len(groups[-1]), b - a))
                if sep == " " and x != y and not (y <= 3 or 2 <= x and y <= 4):
                    break                               # "482913 2 ..." is not one number
                groups.append(t[a:b])
                value += t[a:b]
                e = b
                i += 1
            if len(value) > 8:                          # a longer number: all of it goes
                i = bisect.bisect_left(chunks, (_LONG.match(t, e).end(),))
                continue
            if len(value) < 4 or len(groups) > 1 and _DATE.fullmatch(t, s, e):
                continue
            if _linked(links, s) or _placed(t, s, e, value):
                continue
            sizes = [len(g) for g in groups]
            spelled = len(sizes) > 2 and max(sizes) <= 2 and min(sizes) == 1     # "8 4 1 3", "84 1 37"
            yield s, e, value, SPELLED if spelled else SHAPE if sizes in ([6], [3, 3], [2, 2, 2]) else 0
            continue
        tail = False                                    # "X7K2-PIN": the code word behind is not part of it
        if i < len(chunks) and t[e:chunks[i][0]] == "-":
            if len(word) == 1 and word.isalpha() or word == "fb":
                continue                                # "G-482913": the digits alone are the code
            for _ in range(2):
                if i < len(chunks) and t[e:chunks[i][0]] == "-":
                    a, b = chunks[i]
                    tail = t[a:b].isalpha() and _word_of(t[a:b])
                    if tail:
                        break
                    e = b
                    i += 1
        value, dashed = t[s:e].replace("-", ""), "-" in t[s:e]
        if not (4 <= len(value) <= 9 and any(c.isdigit() for c in value) and any(c.isalpha() for c in value)):
            continue
        if _WORDLIKE.fullmatch(t, s, e) or _NAMELIKE.fullmatch(orig, s, e):
            continue
        if t[s - 1:s] in ("#", "_", ".", "/", "-") and s != freed or not tail and _GOES_ON.match(t, e):
            continue
        if not _linked(links, s):
            yield s, e, value.upper(), SHAPE if dashed else 0


def _word_of(word):
    """True for a code word, or a noun for another kind of number."""
    return bool(_TERMS.compound(word) & (CODE | NUMBER | ELSE | LABEL))


def _linked(links, s):
    """True inside a web or mail address."""
    i = bisect.bisect_right(links, (s, len(links) and links[-1][1]))
    return bool(i) and s < links[i - 1][1]


def _placed(t, s, e, digits):
    """True when the place says that this is not a code: a part of a longer thing, a sum, a time, a phone number."""
    before, after = t[max(0, s - 14):s], t[e:e + 3]
    if re.search(r"\d[.,:/]$|\+ ?$|_$", before) or re.match(r"[.,:/]\d|_", after):
        return True
    if _MASK_BEFORE.search(before) or _PHONE_BEFORE.search(before) or _MONEY_BEFORE.search(before):
        return True
    if before.endswith("*") and t[e:e + 1] != "*" or _UNIT_AFTER.match(t, e):
        return True
    clock = len(digits) == 4 and digits[:2] < "24" and digits[2:] < "60"
    return clock and bool(_CLOCK_BEFORE.search(before))


class _Message:
    """The words of one message, and the points that they give to a candidate."""

    def __init__(self, t, spans, orig):
        self.t, self.orig = t, orig
        self.breaks = [m.start() for a, b in spans for m in _BREAK.finditer(t, a, b)]
        self.expires = any(_MINUTES.search(t, a, b) for a, b in spans)
        self.at = {bit: [] for bit in (VERB, AIM, KEPT, ELSE, LABEL, OVER, CALL, TAIL, DONE, APP)}
        codes, others = [], []
        for s, e, mark in _hits(t, spans):
            for bit, hits in self.at.items():
                if mark & bit:
                    hits.append((s, e))
            if mark & (CODE | NUMBER):
                codes.append((s, e, mark))
            if mark & (ELSE | LABEL | NUMBER):
                others.append((s, e, mark))
        for hits in self.at.values():
            hits.sort()
        self.codes, self.others = sorted(codes), sorted(others)
        self.said = {bit: {self.sentence(s) for s, _ in self.at[bit]} for bit in (VERB, ELSE, OVER)}

    def sentence(self, pos):
        return bisect.bisect_left(self.breaks, pos)

    def bounds(self, pos):
        """Where the sentence at this place begins and ends."""
        k = bisect.bisect_left(self.breaks, pos)
        return self.breaks[k - 1] + 1 if k else 0, self.breaks[k] if k < len(self.breaks) else len(self.t)

    def by(self, s, e):
        """"confirm with N": a verb of confirming in the sentence, and the number is what it is done with."""
        t, at = self.t, max(0, s - 16)
        if not (_BY.search(t, at, s) and _CLOSES.match(t, e) or _BY_JOINED.search(t, at, s) or _BY_BEHIND.match(t, e)):
            return False
        here = self.sentence(s)
        if any(x < s and self.sentence(x) == here for x, _ in self.at[CALL]):
            return False                                # "call us with N": a phone number
        if any(s - 2 <= b <= s and not mark & CODE for _, b, mark in self.codes):
            return False                                # "member number N"
        return any(self.sentence(x) == here for bit in (AIM, DONE) for x, _ in self.at[bit])

    def tan(self, s):
        """A bank's TAN, in capitals: amount, receiver and shortened words may stand between it and ": N"."""
        t = self.t
        return bool(_GIVEN.search(t, max(0, s - 8), s)) and any(
            mark & CODE and self.orig.endswith("TAN", a, b) and 0 < s - b <= 200 for a, b, mark in self.codes)

    def booking(self, a, b):
        """The code word at a to b is a "confirmation number" or "code", and a booking is spoken of."""
        t = self.t
        if not (_CONFIRMATION.search(t, max(0, a - 16), b) or _OF_CONFIRMATION.match(t, b)):
            return False
        return bool(_BOOKING.search(t, 0, max(0, t.find("\n"))) or _BOOKING.search(t, *self.bounds(a)))

    def near(self, bit, s, reach=8):
        """The end of each term of one idea that ends at most `reach` characters before this place."""
        hits = self.at[bit]
        for x, y in hits[bisect.bisect_left(hits, (s - reach - 40,)):bisect.bisect_left(hits, (s,))]:
            if y <= s and s - y <= reach:
                yield y

    def tie(self, s, e):
        """What the nearest code word gives, or takes when it names something else."""
        t, best = self.t, None
        here = self.sentence(s)
        lo, hi = bisect.bisect_left(self.codes, (s - 90,)), bisect.bisect_left(self.codes, (e + 61,))
        for a, b, mark in self.codes[lo:hi] or self.codes[max(0, lo - 1):lo + 1]:
            if b <= s:
                far, direct = s - b, 20
            elif a >= e:
                far, direct = a - e, 30
            else:
                continue
            if best and best[:2] == (TIE_DIRECT, True) and far >= -best[2]:
                continue                                # it cannot be better than what is found
            level = TIE_FAR
            if far <= 60:
                gap = t[b:s] if b <= s else t[e:a]
                if len(_NOT_WORD.sub("", gap)) <= direct and not _DIGIT.search(gap) and (
                        b <= s or not _BREAK.search(gap)):
                    level = TIE_DIRECT
                elif self.sentence(a) == here:
                    level = TIE_DIRECT if b <= s and _IS.search(t, max(0, s - 8), s) else TIE_NEAR
            rank = level, bool(mark & CODE), -far      # a code word goes before the word "number"
            if best is None or rank > best[:3]:
                best = *rank, a, b, mark
        if best is None:
            return 0
        level, _, _, a, b, mark = best
        weak, other = not mark & CODE, bool(mark & ELSE)
        first = bisect.bisect_left(self.others, (a - 16,))
        for x, y, more in self.others[first:bisect.bisect_left(self.others, (a + 1,))]:
            if y >= b and y - x > b - a:            # a longer term around it says what it really is
                other = other or bool(more & ELSE)      # "code postal", 条形码
                weak = weak or bool(more & NUMBER)      # 号码 is a number, not the code inside it
        if other or self.named_else(a, b, s, e) or self.booking(a, b):
            return OTHER if level == TIE_DIRECT else OTHER_NEAR
        if not weak:
            return level
        return level + (NUMBER_WORD if self.backed(a) else BARE_NUMBER)

    def backed(self, a):
        """A word for signing in or for secrecy stands right before this place: "login code", "verification number"."""
        return any(True for bit in (AIM, KEPT) for _ in self.near(bit, a, 2))

    def named_else(self, a, b, s, e):
        """A noun for something else stands against the code word, or follows the number: "codice sconto",
        "code 4829 for the locker"."""
        hits = self.at[ELSE]
        login = self.backed(a)
        for x, y in hits[bisect.bisect_left(hits, (a - 40,)):bisect.bisect_left(hits, (max(b, e) + 16,))]:
            if s <= x and y <= e:
                continue
            after = not login and x >= b and (_OF.fullmatch(self.t, b, x) or x >= e and _OF.fullmatch(self.t, e, x))
            if after or y <= a and a - y <= 2 and not self.t[y:a].strip(" :-"):
                return True
        return False

    def given(self, s):
        """For "code for card N is M", with this number as M: where the code word ends, else None."""
        t = self.t
        if not _GIVEN.search(t, max(0, s - 8), s):
            return None
        for _, b, mark in reversed(self.codes):
            if b >= s or not mark & CODE:
                continue
            if s - b > 80 or not _FOR.match(t, b) or not _DIGIT.search(t, b, s):
                return None
            return None if any(b <= x < s for x, _ in self.at[ELSE]) else b     # a locker's code is not one
        return None

    def told(self, s, e):
        """A code word says of exactly this word that it is the code: "code: x7kq2", "x7kq2 is your code"."""
        t = self.t
        for a, b, mark in self.codes:
            if not mark & CODE:
                continue
            if b <= s <= b + 40:
                gap = t[b:s].rstrip(" \n[(【「\"'*")
                if not gap.strip(" :=#-】」") or _IS.search(gap):
                    return True
            elif e <= a <= e + 40 and _SAYS.match(t, e):
                return True
        return False

    def finishes(self, s, e):
        """"N unlocks your account": the number opens its sentence, and the verb follows it."""
        hits = self.at[DONE]
        i = bisect.bisect_left(hits, (e,))
        if i == len(hits) or hits[i][0] - e > 6:
            return False
        start = self.t.rfind("\n", 0, s) + 1
        k = bisect.bisect_left(self.breaks, s)
        if k:
            start = max(start, self.breaks[k - 1] + 1)
        return not self.t[start:s].strip(" <#>\"'*[]【】")

    def points(self, s, e, value, shaped, given):
        here = self.sentence(s)
        tan = self.tan(s)
        total = TIE_DIRECT if given or tan else self.tie(s, e)
        year = len(value) == 4 and value[:2] in ("19", "20") and value.isdigit()
        if 0 <= total < TIE_DIRECT and not year and self.by(s, e):
            total = TIE_DIRECT
        if any(_LABELLED.fullmatch(self.t, y, s) for bit in (ELSE, LABEL) for y in self.near(bit, s, 16)):
            total += OTHER
        elif self.at[ELSE] and not tan:
            total += OTHER_NEAR if here in self.said[ELSE] else OTHER_FAR
            total += 0 if self.at[AIM] or self.at[KEPT] or self.expires else UNBACKED
        done = any(_WITH.fullmatch(self.t, y, s) for y in self.near(DONE, s, 7))
        if done or self.said[VERB] & {here - 1, here, here + 1}:
            total += ENTER + (AT_ONCE if done or any(True for _ in self.near(VERB, s, 2)) else 0)
        total += FINISHES if self.finishes(s, e) else 0
        copied = here in self.said[VERB] and any(e <= x <= e + 6 for x, _ in self.at[APP])
        total += PURPOSE if self.at[AIM] or copied else 0
        colon = self.t[max(0, s - 3):s].rstrip().endswith(":")
        if colon and any(self.sentence(y) == here for y in self.near(AIM, s, 40)):
            total += HEADING
        a, b = self.bounds(s)
        total += PERCENT if self.t.find("%", a, b) >= 0 or self.t.find("٪", a, b) >= 0 else 0
        total += SECRECY if self.at[KEPT] or self.expires else 0
        if here in self.said[OVER]:
            total += PAST
        total += shaped
        line = self.t.rfind("\n", 0, s) + 1
        head = self.t[line:s].rstrip()
        total += ALONE if line and (not head or head.endswith(":")) and _ENDS.match(self.t, e) else 0
        total += YEAR if year else 0
        return total

    def excluded(self, s, e):
        """A number right behind "call" or "hotline" is a phone number; one beside "ending in" is a card's end."""
        if any(_LABELLED.fullmatch(self.t, y, s) for y in self.near(TAIL, s, 16)):
            return True
        if any(self.t[y:s] == " " for y in self.near(CALL, s)):
            return True
        hits = self.at[TAIL]
        i = bisect.bisect_left(hits, (e,))
        return i < len(hits) and hits[i][0] - e <= 4


def _clean(text):
    """NFKC, no characters that cannot be seen, ASCII digits and dashes, a space where a control stood."""
    text = text[:LIMIT].replace("\uff0c", ", ")           # NFKC would leave no space: "824967,3 minutes"
    if text.isascii():                                  # most messages: nothing else to do
        return _CONTROL.sub(" ", text)
    text = unicodedata.normalize("NFKC", _PILE.sub("", _UNSEEN.sub("", text)))[:LIMIT]
    text = _CONTROL.sub(" ", _ACCENTS.sub("", text))
    digits = [c for c in set(text) if c > "9" and c.isdecimal()]
    if digits:
        text = text.translate({ord(c): str(unicodedata.decimal(c)) for c in digits})
    return _DASH.sub("-", text)


def _bound(text):
    """The code of a last line "@host #code", or None. The end is read, however long the text is."""
    end = text.rstrip()
    found = _BOUND.search(_clean(end[-300:]).rstrip())
    if not found or len(end) > 300 and not found.start():
        return None
    code = found[1].replace("-", "")
    return code.upper() if len(code) >= 4 and _DIGIT.search(code) else None


def _app_mark(orig, marked):
    """The message without Android's app mark, and the points that the form gives to its numbers."""
    end = orig.rstrip()
    cut = max(end.rfind(" "), end.rfind("\n"))
    last = end[cut + 1:]
    if _APP_MARK.fullmatch(last):
        mixed = last != last.lower() and last != last.upper() and any(c in "0123456789+/" for c in last)
        if marked or mixed and end[cut:cut + 1] == "\n":
            return end[:max(cut, 0)], APP_MARKED if marked else APP_SIGNED
    return orig, APP_MARKED if marked else 0


def find(title, text=""):
    """The login code in the message, without separators (letters upper case), or None."""
    body = text if text.strip() else title
    bound = _bound(body)
    if bound:                                           # the last line holds, unless the rest says otherwise
        rest = body.rstrip().rpartition("\n")[0]
        said = _said(title, rest) if body is text else _said(rest, "")
        return bound if said <= {bound} else None
    said = _said(title, text)
    return said.pop() if len(said) == 1 else None      # two numbers that could both be it: none


def _said(title, text):
    """The codes that the words give: the best one, and any other that it does not lead by LEAD."""
    orig = _clean(f"{title[:LIMIT]}\n{text[:LIMIT]}")
    orig, sign = _app_mark(orig, text.lstrip().startswith("<#>") or title.lstrip().startswith("<#>"))
    if not _DIGIT.search(orig):
        return set()                                    # no number: most messages
    orig = orig.replace("İ", "I")                       # lower() makes two characters of it
    t = _fold(orig)
    numbers = []
    for found in _numbers(t, orig):
        numbers.append(found)
        if len(numbers) == CANDIDATES:
            break
    if not numbers:
        return set()
    spans = _spans(numbers, len(t))
    numbers = [n for n in numbers if any(a <= n[0] and n[1] <= b for a, b in spans)]
    message = _Message(t, spans, orig)
    numbers = [n for n in numbers if not message.excluded(n[0], n[1])]
    # A name such as "web3go" mixes digits and small letters: that is a code only where the words say so.
    small = {n for n in numbers if not n[2].isdigit() and orig[n[0]:n[1]] != orig[n[0]:n[1]].upper()}
    numbers = [n for n in numbers if n not in small or message.told(n[0], n[1])]
    given = {n: message.given(n[0]) for n in numbers}
    for n, b in list(given.items()):
        if b is not None:                               # the account or card named between gives way
            numbers = [m for m in numbers if not b <= m[0] < n[0]]
    only = ONLY if len({n[2] for n in numbers}) == 1 else 0
    said = []
    for n in numbers:
        points = message.points(*n, given[n] is not None) + only + sign
        if points >= THRESHOLD:
            said.append((n not in small, points, n[2]))     # a plain number goes before such a name
    if not said:
        return set()
    plain, top, _ = max(said)
    return {value for kind, points, value in said if kind == plain and points > top - LEAD}
