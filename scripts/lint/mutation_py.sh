#!/usr/bin/env bash
# Python-половина мутационного гейта: подготовка и запуск mutmut.
#
# Часть `check_mutation_gate.sh` (`cqg@1.86`). Здесь всё, что надо решить ДО
# суждения: есть ли инструмент и база, что изменилось, откуда запускать (корень
# импортов), какими глобами сузить население мутантов и в каком бюджете.
# Вердикт — в `mutation_verdict.sh`, и это не косметика: цена ошибки в области
# (судить автора за чужое легаси) и цена ошибки в пороге — разные разговоры.
#
# Подключается через `source` ПОСЛЕ настройки переменных и выполняется линейно,
# в том же процессе: `exit` внутри роняет гейт, как и раньше.

# Обе половины сразу гейт НЕ считает, и это названный предел, а не недосмотр:
# `MIN_KILLED` — одна доля убитых, а два населения мутантов в одну долю не
# складываются. На fullstack-репо судится python, и о непросуженной TS-половине
# гейт говорит вслух — молчание тут было бы тем самым тихим пропуском.
if [[ -d "$REPO_ROOT/$TS_SRC" ]]; then
  printf '%s⚠ mutation: TS-половина (%s) этим прогоном НЕ судится — считается python.\n' \
    "$yellow" "$TS_SRC"
  printf 'Нужен вердикт по фронту — прогони отдельно: LINT_PY_SRC=%s %s%s\n' \
    "нет-такого-каталога" "$0" "$reset"
fi

# Не просудил — красное и до запуска mutmut (`cqg@2.96`, решение владельца 18.10): «ref
# недоступен», «mutmut не найден» и «нет timeout» выходили нулём с жёлтой строкой, тогда
# как TS-половина в тех же исходах с `cqg@2.64` отказывает. Порядок — её же: база до
# диффа (без неё не узнать, есть ли работа), инструменты после него.
if ! git rev-parse --verify --quiet "$BASE" >/dev/null; then
  printf '%s⚠ mutation: ref %s недоступен — python-половина не судит%s\n' "$yellow" "$BASE" "$reset"
  not_judged
fi

# Пути — с `-z` (`cqg@3.01`): из пути в кавычках глоб мутантов не узнавал модуль.
changed=$(git diff --name-only -z "$BASE"...HEAD -- "$PY_SRC/*.py" 2>/dev/null \
  | tr '\0' '\n' | grep -vE '/tests/|/test_[^/]*\.py$' || true)
if [[ -z "$changed" ]]; then
  printf '%smutation: изменённых prod-файлов нет (BASE=%s, смотрел в %s)%s\n' \
    "$green" "$BASE" "$PY_SRC" "$reset"
  ts_counts 0 0
  exit 0
fi

# Адаптация (scripts/lint/adapted.json, A289): доля — каждый N-й файл списка (`ts_shard`
# канона), до проверок инструментов: доле, на которую файлов не пришлось, mutmut не нужен —
# счёт «0 0», судит сумма. Иной код решения — сбой, а не «нечего» (`cqg@2.75`).
# Порчу выбирает только маска её файла (у `пакет/__init__.py` — порчи самого `__init__.py`, ниже),
# поэтому файл идёт в долю сам по себе и одну порчу две доли не выберут. До 2026-12-10 при маске
# канона `пакет.*` доле отдавалась группа пакета (находка проверяющей 2026-11-23T12:16Z).
# С готовой статистикой доля берёт порчи по весу (A1926), ниже, после частей: файлы — все у каждой.
by_weight=""; [[ -n "${MUTATION_STATS:-}" && -n "${MUTATION_SHARD:-}" ]] && by_weight=1
shard_rc=0; [[ -n "$by_weight" ]] || { ts_shard; shard_rc=$?; }
(( shard_rc == 1 )) && { ts_counts 0 0; exit 0; }
(( shard_rc == 0 )) || { printf '%s⚠ mutation: доля не выбрана — ts_shard вышел с кодом %s%s\n' \
  "$yellow" "$shard_rc" "$reset"; not_judged; }

