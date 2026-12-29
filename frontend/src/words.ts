/** Слово по числу: на 1, кроме 11, — `one`; на 2–4, кроме 12–14, — `few`; прочие — `many`. */
function byNumber(count: number, one: string, few: string, many: string): string {
  const last = count % 10;
  const tens = count % 100;
  if (last === 1 && tens !== 11) return one;
  if (last >= 2 && last <= 4 && (tens < 12 || tens > 14)) return few;
  return many;
}

/** Строки экрана — в одном месте. */
export const words = {
  stub: {
    fact: 'Сейчас здесь проверка сборки, связь с сервером и образцы вида',
  },
  // Блок «Связь с сервером» (F31–F36): тексты сбоев — слова клиента `api` как есть.
  connection: {
    title: 'Связь с сервером',
    asking: 'Спрашиваем сервер…',
    ok: 'Сервер отвечает',
    retry: 'Спросить ещё раз',
  },
  // Ворота сеанса (Ч1.10а): вход, причина на нём и ожидание «кто я»; причина и «Повторить» — строки
  // спеки.
  session: {
    title: 'Вход',
    checking: 'Проверяем вход…',
    retry: 'Повторить',
    reasons: { ended: 'Сеанс закончился — войдите снова' },
  },
  // Форма входа (Ч1.10а): подписи, подсказки пустых полей, срок 429 обратным счётом, строка под
  // формой и страница «сменить пароль»; срок, строка и страница — строки спеки.
  login: {
    email: 'Почта',
    password: 'Пароль',
    submit: 'Войти',
    emptyEmail: 'Введите почту',
    emptyPassword: 'Введите пароль',
    retryIn: (seconds: number) => `Повторить можно через ${seconds} с`,
    help: 'Учётку заводит Админ. Забыли пароль — попросите Админа его сбросить',
    changePassword: 'Сначала смените временный пароль',
  },
  // Выбор схемы (F20): положения — как в образце владельца.
  scheme: {
    label: 'Схема',
    light: 'Светлая',
    dark: 'Тёмная',
    auto: 'Как в системе',
  },
  // Образцы вида на заглушке (F20): текст, ссылка, карточка, таблица, статусы. Данные выдуманы.
  samples: {
    title: 'Образцы вида',
    text: 'Основной текст — цвет и шрифт темы',
    muted: 'Приглушённый текст — подписи и пояснения',
    link: 'Ссылка к таблице ниже',
    columns: ['Страница', 'Оценка', 'Статус'],
    rows: [
      { page: 'Главная', score: 86, tone: 'ok' },
      { page: 'Блог', score: 57, tone: 'warn' },
      { page: 'Контакты', score: 38, tone: 'crit' },
    ],
    status: { ok: 'ОК', warn: 'Внимание', crit: 'Ошибка' },
    // Кнопки трёх видов (Ч1.4г, F46): главная — только явно, обычная — по умолчанию.
    buttons: { primary: 'Главная кнопка', plain: 'Обычная кнопка', link: 'Кнопка-ссылка' },
  },
  // Клиент API (F21–F29, F48): что случилось и что делать — словами, без кода ошибки и её имени.
  api: {
    path: 'Запрос не к API сервиса: путь — только от /api/',
    proxyPassword: 'Нужен пароль сервера — обновите страницу и введите его',
    noResponse: 'Ответа нет: связь оборвалась или запрос не ушёл — проверьте сеть и повторите',
    notService:
      'Ответил не сервис: вместо данных пришло другое — проверьте, что адрес /api ведёт к сервису',
    redirect: 'Сервер перенаправил запрос — такого ответа экран не ждёт, сообщите администратору',
    timeout: (seconds: number) => `Сервер не ответил за ${seconds} с — повторите позже`,
    tooLarge: (code: number) => `Запрос больше, чем принимает сервер (ответ ${code})`,
    tooMany: (code: number) =>
      `Слишком много запросов (ответ ${code}) — подождите минуту и повторите`,
    down: (code: number) =>
      `Сервер недоступен (ответ ${code}): идёт выкатка или он перезапускается — повторите через минуту`,
    failed: (code: number) => `Сервер не справился (ответ ${code}) — повторите позже`,
    unexpected: (code: number) =>
      `Сервер ответил ${code}: такого ответа экран не ждёт — сообщите администратору`,
  },
  xls: {
    forbidden: 'Нет доступа к книге — проверьте, под какой учётной записью вы вошли',
    missing: 'Книга недоступна — обновите карточку аудита',
    conflict: 'Состояние книги изменилось — обновите карточку аудита',
    limited: 'Слишком много запросов — повторите скачивание, когда кнопка станет доступна',
    interrupted: 'Скачивание прервалось — проверьте связь и повторите',
    timeout: 'Книга не скачалась за 30 секунд — повторите позже',
    invalid: 'Сервер не вернул книгу XLSX с допустимым именем — обновите карточку аудита',
  },
  // Экран «Аудиты» (Ч3.12а): заголовок, колонки, слова статусов и режимов, строки ячейки «Статус»,
  // пустой вид и повтор запроса. Слова статусов — те же, что у сервера, с прописной. Карточка
  // (Ч3.12б2) — блок `card`: подписи и значения строк, роли, длительность и пустые списки.
  audits: {
    title: 'Аудиты',
    columns: {
      id: '№',
      site: 'Сайт',
      mode: 'Режим',
      status: 'Статус',
      ready: 'Готов к',
      created: 'Создан',
      duration: 'Длительность',
      finished: 'Закончен',
      actions: 'Действия',
    },
    statuses: {
      queued: 'В очереди',
      running: 'В работе',
      paused: 'На паузе',
      review: 'Ждёт подтверждения',
      done: 'Готов',
      cancelled: 'Отменён',
      failed: 'Остановлен сбоем',
    },
    modes: { urgent: 'Срочный', economy: 'Экономный' },
    empty: 'Сейчас ничего не идёт и не ждёт',
    emptyFinished: 'Завершённых аудитов пока нет',
    views: { current: 'Текущие', finished: 'Завершённые' },
    back: 'Назад',
    next: 'Дальше',
    shown: (from: number, to: number, total: number) => `Показаны ${from}–${to} из ${total}`,
    inWork: (count: number) => `В работе ${count}`,
    ofLimit: (limit: number) => `из ${limit}`,
    countsSeparator: ' · ',
    stale: (said: string, clock: string) =>
      `Не обновилось: ${said} — последнее обновление в ${clock}`,
    retry: 'Повторить запрос',
    late: (moment: string) => `${moment} — задерживается`,
    place: (place: number) => `${place}-й в очереди`,
    byLimit: 'по лимиту расходов',
    afterHang: 'Вернулся после зависания',
    progress: (id: number) => `Ход аудита № ${id}`,
    percent: (progress: number) => `${progress} %`,
    hours: 'ч',
    minutes: 'мин',
    underMinute: 'меньше минуты',
    open: 'Открыть',
    card: {
      back: 'К аудитам',
      score: (score: number) => `Оценка: ${score}`,
      noScore: 'Оценки нет',
      checked: (checked: number, total: number) => `Проверено ${checked} из ${total}`,
      book: {
        none: 'Книги нет',
        building: 'Книга собирается',
        withheld: 'Книга недоступна для скачивания',
      },
      download: 'Скачать книгу',
      saveFailed: 'Не удалось сохранить книгу — повторите скачивание',
      title: (id: number) => `Аудит № ${id}`,
      titleOf: (id: number, domain: string) => `Аудит № ${id} · ${domain}`,
      pair: (label: string, value: string) => `${label}: ${value}`,
      started: 'Взят в работу',
      elapsed: 'Прошло в работе',
      timing: (label: string, fact: string, forecast: string) =>
        `${label}: ${fact}; прогноз: ${forecast}`,
      deviation: (line: string, deviation: string) => `${line} (${deviation})`,
      languageCountry: 'Язык и страна',
      both: (language: string, country: string) => `${language}, ${country}`,
      set: 'Набор',
      setValue: (name: string, version: number) => `${name}, версия ${version}`,
      pageLimit: 'Предел страниц',
      pages: 'Приоритетные страницы',
      queries: 'Запросы',
      noQueries: 'не заданы — возьмутся из шаблонов настроек',
      competitors: 'Конкуренты',
      noCompetitors: 'не заданы — возьмутся из ответов платформ',
      ignoreRobots: 'Без robots.txt',
      sitemap: 'Карта сайта отправлена в Search Console',
      video: 'Видео в индексе Search Console',
      bots: 'ИИ-боты по логам',
      botsValue: { served: 'получают страницы', blocked: 'получают отказ' },
      notMarked: 'не отмечено — проверка даст «нет данных»',
      yes: 'да',
      no: 'нет',
      launchedBy: 'Запустил',
      roles: { user: 'Юзер', manager: 'Руководитель', admin: 'Админ' },
      withEmail: (role: string, email: string) => `${role}, ${email}`,
    },
  },
  // Форма создания аудита (Ч3.11б): подписи полей, строки пустой формы, счётчики, исходы запуска.
  // Строки «Договора экрана» спеки — дословно; подписи отметок и списков — те же, что у карточки.
  create: {
    open: 'Создать аудит',
    title: 'Новый аудит',
    domain: 'Домен',
    pair: 'Страна и язык',
    set: 'Набор проверок',
    pageLimit: 'Предел страниц',
    ignoreRobots: 'без robots.txt',
    crawlLine: (limit: number) =>
      `Предел — ${limit} ${byNumber(limit, 'страница', 'страницы', 'страниц')}, robots.txt соблюдается`,
    noSet: 'Выберите набор проверок',
    noSets:
      'Нет наборов с действующей версией — набор публикует Руководитель или Админ в разделе наборов',
    noLocales: 'Список стран и языков пуст — его задаёт Админ в настройках',
    badLocales: 'Список стран и языков в настройках не читается — его поправит Админ',
    counts: {
      pages: (count: number, most: number) => `страниц ${count} из ${most}`,
      queries: (count: number, most: number) => `запросов ${count} из ${most}`,
      competitors: (count: number, most: number) => `конкурентов ${count} из ${most}`,
    },
    over: (line: string) => `${line} — больше предела`,
    notMarked: 'не отмечено',
    launch: 'Запустить',
    clear: 'Очистить форму',
    unknown: 'Неизвестно, создан ли аудит',
    created: (id: number) => `Аудит № ${id} создан`,
    openAudit: (id: number) => `Открыть аудит № ${id}`,
  },
  // Справочник проверок (A1650, A1654): слова способа — у экрана, договор шлёт код; что не так со
  // значением — под полем, до отправки.
  reference: {
    method: {
      rules: 'Правила',
      rules_model: 'Правила и ИИ',
      model: 'ИИ',
      platforms: 'Ответы ИИ-платформ',
      external: 'Внешние данные',
    } as Record<string, string>,
    form: 'Нужно число: цифры и точка или запятая, без знака и пробелов',
    tooFine: 'Не больше 6 знаков после запятой и 15 значащих цифр',
    noShare: 'У проверки по сайту доли нет',
    shareRange: 'Доля — больше 0 и не больше 100',
    noParam: 'Такого порога у проверки нет — обновите страницу',
    outside: (min: string, max: string, unit: string) =>
      `Вне пределов: от ${min} до ${max} ${unit}`.trimEnd(),

    // Экран (A1650–A1661): заголовок, редакция, колонки, карточка, правка и отказы записи.
    title: 'Справочник проверок',
    asking: 'Спрашиваем справочник…',
    notLoaded: 'Справочник не загружен — его загружает инженер',
    revision: (number: number) => `Редакция ${number}`,
    fromFile: (date: string) => `из файла от ${date}`,
    fromEdit: (stamp: string) => `правка от ${stamp}`,
    columns: [
      'Код',
      'Блок',
      'Проверка',
      'Способ',
      'Охват',
      'Важность',
      'Область',
      'Доля',
      'Пороги',
    ],
    share: (value: string) => `${value} %`,
    threshold: (name: string, value: string, unit: string, min: string, max: string) =>
      `${name}: ${`${value} ${unit}`.trimEnd()} (${min}–${max})`,
    card: {
      norm: 'Норма',
      error: 'Ошибка',
      recommendation: 'Рекомендация',
      close: 'Закрыть',
      label: (code: string) => `Карточка проверки ${code}`,
    },
    edit: 'Изменить',
    check: 'Проверить изменения',
    save: 'Сохранить',
    cancel: 'Отменить',
    back: 'Вернуться к правке',
    refresh: 'Обновить',
    retry: 'Повторить',
    preview: 'Что изменится — ещё не сохранено',
    saved: (number: number) => `Сохранено: редакция ${number}`,
  },
  // Сбой перечитывания при показанных данных — общий у справочника и наборов.
  read: {
    stale: (said: string, clock: string) =>
      `Не обновилось: ${said} — последнее обновление в ${clock}`,
    retry: 'Повторить запрос',
  },
  // Отказ шага записи (A1656, A1657) — общий у справочника и наборов.
  write: {
    notSaved: 'Правки не сохранены',
    mayHavePassed: 'Запись могла пройти — обновите страницу',
    againIn: (minutes: number) => `Можно снова через ${minutes} мин`,
  },
  // Сборка набора (A1685, A1686): слово блока AI-видимости и что не так с именем, описанием и
  // составом — под полем, до отправки.
  sets: {
    aiBlock: { whole: 'целиком', part: 'частично', absent: 'нет в наборе' },
    nameControl: 'В имени не должно быть управляющих знаков и переводов строки',
    nameLength: 'Имя — от 1 до 200 знаков',
    descriptionControl: 'В описании не должно быть управляющих знаков, кроме перевода строки',
    descriptionLength: 'Описание — не длиннее 1000 знаков',
    noCodes: 'Отметьте хотя бы одну проверку или метрику',
    tooManyCodes: 'Не больше 300 отметок в наборе',

    // Экран (A1680–A1694): список, карточка, сборка, шаги и подтверждения.
    title: 'Наборы проверок',
    asking: 'Спрашиваем наборы…',
    retry: 'Повторить',
    refresh: 'Обновить',
    columns: ['Набор', 'Состояние', 'Активная версия'],
    status: {
      draft: 'черновик',
      active: 'активен',
      archived: 'в архиве',
      activeWithDraft: (number: number) => `активен, есть черновик ${number}`,
    },
    total: (count: number) => `Всего наборов: ${count}`,
    more: 'Показать ещё',
    emptyCan: 'Своих наборов нет — соберите первый или скопируйте «Все проверки»',
    emptyCannot: 'Своих наборов нет — их собирают Руководитель или Админ',
    notLoaded: 'Справочник не загружен — его загружает инженер',
    afterLoad: 'Наборы соберутся после загрузки',
    gone: 'Набора уже нет — список обновлён',
    goneLate: 'Набора уже нет',
    setNumber: (id: number) => `№ ${id}`,
    lateOutcome: (name: string, line: string) => `Набор «${name}» — ${line}`,
    unchanged: 'Без изменений',
    back: 'К списку наборов',
    version: (number: number) => `Версия ${number}`,
    versionStatus: { active: 'активная', draft: 'черновик', archived: 'в архиве' },
    published: (date: string) => `опубликована ${date}`,
    archivedAt: (date: string) => `в архиве с ${date}`,
    models: { base: 'базовый', lite: 'с экономией' },
    modelsLabel: 'Вариант моделей',
    modelsHint:
      'С экономией — младшие модели платформ: дешевле, для быстрой оценки; для отчёта клиенту — базовый',
    modelsLine: (word: string) => `Вариант моделей: ${word}`,
    draftHidden: 'Аудиту не виден, пока не опубликован',
    checksOf: (marked: number, all: number) => `Проверок ${marked} из ${all}`,
    aiLine: (word: string) => `Блок AI-видимости: ${word}`,
    noGeoScore:
      'GEO Score в аудите по этому набору не будет — для него нужны все метрики блока AI-видимости',
    checksTitle: 'Проверки',
    metricsTitle: 'Метрики',
    answersTitle: 'Проверки выдачи',
    inGeoScore: 'входит в GEO Score',
    strangersTitle: 'Коды вне справочника',
    stranger: (code: string) => `${code} — нет в справочнике`,
    marked: (checks: number, metrics: number, answers: number) =>
      `Отмечено: проверок ${checks}, метрик ${metrics}, проверок выдачи ${answers}`,
    build: 'Собрать набор',
    editCodes: 'Изменить состав',
    publish: 'Опубликовать',
    discard: 'Удалить черновик',
    archive: 'В архив',
    copy: 'Копировать',
    editDescription: 'Изменить описание',
    saveDraft: 'Сохранить черновик',
    saveDescription: 'Сохранить описание',
    makeCopy: 'Создать копию',
    confirm: 'Да',
    cancel: 'Отменить',
    archiveBlocked: 'Сначала опубликуйте или удалите черновик',
    name: 'Имя набора',
    description: 'Описание',
    copyName: 'Имя копии',
    confirmPublish: (draft: number, active: number | null) =>
      active === null
        ? `Черновик ${draft} станет активной версией`
        : `Черновик ${draft} станет активной версией, активная ${active} уйдёт в архив`,
    confirmDiscard: (draft: number, whole: boolean) =>
      whole
        ? `Черновик ${draft} удалится, а с ним и набор целиком: публикаций у него нет`
        : `Черновик ${draft} удалится, опубликованные версии останутся`,
    confirmArchive: (active: number) =>
      `Активная версия ${active} уйдёт в архив: набор пропадёт из выбора для аудитов, история аудитов останется`,
  },
} as const;
