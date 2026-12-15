# Tasks — CI: джоба `tests` долями (`ci-tests-shards`)

## Implement

- [x] T1 — открытие: ветка от main 022614a, STATUS, спека и план; подпись ведущей 2026-12-15T13:56:53Z
- [x] T2 — красное: тесты контракта, деления, суммы и отчёта — коммит до кода; 46 из 109 красные
- [ ] T3 — код: `scripts/tests_shards.py`, `scripts/tests_shards.json`, `backend/tests/run_summary.py`,
      `.github/workflows/quality.yml`, описания

| Пример | Тесты |
|---|---|
| A1887, A1888 — сумма и доли в `quality.yml` | `backend/tests/test_tests_job.py` |
| A1889 — деление | `backend/tests/test_tests_shards.py` |
| A1890 — отчёт доли | `backend/tests/test_run_summary.py` |
| A1891 — зелёная сумма, полный список | `backend/tests/test_tests_shards.py`, `backend/tests/test_run_summary.py` |
| A1892, A1893 — красная сумма | `backend/tests/test_tests_shards.py` |
| A1894 — сведённое покрытие | `backend/tests/test_tests_shards.py`, `backend/tests/test_tests_job.py` |
| A1895 — smoke после суммы | `backend/tests/test_smoke_ci.py` |
| A1896 — время долей | проба CI запросом-черновиком |

## Verify

- [ ] T4 — до выкладки: обе стадии хуков, гейт поставки, доктор контура, скан
- [ ] T5 — проба CI с временной джобой подряд: покрытие, счёт тестов, секунды по файлам; точная
      таблица; вторая проба без временной джобы

## Handoff

- [ ] T6 — чтение второй проверяющей, архив, уроки L512–L513, метрики