# Дальше — проверки инструментов, и они СПЕЦИАЛЬНО тут, а не выше: пока не известно,
# что мутировать, требовать mutmut и coreutils незачем. Порядок «сначала есть ли работа,
# потом чем её делать» — несущий: без него проект без mutmut краснел бы и на PR, где
# python не тронут.
MUTMUT="$VENV/bin/mutmut"
[[ -x "$MUTMUT" ]] || MUTMUT=$(command -v mutmut 2>/dev/null || true)
if [[ -z "$MUTMUT" ]]; then
  printf '%s⚠ mutmut не найден — мутационный гейт не судит. Установка: pip install mutmut%s\n' \
    "$yellow" "$reset"
  not_judged
fi

# `timeout` — GNU coreutils, и на macOS его НЕТ по умолчанию. Проверяется наравне с
# mutmut: до cqg@1.32 вызов шёл без проверки, `timeout` не находился, rc=127 не
# совпадал с 124, дальше парсинг давал нули — и гейт печатал «мутанты не
# сгенерированы (пустые файлы? нет тестов?)» и выходил НУЛЁМ. То есть единственный
# оракул на «тесты что-то утверждают» был молчаливым no-op с ложным диагнозом на
# машине разработчика (F14; поймано полевым прогоном, воспроизведено поведением).
TIMEOUT_BIN=$(command -v timeout 2>/dev/null || command -v gtimeout 2>/dev/null || true)
if [[ -z "$TIMEOUT_BIN" ]]; then
  if [[ "${MUTATION_NO_BUDGET:-0}" == "1" ]]; then
    printf '%s⚠ mutation: timeout не найден, MUTATION_NO_BUDGET=1 — прогон БЕЗ потолка времени%s\n' \
      "$yellow" "$reset" >&2
  else
    printf '%s⚠ mutation: timeout (GNU coreutils) не найден — гейт не судит, потому что\n' "$yellow"
    printf 'без него бюджет %ss не удержать, а прогон мутантов может идти часами.\n' "$BUDGET_SEC"
    printf 'macOS: brew install coreutils (даёт gtimeout, скрипт его подхватит).\n'
    printf 'Осознанно без потолка: MUTATION_NO_BUDGET=1.%s\n' "$reset"
    not_judged
  fi
fi

n=$(printf '%s\n' "$changed" | wc -l | tr -d ' ')
printf 'mutation: %s файл(ов)%s, бюджет %ss, цель ≥%s%% убитых\n' \
  "$n" "${MUTATION_SHARD:+, доля $MUTATION_SHARD}" "$BUDGET_SEC" "$MIN_KILLED"

