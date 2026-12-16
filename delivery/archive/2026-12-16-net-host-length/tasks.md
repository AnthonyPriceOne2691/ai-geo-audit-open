# Tasks — длинное имя сайта в ссылке: битый адрес до разбора (`net-host-length`)

Класс S, kind bugfix: спека — `spec.md` (критерии К1, К1б, К2, К3, пример A2055), причина — `diagnosis.md`.
Коммиты — по путям и под `TZ=UTC`. Тесты чистые: без базы, сети и часов.

## Тесты

| Критерий | Что судит | Тест |
|---|---|---|
| К1 | имя в 2049 знаков девятью записями — `None` у трёх функций, к NFKC не сведено | `backend/tests/test_net_url_parts.py::test_a2055_a_long_host_is_broken_before_it_is_folded` |
| К1 | длину судят у того же куска, который `urlsplit` зовёт именем сайта, — случайными адресами | `backend/tests/test_net_url_parts.py::test_a2055_the_host_is_where_urlsplit_finds_it` |
| К1б | метка вне ASCII в 64 знака — `None` без `idna`, в 63 и две по 40 — судит `idna` | `backend/tests/test_net_url_parts.py::test_a2055_a_long_label_is_broken_before_punycode`, `::test_a2055_labels_at_the_edge_are_judged_as_before` |
| К2 | ссылка — в отсев, соседние целы, основа — адрес страницы | `backend/tests/test_crawl_links.py::test_a2055_a_link_with_a_long_host_is_dropped_before_it_is_folded` |
| К3 | край предела и длинные путь, запрос, якорь | `backend/tests/test_net_url_parts.py::test_a2055_a_host_at_the_edge_is_read_as_before`, `::test_a2055_a_long_path_is_not_a_long_host` |

## Уроки

Гейтом по путям поставки на INDEX основы: L6, L12; по модулю — L208, L209, L232, L369.
- L6, L12 — применяются: красное и зелёное — на архивах коммитов, `PYTHONDONTWRITEBYTECODE=1`.
- L209 — применяется: `None` вместо исключения у обеих функций, предел стоит раньше них.
- L232 — применяется: имя сайта ищется после того же среза краёв, TAB, LF и CR, что у `urlsplit`;
  расхождение ловит тест случайными адресами.
- L369 — применяется: mutmut не портит `return None` и `except` — край предела, основа и ссылка судятся
  своими тестами.
- L208 — не применимо: учётку из адреса правка не читает.

## Ход

- [x] T1 — открытие: STATUS, спека, диагноз, задачи; красное — тесты A2055.
- [x] T2 — код: предел имени сайта в `net/url_parts.py`; зелёное.
- [x] T3 — verify: гейт, хуки обеих стадий, доктор контура, скан; отчёт с дайджестом.
- [x] T4 — сдача после чтения третьей: фаза, метрики §9, наблюдение §13.1, урок L556, архив.
