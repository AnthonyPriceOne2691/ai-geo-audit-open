# Eval smoke — Ч4.8а «Запрос и разбор PSI»

Derived from spec acceptance. Run during verify. Черновик при открытии 2026-12-11; заполняется на
сверке. Строки — примеры спеки v0.2.13 A1050–A1061 и A23. Тесты — по строке ожидания случая; живые
отказы Google — записи проб 1 и 5 (маркеры); форма замера — первым замером после выката с
Ч4.8б (decisions); записи в репозиторий не кладутся.

- [x] A1050 — замер `/`, ответ Л: «измерена», лаборатория, поле страницы и сайта числами; запрос
      один, параметры `url`, `strategy`, `category=performance`; ключ — заголовком, в адресе его
      нет; без `Cookie`; копия — JSON с теми же числами, снимки сняты. Второй — `desktop`.
      **Чем:** тест:
      `test_a1050_page_measured_with_one_request`,
      `test_a1050_desktop_strategy_and_no_cookies_between_requests`
- [x] A1051 — CLS поля и лаборатории 0 — это 0,00, а не «нет»; в поле одна метрика — прочие
      «у CrUX нет …», не ноль. **Чем:** тест:
      `test_a1051_zero_is_a_value_and_a_missing_metric_is_not_zero`
- [x] A1052 — поле страницы без метрик, `origin_fallback`, без обоих полей: примечания и признак
      «данные сайта вместо страницы»; все «измерена» по лаборатории. **Чем:** тест:
      `test_a1052_crux_without_page_data`
- [x] A1053 — аудит с ошибкой Lighthouse, неприменимый аудит, нет диагностик: значения нет с
      примечанием, без отказа. **Чем:** тест:
      `test_a1053_lighthouse_says_no_value`
- [x] A1054 — шесть ответов не той формы, вложенность 100 000 тоже: «не измерена», `form`, путь
      поля и ключи; одна запись ERROR `psi-form` без тела и ключа; исключения наружу нет.
      **Чем:** тест:
      `test_a1054_wrong_form_is_loud`,
      `test_a1054_nesting_deeper_than_parsing_is_form`
- [x] A1055 — `runtimeError` Lighthouse и 500 с кодом Lighthouse: `lighthouse`, повтор по коду;
      поле страницы при ошибке документа прочитано. **Чем:** тест:
      `test_a1055_runtime_error_in_200`,
      `test_a1055_errored_document_keeps_page_field`
- [x] A1056 — ошибки Google по маркеру: ключ, API не включён, квота в минуту (429 и 403), в сутки,
      500, 200 не JSON, неизвестная причина — текст 300 знаков с «…»; копии нет. **Чем:** тест:
      `test_a1056_google_errors_by_marker`
- [x] A1057 — сбой соединения, срок, тело больше потолка, 302: виды и повтор; запрос один.
      **Чем:** тест:
      `test_a1057_connection_failure`,
      `test_a1057_answer_longer_than_psi_seconds`,
      `test_a1057_body_over_the_cap`,
      `test_a1057_redirect_is_not_followed`
- [x] A1058 — ключа нет в причине, `repr`, журнале всех уровней с httpx и httpcore, адресе
      запроса; в копии — метка «ключ». **Чем:** тест:
      `test_a1058_key_never_leaves`
- [x] A1059 — негодный адрес, стратегия и ключ — `ValueError` словами до запроса, запросов 0;
      ключ вне ASCII — без его знаков в тексте. **Чем:** тест:
      `test_a1059_bad_input_refused_before_request`,
      `test_a1059_non_ascii_key_named_without_its_signs`,
      `test_a1059_key_with_space_or_control_sign_refused`
- [x] A1060 — `finalUrl` после перехода — адрес Lighthouse; поле страницы с адресом CrUX.
      **Чем:** тест:
      `test_a1060_final_url_after_redirect_on_googles_side`
- [x] A1061 — умолчания настроек, список стратегий без повторов, отказ на старте словами,
      ключ — в `env_names()` и в образце заглушкой, в `repr` ключа нет. **Чем:** тест:
      `test_a1061_defaults_without_environment`,
      `test_a1061_strategies_without_repeats_in_fixed_order`,
      `test_a1061_unknown_or_empty_strategies_refuse_start`,
      `test_a1061_key_is_a_secret_named_in_env_and_example`
- [x] A23 — тексты по-русски, без чисел и кодов ТЗ, без внутренних ссылок: скан черновиков по
      диффу и сообщениям коммитов — 0. **Чем:** скан — 2026-12-15, ветка от `70e150e`: сверх
      строк автора 0