# ⚠ ГДЕ ЗАПУСКАТЬ — условие работоспособности, а не деталь, и оно определяется ДО
# любого вызова mutmut: конфиг `[mutmut]` он читает из своего cwd, поэтому даже
# `--version` из неверного каталога падает «не могу понять, что мутировать».
#
# mutmut 3.x выводит ключ мутанта ИЗ ПУТИ ФАЙЛА относительно cwd:
# `backend/app/calc.py` → `backend.app.calc`. Тесты при этом импортируют `app.calc`,
# ключи не совпадают, и прогон останавливается сам («tests recorded trampoline hits
# but none match any mutant key»). Именно это, а НЕ копирование в `mutants/`, —
# корень несовместимости с раскладкой `backend/`; поэтому `PYTHONPATH` и не помогал:
# он менял путь ИМПОРТА, то есть увеличивал расхождение.
#
# Следствие приятное: относительно `backend/` раскладка канона УЖЕ плоская. Запуск
# из корня импортов (`dirname` от PY_SRC) выравнивает ключи без единого изменения в
# проекте. Замерено на mutmut 3.7.0: с утверждениями 5 из 5 убито, с вырезанными —
# 0 из 5 при зелёном pytest (§3.7). `also_copy` в дефолте берёт `tests/` относительно
# cwd, поэтому `backend/tests` копируется сам, без настройки.
MUT_CWD=$(dirname "$PY_SRC")            # backend/app → backend;  app → .
MUT_SRC=$(basename "$PY_SRC")           # имя пакета: то, что ждём в source_paths
[[ "$MUTMUT" == /* ]] || MUTMUT="$REPO_ROOT/$MUTMUT"   # cwd сменится — путь абсолютный

# Версия читается, а не предполагается: в 3.x флага --paths-to-mutate НЕТ (жёсткая
# ошибка «No such option»), область берётся из конфига `[mutmut] source_paths`, а
# счётчики из `results` пропали — там теперь только выжившие, построчно. Проверено
# на mutmut 3.6.0.
# Версия берётся ТОЛЬКО из строки со словом `version`, а не первым числом из всего
# вывода. lab-12: `mutmut --version` печатает в stderr предупреждения о конфиге, а в
# них есть путь `…/python3.12/site-packages/…` — наивная грепа выхватывала оттуда
# «3.12» и объявляла её версией mutmut при фактической 3.7.0. Здесь совпало по
# мажору и потому прошло незамеченным, но ветка «2.x против 3.x» выбиралась бы по
# версии Python. Третий случай класса «наивный поиск числа находит похожее» — после
# id примера `A1` в проверке observability и хвоста версии в `test_prose_matches_payload`.
ver_out=$( cd "$REPO_ROOT/$MUT_CWD" && "$MUTMUT" --version 2>&1 )
MUT_VER=$(printf '%s\n' "$ver_out" \
  | grep -iE '(^|[^[:alnum:]])version[[:space:]]+v?[0-9]' \
  | grep -oE '[0-9]+\.[0-9]+(\.[0-9]+)?' | sed -n 1p)
if [[ -z "$MUT_VER" ]]; then
  # Три исхода, и они РАЗНЫЕ. Общий «версия не читается» стоит последним, иначе
  # конкретные были бы недостижимы — тот же промах, что уже ловил тест в undecided().
  # Поиск — here-string (`cqg@3.02`): под pipefail длинный вывод терял совет.
  if grep -q 'source_paths' <<< "$ver_out"; then
    # 3.x падает на импорте, если область не настроена, — даже на --version.
    printf '%s⚠ mutation: mutmut не может определить, что мутировать — гейт не судит.\n' "$yellow"
    printf 'Добавь в %s/pyproject.toml: [tool.mutmut] source_paths = ["%s"]%s\n' \
      "$MUT_CWD" "$MUT_SRC" "$reset"
  elif grep -q "No such option '--version'" <<< "$ver_out"; then
    # mutmut 2.x. Он НЕ поддерживается, и сказать это надо прямо: у 2.5.1 нет
    # `--version`, поэтому мажор по нему не определить в принципе; он зовёт `python`
    # (на macOS без активации venv такого файла нет) и падает на Python 3.14
    # (`cannot pickle 'itertools.count'`), последний релиз — 2023. Прежний канон
    # предлагал 2.x как рабочий выход из несовместимости раскладок — предлагал зря.
    printf '%s⚠ mutation: это mutmut 2.x — гейт его НЕ поддерживает и не судит.\n' "$yellow"
    printf 'Причина не в лени: у 2.x нет `--version` (мажор не определить), он зовёт\n'
    printf '`python`, и на Python 3.13+ падает при копировании AST. Релизов нет с 2023.\n'
    printf 'Ставь 3.x: pip install '"'"'mutmut>=3.6'"'"' (он в requirements-dev.txt шага 4).%s\n' "$reset"
  else
    printf '%s⚠ mutation: версия mutmut не читается — гейт не судит:%s\n' "$yellow" "$reset"
    head -3 <<< "$ver_out" >&2
  fi
  not_judged
fi

# Бюджет — жёсткий: timeout убивает прогон, и это НЕ провал гейта, а неполные
# данные. Молча считать «зелено» нельзя, поэтому печатаем явно.
out=$(mktemp); trap 'rm -f "$out"' EXIT

# 2.x не поддерживается СОЗНАТЕЛЬНО, и это замер, а не лень: у 2.5.1 нет флага
# `--version` вообще, поэтому мажор по нему не определить — прежняя ветка
# `MUT_MAJOR < 3` с `--paths-to-mutate` была недостижима by construction. Плюс он
# зовёт `python` (которого на macOS без venv-активации нет) и падает на Python 3.14
# (`cannot pickle 'itertools.count'`); последний релиз — 2023.
#
# ⚠ ОБЛАСТЬ. До cqg@1.55 здесь стояло «3.x не умеет ограничивать область», и это
# было неверно: флага действительно нет, но `mutmut run` принимает **имена мутантов
# позиционно** и фильтрует их `fnmatch`-глобом. Значит замысел гейта («только
# изменённые файлы + бюджет») выполним, и цена прогона становится пропорциональна
# диффу, а не размеру пакета. Замерено: на двух модулях полный прогон — 25 мутантов,
# `mutmut run 'app.calc.*'` — 10.
#
# И это не только про время. Порог `MIN_KILLED` применяется к НАСЕЛЕНИЮ мутантов:
# считая по всему пакету, гейт судил бы автора диффа за легаси-модуль, который он не
# трогал, — то есть был бы красным навсегда на любом проекте с непокрытым старым
# кодом. Ровно тот провал, который у гейта сложности лечили снимком-ратчетом.
# Приставку `src.` у ключа mutmut срезает сам (`get_mutant_name`, 3.7–3.8.1): на раскладке
# `src/` глоб `src.pkg.calc.*` не выбирал ничего, и гейт выходил нулём (`cqg@3.18`).
# Глоб и файл — парами: по ним `py_population` сверяет население с `.meta` mutmut.
mut_globs=(); mut_files=()
while IFS= read -r f; do
  [[ -n "$f" ]] || continue
  mut_files+=("$f")
  rel=${f#"$MUT_CWD"/}                 # backend/app/calc.py → app/calc.py
  rel=${rel#src/}                      # backend/src/pkg/calc.py → pkg/calc.py
  rel=${rel%.py}
  # Адаптация (scripts/lint/adapted.json; находка 2026-12-09 — починка дефекта канона): ключ порчи
  # `пакет/__init__.py` mutmut пишет без `.__init__` (`get_mutant_name`, 3.8.1) — `пакет.x_f__mutmut_1`,
  # и маска канона `пакет.*` выбирала порчи всех модулей пакета, тронутых и нет (Ч3.2б: 316 чужих
  # из 1103). Своя маска — функции `x_…` и методы `xǁКлассǁ…` самого `__init__.py`. Модуль пакета
  # с именем на `x_` она выбрала бы тоже — тогда итог больше населения, и гейт не судит
  # (`mutation_verdict.sh`).
  if [[ "$rel" == */__init__ ]]; then
    rel=${rel%/__init__}
    mut_globs+=("${rel//\//.}.x[_ǁ]*")  # app/pkg/__init__ → app.pkg.x[_ǁ]*
  else
    mut_globs+=("${rel//\//.}.*")      # app/calc → app.calc.*
  fi
