// Демо-статьи блога. Блок: строка = абзац, "## " = подзаголовок.
type Tri = { ru: string; uz: string; en: string };

export interface Post {
  slug: string;
  date: string;
  minutes: number;
  category: Tri;
  cover: string;
  title: Tri;
  excerpt: Tri;
  body: { ru: string[]; uz: string[]; en: string[] };
}

export const POSTS: Post[] = [
  {
    slug: "kak-rabotaet-detektor-ii",
    category: { ru: "ИИ-детектор", uz: "SI detektori", en: "AI detector" },
    cover: "34%",
    date: "2026-12-02",
    minutes: 5,
    title: {
      ru: "Как работает детектор ИИ и почему он не обещает 100%",
      uz: "SI detektori qanday ishlaydi va nega 100% vaʼda qilmaydi",
      en: "How the AI detector works, and why it never promises 100%",
    },
    excerpt: {
      ru: "Детектор оценивает вероятность, а не выносит приговор. Разбираем, что стоит за процентом в отчёте.",
      uz: "Detektor hukm chiqarmaydi, ehtimolni baholaydi. Hisobotdagi foiz ortida nima turganini koʻrib chiqamiz.",
      en: "A detector estimates probability; it doesn’t deliver a verdict. Here’s what the percentage in a report means.",
    },
    body: {
      ru: [
        "Детектор Markly обучен на тысячах работ на узбекском и русском языках: часть написана людьми, часть — языковыми моделями. Модель смотрит на каждое предложение и оценивает, насколько оно похоже на сгенерированный текст.",
        "## Что значит процент",
        "Процент ИИ — это доля слов в абзацах, где модель увидела устойчивые признаки генерации. 30% не значит, что «30% списано у ChatGPT». Это значит, что в трети текста признаки сильнее порога, который мы откалибровали на контрольной выборке.",
        "## Почему не бывает 100% точности",
        "Человек может писать ровным «машинным» стилем, а сгенерированный текст можно переписать. Поэтому любой детектор иногда ошибается в обе стороны. Мы подбираем порог так, чтобы ложных срабатываний на человеческих текстах было как можно меньше, и публикуем это честно.",
        "## Как пользоваться результатом",
        "Используйте отчёт как повод для разговора, а не как доказательство. Посмотрите, какие разделы отмечены, сравните со стилем прошлых работ автора, задайте вопросы по содержанию.",
      ],
      uz: [
        "Markly detektori oʻzbek va rus tillaridagi minglab ishlarda oʻqitilgan: ularning bir qismini odamlar, bir qismini til modellari yozgan. Model har bir gapni koʻrib chiqib, uning generatsiya qilingan matnga qanchalik oʻxshashini baholaydi.",
        "## Foiz nimani anglatadi",
        "SI foizi — model generatsiyaning barqaror belgilarini koʻrgan xatboshilardagi soʻzlar ulushi. 30% «30% ChatGPT’dan koʻchirilgan» degani emas. Bu matnning uchdan bir qismida belgilar biz nazorat toʻplamida sozlagan chegaradan kuchliroq ekanini bildiradi.",
        "## Nega 100% aniqlik boʻlmaydi",
        "Inson ham tekis «mashina» uslubida yozishi mumkin, generatsiya qilingan matnni esa qayta yozish mumkin. Shuning uchun har qanday detektor baʼzan ikki tomonga ham xato qiladi. Biz chegarani inson matnlarida yolgʻon signallar iloji boricha kam boʻladigan qilib tanlaymiz va buni ochiq aytamiz.",
        "## Natijadan qanday foydalanish kerak",
        "Hisobotni isbot sifatida emas, suhbat uchun sabab sifatida ishlating. Qaysi boʻlimlar belgilanganini koʻring, muallifning oldingi ishlari uslubi bilan solishtiring, mazmun boʻyicha savollar bering.",
      ],
      en: [
        "The Markly detector was trained on thousands of Uzbek and Russian papers, some written by people and some by language models. It looks at every sentence and estimates how closely it resembles generated text.",
        "## What the percentage means",
        "The AI percentage is the share of words in paragraphs where the model found consistent signs of generation. 30% doesn’t mean “30% was copied from ChatGPT”. It means that in a third of the text the signals are stronger than the threshold we calibrated on a held-out set.",
        "## Why 100% accuracy doesn’t exist",
        "People sometimes write in a flat, machine-like style, and generated text can be rewritten. So every detector is sometimes wrong in both directions. We set the threshold to keep false alarms on human writing as low as possible, and we say so openly.",
        "## How to use the result",
        "Treat the report as a reason to talk, not as proof. Look at which sections are marked, compare them with the author’s earlier work, and ask questions about the content.",
      ],
    },
  },
  {
    slug: "antiplagiat-dlya-uzbekskogo",
    category: { ru: "Антиплагиат", uz: "Antiplagiat", en: "Plagiarism" },
    cover: "Oʻ Ў",
    date: "2026-11-25",
    minutes: 4,
    title: {
      ru: "Антиплагиат для узбекского языка: латиница, кириллица и перевод",
      uz: "Oʻzbek tili uchun antiplagiat: lotin, kirill va tarjima",
      en: "Plagiarism checks for Uzbek: Latin, Cyrillic and translation",
    },
    excerpt: {
      ru: "Почему обычные системы пропускают узбекские тексты и что мы делаем иначе.",
      uz: "Nega oddiy tizimlar oʻzbek matnlarini oʻtkazib yuboradi va biz nimani boshqacha qilamiz.",
      en: "Why general-purpose tools miss Uzbek texts, and what we do differently.",
    },
    body: {
      ru: [
        "Узбекский текст можно написать латиницей или кириллицей, а апостроф в «oʻ» и «gʻ» набирают пятью разными символами. Для обычной системы это разные слова, и совпадение теряется.",
        "## Нормализация",
        "Перед сравнением Markly приводит текст к единому виду: выравнивает апострофы, убирает невидимые символы и подмену букв. Поэтому работа, переписанная из кириллицы в латиницу, всё равно находит свой источник.",
        "## Межъязыковые совпадения",
        "Частый приём — перевести русскую статью на узбекский. Семантический поиск сравнивает смысл, а не буквы, и показывает такие фрагменты отдельно.",
        "## Источники",
        "Мы сверяем работу с интернетом, научными публикациями и собственным индексом узбекских сайтов, который постоянно пополняется.",
      ],
      uz: [
        "Oʻzbekcha matnni lotin yoki kirill alifbosida yozish mumkin, «oʻ» va «gʻ» dagi apostrof esa beshta turli belgi bilan teriladi. Oddiy tizim uchun bular turli soʻzlar, va moslik yoʻqoladi.",
        "## Normallashtirish",
        "Solishtirishdan oldin Markly matnni yagona koʻrinishga keltiradi: apostroflarni tekislaydi, koʻrinmas belgilar va harf almashtirishni olib tashlaydi. Shuning uchun kirilldan lotinga koʻchirilgan ish ham oʻz manbasini topadi.",
        "## Tillararo mosliklar",
        "Koʻp uchraydigan usul — rus tilidagi maqolani oʻzbekchaga tarjima qilish. Semantik qidiruv harflarni emas, maʼnoni solishtiradi va bunday boʻlaklarni alohida koʻrsatadi.",
        "## Manbalar",
        "Biz ishni internet, ilmiy nashrlar va doimiy toʻldirilib boriladigan oʻzbek saytlarining oʻz indeksimiz bilan solishtiramiz.",
      ],
      en: [
        "Uzbek can be written in Latin or Cyrillic, and the apostrophe in “oʻ” and “gʻ” is typed with five different characters. To a typical system these are different words, so the match is lost.",
        "## Normalisation",
        "Before comparing, Markly brings the text to a single form: it unifies apostrophes and removes invisible characters and swapped letters. So a paper converted from Cyrillic to Latin still finds its source.",
        "## Cross-language matches",
        "A common trick is to translate a Russian article into Uzbek. Semantic search compares meaning rather than letters and shows these passages separately.",
        "## Sources",
        "We compare the paper with the web, academic publications and our own, constantly growing index of Uzbek websites.",
      ],
    },
  },
  {
    slug: "proverka-rabot-za-10-minut",
    category: { ru: "Преподавателям", uz: "Oʻqituvchilarga", en: "For teachers" },
    cover: "10:00",
    date: "2026-11-18",
    minutes: 3,
    title: {
      ru: "Как преподавателю проверить группу работ за 10 минут",
      uz: "Oʻqituvchi bir guruh ishlarini 10 daqiqada qanday tekshiradi",
      en: "How a teacher can check a whole group’s papers in 10 minutes",
    },
    excerpt: {
      ru: "Пошагово: загрузка, очередь, чтение отчёта и разговор со студентом.",
      uz: "Bosqichma-bosqich: yuklash, navbat, hisobotni oʻqish va talaba bilan suhbat.",
      en: "Step by step: uploading, the queue, reading the report and talking to the student.",
    },
    body: {
      ru: [
        "Подтвердите статус преподавателя — через почту вуза это занимает минуту. После этого доступно 10 полных проверок в неделю бесплатно.",
        "## Загрузите работы",
        "Добавьте файлы DOCX или PDF и укажите студента и группу. Проверки встают в очередь, в списке видно место и примерное время готовности.",
        "## Читайте отчёт сверху вниз",
        "Сначала — общий процент совпадений и ИИ, затем источники и подсвеченные фрагменты. Цитаты и список литературы по умолчанию исключены.",
        "## Сохраняйте в базу только с согласия",
        "По умолчанию работы не попадают в базу сравнения. Включайте это, только если студент и вуз согласны.",
      ],
      uz: [
        "Oʻqituvchi maqomini tasdiqlang — OTM pochtasi orqali bu bir daqiqa oladi. Shundan soʻng haftasiga 10 ta toʻliq tekshiruv bepul.",
        "## Ishlarni yuklang",
        "DOCX yoki PDF fayllarni qoʻshing, talaba va guruhni koʻrsating. Tekshiruvlar navbatga turadi, roʻyxatda oʻrin va taxminiy tayyor boʻlish vaqti koʻrinadi.",
        "## Hisobotni yuqoridan pastga oʻqing",
        "Avval — umumiy moslik va SI foizi, keyin manbalar va belgilangan boʻlaklar. Iqtiboslar va adabiyotlar roʻyxati odatda hisobga olinmaydi.",
        "## Bazaga faqat rozilik bilan saqlang",
        "Odatda ishlar solishtirish bazasiga tushmaydi. Buni faqat talaba va OTM rozi boʻlsa yoqing.",
      ],
      en: [
        "Confirm your teacher status; with a university email it takes a minute. After that you get 10 full checks a week for free.",
        "## Upload the papers",
        "Add DOCX or PDF files and fill in the student and group. Checks join a queue, and the list shows each one’s position and estimated time.",
        "## Read the report top to bottom",
        "First the overall match and AI percentages, then the sources and highlighted passages. Quotes and the bibliography are excluded by default.",
        "## Add papers to the database only with consent",
        "By default, papers aren’t added to the comparison database. Turn that on only if the student and the institution agree.",
      ],
    },
  },
];

export function findPost(slug: string) {
  return POSTS.find((p) => p.slug === slug) ?? null;
}
