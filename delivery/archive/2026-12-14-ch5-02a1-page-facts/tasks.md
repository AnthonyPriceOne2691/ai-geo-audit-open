# Tasks — Ч5.2а1 «Разбор страницы»

Новый режим по слову владельца 2026-12-14: на каждый критерий — тест. Критерий — пример спеки
(`spec.md`, «Acceptance examples»); тест — файл и имя в `backend/tests/`.

| Критерий | Тесты |
|---|---|
| A1130 — факты страницы по таблице набора | `test_facts_page.py::test_a1130_page_facts_by_table` |
| A1131 — кодировка: заголовок, `<meta>`, BOM, незнакомая метка, нечитаемый байт | `test_facts_decode.py::test_a1131_title_reads_in_cyrillic`, `::test_a1131_unknown_label_falls_to_meta`, `::test_a1131_unreadable_bytes_replaced` |
| A1132 — директивы индексации | `test_facts_robots.py::test_a1132_directives`, `::test_a1132_other_bot_in_raw` |
| A1133 — canonical, заголовок `Link`, `refresh` | `test_facts_robots.py::test_a1133_canonicals`, `::test_a1133_link_header_and_refresh` |
| A1134 — title и description | `test_facts_page.py::test_a1134_titles`, `::test_a1134_description_charref` |
| A1135 — заголовки и их пределы | `test_facts_page.py::test_a1135_headings`, `::test_a1135_heading_limits` |
| A1136 — JSON-LD, битый текст, глубина, большой скрипт | `test_facts_markup.py::test_a1136_json_ld`, `::test_a1136_large_script_skipped` |
| A1138 — слова, числа, дайджест текста | `test_facts_page.py::test_a1138_words_and_numbers`, `::test_a1138_digest_ignores_case_and_spaces` |
| A1139 — картинки и `alt` | `test_facts_page.py::test_a1139_images`, `::test_a1139_image_limits` |
| A1140 — ссылки, внешние хосты, `nofollow`, меню | `test_facts_page.py::test_a1140_links` |
| A1141 — пределы текста, ссылок, скриптов и словаря | `test_facts_limits.py::test_a1141_limits_and_dictionary_size` |
| A1932 — чужих хостов больше предела: «хосты», свои ссылки целы | `test_facts_limits.py::test_a1932_foreign_hosts_do_not_cut_own_links` |
| A1142 — вредная разметка | `test_facts_limits.py::test_a1142_hostile_markup` |
| A23 — стоп-лист | скан перед выкладкой |

Сверх спеки, без номера примера:
- метка кодировки без текстового кодека — `test_facts_decode.py::test_non_text_label_falls_to_default`;
- метка кодека Python вне стандарта WHATWG Encoding (`punycode`, `utf-7`, `unicode_escape`) —
  следующий источник, без исключения; кодировки стандарта и метки, что браузер читает другой его
  кодировкой (Latin-1 — windows-1252), — по чтению риска,
  `test_facts_decode.py::test_python_only_codec_falls_to_default`,
  `::test_whatwg_codec_reads_from_header`, `::test_label_reads_as_browser`,
  `::test_latin1_label_reads_euro`;
- урезка словаря тяжелее предела — `test_facts_limits.py::test_heavy_links_cut_from_end`,
  `::test_links_then_json_ld_cut`, `::test_heaviest_key_dropped`;
- непарные закрывающие теги — линейное время, `test_facts_limits.py::test_unmatched_end_tags_stay_linear`;
- `<img>` в `foreignObject` — `test_facts_page.py::test_svg_foreign_object_image_counts`;
- директива с двоеточием — не бот, `test_facts_robots.py::test_directive_with_colon_is_not_a_bot`;
- `&` в адресе canonical остаётся текстом — `test_facts_robots.py::test_canonical_ampersand_stays_text`.

Примеры A1137 и A1143–A1155 — вторая поставка Ч5.2.

Урок по пути `README.md`, пришедший с основой: L450 — не применим, снятие ролей и журнал поставка не
трогает.

Уроки этой поставки — L430.