done < <(printf '%s\n' "$changed")

# Население обязано быть РОВНО диффом, поэтому каталог мутантов пересоздаётся.
# Иначе на тёплом `mutants/` статистика возвращает результаты и по нетронутым
# модулям (замерено: 20/5 из 25 вместо 9/1 из 10), и процент считался бы по пакету.
# Кэш при сужении области почти ничего не экономит: тестируются только мутанты
# диффа. Охрана на имя каталога — чтобы `rm -rf` не мог уехать никуда ещё.
mut_dir="$REPO_ROOT/$MUT_CWD/mutants"
[[ "$mut_dir" == */mutants ]] && rm -rf "$mut_dir"

# Адаптация (scripts/lint/adapted.json, A1920–A1925): готовая статистика — из частей джобы
# `stats-shard` (`MUTATION_STATS` — их каталог): с ней mutmut весь набор не гоняет. Кладётся после
# сноса `mutants/`, поэтому статистика прошлого прогона сюда не доживает. Части не сошлись — не
# просудил. Без `MUTATION_STATS` — прежний ход: статистику снимает сам mutmut.
# С нею mutmut зовёт `scripts/mutation_run.py`: безусловный чистый прогон всех тестов порч у него
# короткий, зато убившие тесты после порч идут без порчи ещё раз (A1924).
run_names=("${mut_globs[@]}"); plan=""; mut_run=("$MUTMUT" run)
if [[ -n "${MUTATION_STATS:-}" ]]; then
  mut_run=("${MUTMUT%/*}/python" "$REPO_ROOT/scripts/mutation_run.py")
  ready=(--parts "$MUTATION_STATS" --head "$(git rev-parse HEAD)")
  python3 "$REPO_ROOT/scripts/mutation_stats.py" merge "${ready[@]}" \
    --out "$mut_dir/mutmut-stats.json" || not_judged
