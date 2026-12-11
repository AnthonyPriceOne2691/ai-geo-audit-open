# Eval smoke — Ч3.1в «Аудит: шаги и отметки»

Derived from spec acceptance. Run during verify. Числа прогонов — `verify-report.md`; здесь — чем
держится каждый пример. Тесты — настоящий Postgres 16 тестовой базы копии; в CI — джоба `tests`.

- [x] A464 — `upgrade 0007` с аудитом, `upgrade head`: умолчания новых колонок у прежнего аудита,
      `audit_steps`; сверка моделей с базой (A15, A16) и `alembic check`; откат на `0007` и снова
      `upgrade head`; голова — `dbtools.HEAD` (`test_audits_models.py`)
- [x] A362 — ограничения `audit_steps` с обеих сторон каждой границы, оба уникальных индекса и
      внешний ключ по имени (`test_audits_models.py`)
- [x] A463 — `ck_audits_logs_ai_bots` и NOT NULL у `ignore_robots` (`test_audits_models.py`)
- [x] A347 — проверки «без robots.txt» и трёх отметок, умолчания (`test_audits_params.py`)
- [x] A462 — запись отметок `create_audit`, сырым чтением строки (`test_audits_create.py`)
- [x] A358 — взять, повтор, сделать, повтор сделанного и неудавшегося; пределы вида, цели и номера
      аудита, аудит, которого нет (`test_audits_steps.py`)
- [x] A359 — два взятия и две новые попытки разом (`test_audits_steps.py`)
- [x] A360 — закрытие шага один раз; пределы результата, причины, вида сбоя, номера шага
      (`test_audits_steps.py`)
- [x] A361 — новые попытки в пределе, по виду сбоя, в новой сессии; номер аудита
      (`test_audits_steps.py`)
- [x] A367 — счёт сделанных шагов вида; отказы вида и номера аудита (`test_audits_steps.py`)
- [x] A461 — откат вызывающего, обрыв между вызовом и фиксацией, разбор зависших и вид сбоя
      (`test_audits_steps.py`)
- [x] A23 — скан по новым и изменённым файлам

Живой шаг — обвязкой по образцу Ч3.1: migrate `0008` под ролью миграций — `alembic current =
heads ['0008']`; под ролью сервиса — аудит «в очереди» через `create_audit`, `change_status` → «в
работе» (Ч3.1б), `claim_step` и `finish_step` шага `page` с фиксацией, повтор `claim_step` —
«сделан» с результатом; права роли сервиса на `audit_steps` и её последовательность (L142); сырая
вставка второй живой попытки той же цели — `uq_audit_steps_live`. Вердикт — по stdout целиком
(L184), без `Traceback`; прогон и время — `verify-report.md`.