fi
# Адаптация (A1926, A1927): порчи всех изменённых файлов делит по весу сценарий — в ответе размер
# полного списка и имена порч этой доли; mutmut получает имена, `py_population` — прежние глобы.
if [[ -n "$by_weight" ]]; then
  plan="${MUTATION_COUNTS_DIR:-reports/mutation/shards}/plan-${MUTATION_SHARD%/*}-of-${MUTATION_SHARD#*/}.json"
  picked=$(for f in "${mut_files[@]}"; do printf '%s\n' "${f#"$MUT_CWD"/}"; done \
    | python3 "$REPO_ROOT/scripts/mutation_stats.py" share "$MUTATION_SHARD" "${ready[@]}" \
      --stats "$mut_dir/mutmut-stats.json" --plan "$plan") || not_judged
  run_names=()
  { IFS= read -r plan_full; while IFS= read -r name; do run_names+=("$name"); done; } <<< "$picked"
  if (( ${#run_names[@]} == 0 )); then
    printf '%smutation: доля %s — порч на неё не пришлось%s\n' "$green" "$MUTATION_SHARD" "$reset"
    ts_counts 0 0
    exit 0
  fi
fi

printf 'mutation: область — %s (глобы: %s), запуск из %s, воркеров %s\n' \
  "$(printf '%s файл(ов)' "$n")" "${mut_globs[*]}" "$MUT_CWD" "${MUTATION_WORKERS:-по числу ядер}"

if [[ -n "$TIMEOUT_BIN" ]]; then
  ( cd "$REPO_ROOT/$MUT_CWD" && "$TIMEOUT_BIN" "$BUDGET_SEC" "${mut_run[@]}" \
      ${MUTATION_WORKERS:+--max-children "$MUTATION_WORKERS"} "${run_names[@]}" ) >"$out" 2>&1
else
  ( cd "$REPO_ROOT/$MUT_CWD" && "${mut_run[@]}" \
      ${MUTATION_WORKERS:+--max-children "$MUTATION_WORKERS"} "${run_names[@]}" ) >"$out" 2>&1
fi
rc=$?
if (( rc == 124 )); then
  printf '%s⚠ mutation: бюджет %ss исчерпан — данные неполные, гейт не судит%s\n' \
    "$yellow" "$BUDGET_SEC" "$reset" >&2
  # До `cqg@2.95` здесь стояло «сузь область» — верно наполовину: сбор статистики mutmut
  # гоняет ВЕСЬ сьют до первого мутанта (outreach-donors: 327 с при бюджете 300).
  printf 'Бюджет делят сбор статистики mutmut — ВЕСЬ сьют, от диффа не зависит, — и мутанты\n' >&2
  printf 'диффа. Подними BUDGET_SEC выше времени полного сьюта или дай гейту свою джобу;\n' >&2
  printf 'узкий дифф сокращает только мутантов.\n' >&2
  not_judged
fi

# Адаптация (A1923): готовой статистике mutmut верит не до конца — тесты, которых в ней нет,
# догоняет сам, лишние выбрасывает, а не подошла целиком — снимает заново. Всё это молча и значит
# одно: части статистики и набор разошлись.
stats_gap='Found [0-9]+ new tests|Removed [0-9]+ obsolete test names|Running stats'
if [[ -n "${MUTATION_STATS:-}" ]] && grep -aqE "$stats_gap" "$out"; then
  printf '%s⚠ mutation: готовая статистика и набор тестов разошлись — гейт не судит:%s\n' "$yellow" "$reset"
  grep -aoE "$stats_gap" "$out" | sort -u >&2
  not_judged
fi

# Адаптация (scripts/lint/adapted.json): у каждой сессии pytest под mutmut — своя копия шаблона
# тестовой базы (backend/tests/mutation_db.py). Сбой клона или сноса копии ребёнок кодом выхода
# не скажет — mutmut засчитал бы порчу убитой; он кладёт метку с именем порчи, и гейт не судит
# (A285). Итог уборки баз прогона — строкой (A281).
db_run="$mut_dir/db-copies"
# Метки читаются после прогона и после самопроверки (`py_recheck`): её сессии пишут в тот же
# каталог, а код 3 упавшего начала сессии mutmut засчитал бы «убит снова» (A285, A287).
db_marks() {
  compgen -G "$db_run/failed/*.txt" > /dev/null || return 0
  printf '%s⚠ mutation: база сессии не создана или не снесена — гейт не судит:%s\n' \
    "$yellow" "$reset" >&2
  for db_mark in "$db_run"/failed/*.txt; do
    printf '  %s — %s\n' "$(basename "$db_mark" .txt)" "$(head -n 1 "$db_mark")" >&2
  done
  not_judged
}
[[ -s "$db_run/report.txt" ]] && cat "$db_run/report.txt"
db_marks

# Адаптация (A1924): код `mutation_run.py` кроме нуля — «убита» не доказана: чистый прогон до порч
# не прошёл, убивший тест без порчи упал, пропущен или не назван. Код самого `mutmut run` вердиктом
# не служит, как и прежде.
if [[ -n "${MUTATION_STATS:-}" ]]; then
  grep -aE '^(mutation_run:|✗ )' "$out" || true
  if (( rc != 0 )); then
    printf '%s⚠ mutation: прогон порч кончился кодом %s — гейт не судит:%s\n' "$yellow" "$rc" "$reset"
    tail -n 15 "$out" >&2
    not_judged
  fi
fi

# Счётчики. Три источника, по убыванию надёжности — потому что формат менялся, и
# «не распарсилось» обязано отличаться от «мутантов нет» (иначе гейт зелен на
# непроверенном — тот же класс, что deps-audit с py_total=0):
#   1) export-cicd-stats -> mutants/mutmut-cicd-stats.json (машинный, стабильный);
#   2) прогресс-строка прогона: "🎉 1 🫥 0  ⏰ 0  🤔 0  🙁 0 …" (берём последнюю);
#   3) `mutmut results` с той же эмодзи-сводкой.
# Все три читаются ИЗ КОРНЯ ИМПОРТОВ: `mutants/` лежит рядом с пакетом, а не в
# корне репозитория. До cqg@1.54 путь был repo-root-относительным, и на раскладке
# `backend/` первый источник не находился бы никогда.
killed=""; survived=""
stats="$REPO_ROOT/$MUT_CWD/mutants/mutmut-cicd-stats.json"
