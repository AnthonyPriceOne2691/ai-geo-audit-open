# Памятка подготовки сервера

Подготовка к первому выкату (6а): каталоги, файл окружения, значения и секреты владельца,
предполётная проверка. Подъём, сверка и откат — памятка выката (6в).

## Правила общей машины

- На машине работают чужие стеки. Наше — только корни ниже, порт web на петле и имена с приставкой
  `ai-geo-audit`. Чужое не трогаем: ни `docker … prune`, ни остановок по списку всех, ни правок
  чужих файлов compose, nginx и кронов.
- Запуск — `python3 -I deploy/deploy.py <команда>` из корня сервиса от root: `-I` не берёт каталог
  скрипта в путь импорта и не читает переменные `PYTHON*`; свои модули — `deploy_files.py`,
  `worker_copies.py`, `worker_wall.py`, `proxy_*.py`, `browser_up.py`, `seccomp_browser.py` и
  `render_reset.py` — скрипт берёт из своей папки сам, в конце пути. Чужие стеки скрипт только
  читает. Правила хоста меняет одна команда, `wall`: свои цепочки и переходы в них, чужих правил не
  трогает.
- Значения и секреты — только файлами, в аргументах команд их нет: аргументы видны в списке
  процессов. Вывод скрипта — имена, права, коды и счёт, без значений.
- Команды неинтерактивные. Долгие — под `tmux new -d`, ход — короткими вызовами `last`: обрыв
  связи шаг не роняет. Вход на сервер — только по ключу; после работы ключ закрыть.

## Каталоги и права

| Путь | Владелец | Права | Что |
|---|---|---|---|
| `/srv/ai-geo-audit/` | root | как у клона | клон репозитория, скрипт выката |
| `/srv/ai-geo-audit/.env` | root | 600 | файл окружения сервера |
| `/srv/ai-geo-audit/.deploy/` | root | 700 | журналы хода и замок одного запуска |
| `/srv/ai-geo-audit-backups/` | root | — | корень копий, заводит выкат (6в) |
| `/etc/ai-geo-audit/` | root | 700 | каталог мастер-ключа |
| `/etc/ai-geo-audit/master.key` | uid 10001 | 400 | мастер-ключ ключей сервисов, только у api и воркера |
| `/etc/ai-geo-audit/incoming/` | root | 700 | входящие файлы владельца |

## Подготовка по шагам

```sh
cd <корень сервиса>
python3 -I deploy/deploy.py env-init
python3 -I deploy/deploy.py put-secret <каталог входящих>/owner.env
python3 -I deploy/deploy.py check
python3 -I deploy/deploy.py wall
python3 -I deploy/deploy.py last
```

1. **Клон** репозитория — в корень сервиса, ревизия — та, что назовёт ведущая.
2. **`env-init`** создаёт файл окружения: пароли базы, ролей и очереди и секрет подписи —
   случайными, hex, адреса с этими паролями; мастер-ключ и каталог входящих. Второй запуск —
   отказ: база помнит пароли первого, новый секрет подписи гасит все пропуска.
   На сервере, где `env-init` прошёл до воркера (Ч3.2), две строки «создаёт скрипт» —
   `WORKER_DATABASE_URL` и `WORKER_REDIS_URL` — владелец дописывает командой ниже: у worker та же
   роль `audit_app` и тот же Redis, что у api, — строки api под своими именами; значений нет ни в
   выводе, ни в аргументах. Если файл не кончается переводом строки, команда сначала дописывает
   его — иначе первая новая строка склеилась бы с последней. Затем `check` — «пары «пароль —
   адрес»: ок».

   ```sh
   grep -q '^WORKER_DATABASE_URL=' .env || { [ -n "$(tail -c1 .env)" ] && echo >> .env
     sed -nE 's/^API_(DATABASE|REDIS)_URL=/WORKER_\1_URL=/p' .env >> .env; }
   ```
3. **Значения и секреты владельца — файлом** строк `ИМЯ=значение` ровно с именами «задаёт
   владелец» блока «сервер» `.env.example`: `SITE_DOMAIN`, `WEB_PORT`, `FRONT_SUBNET`,
   `WEB_ADDRESS`, `WORKER_SUBNET`, `NEIGHBOR_HEALTH_URLS`, `ALERT_TELEGRAM_BOT_TOKEN`,
   `ALERT_TELEGRAM_CHAT_ID`,
   `AUDIT_PAGE_LIMITS`, `AUDIT_PAGE_LIMIT_DEFAULT`, `AUDIT_PRIORITY_PAGES_MAX`,
   `AUDIT_COMPETITORS_MAX`, `AUDIT_PARALLEL_DEFAULT`, `AUDIT_PARALLEL_MAX`,
   `AUDIT_SCORE_WEIGHTS`, `AUDIT_SCORE_MIDDLE_SHARE`, `AUDIT_PROFILE_HOSTS`,
   `CRAWL_ECONOMY_PAUSE_SECONDS`, `CRAWL_PAGE_HREFS_MAX`, `AUDIT_FORECAST_URGENT_BASE_SECONDS`,
   `AUDIT_FORECAST_URGENT_PAGE_MS`, `AUDIT_FORECAST_ECONOMY_BASE_SECONDS`,
   `AUDIT_FORECAST_ECONOMY_PAGE_MS`, `REPORT_STOPLIST_HOST_FILE`, `PAGESPEED_API_KEY`.
   Файл с правами 600 кладёт сам владелец из своего терминала —
   `scp -p <файл> <сервер>:<каталог входящих>/`; сессии его каталог секретов не читают.
   Затем, по его слову, ведущая запускает `put-secret` с путём к файлу: строки имён в файле
   сервера заменяются, входящий удаляется. Чужое имя, права шире 600 или файл не из каталога
   входящих — отказ, ничего не тронуто.
   - `WEB_PORT` — свободный порт на петле; `FRONT_SUBNET` — /28 вне пулов докера и чужих сетей;
     `WEB_ADDRESS` — последний адрес узла в ней: докер раздаёт адреса с начала подсети.
   - `WORKER_SUBNET` — подсеть сети `out`, в ней только копии worker: /28 вне пулов докера и чужих
     сетей, если предел копий `AUDIT_PARALLEL_MAX` с двумя запасными адресами в неё помещается
     (адресов копиям в /28 — 13), иначе шире; `check` это сверяет.
   - `NEIGHBOR_HEALTH_URLS` — адреса проверки здоровья чужих стеков на петле через запятую,
     `http://127.0.0.1:<порт>/<путь>`, без учётных данных.
   - Ключи параметров аудита — значения у владельца, в репозитории их нет: без своего ключа api
     и worker в бою не стартуют и называют его. Копий worker — столько, сколько
     `AUDIT_PARALLEL_DEFAULT`: `up` пишет из него наложение копий. Правило оценки
     (`AUDIT_SCORE_WEIGHTS`, `AUDIT_SCORE_MIDDLE_SHARE`), пауза экономного режима
     `CRAWL_ECONOMY_PAUSE_SECONDS`, предел разных `href` страницы `CRAWL_PAGE_HREFS_MAX` и площадки
     профилей бренда `AUDIT_PROFILE_HOSTS` (имена хостов через запятую) — так же: значения у
     владельца, без них worker в бою не стартует, а без правила оценки — и api.
     Четыре ключа прогноза срока `AUDIT_FORECAST_*` — пара на режим; их требуют и api, и worker.
     Значения владелец вписывает до выката: без них ни один из двух не стартует. Перепутанных пар
     старт не заметит: сразу после выката их сверяют командой «Прогноз срока обоих режимов» из
     раздела «Разовые наблюдения».
   - `REPORT_STOPLIST_HOST_FILE` — путь к стоп-листу отчётов на машине, например
     `stoplist.txt` в каталоге мастер-ключа: файл кладёт владелец, хозяин файла — uid 10001, права
     400. Списка ещё нет — `/dev/null`: worker работает, файлы отчётов не выходят. Как заменить
     список и что говорит worker — `README.md` корня, «Файл XLS».
   - `PAGESPEED_API_KEY` — ключ PageSpeed Insights, только у worker. Заводится в проекте Google без
     оплаты и с ограничением «только PageSpeed Insights API»: утёкший ключ без ограничения открыл бы
     платные API проекта. Старт worker ключа не требует — без него замеры скорости закрываются
     строкой «ключ не задан», — но `check` без значения красный: так о ключе не забудут. Ключ,
     заданный в настройках сервиса, главнее этого.
   - На сервере, где `env-init` прошёл до ключей подсети worker, параметров аудита, правила оценки,
     обхода, срока, стоп-листа и замера скорости, их строк в файле нет, и `put-secret` такие имена не
     вносит. Сначала их дописывают заглушками — команда ниже, — затем значения вносит `put-secret` файлом
     владельца.
     До того `check` называет их красной строкой, без значений.

     ```sh
     for name in WORKER_SUBNET AUDIT_PAGE_LIMITS AUDIT_PAGE_LIMIT_DEFAULT AUDIT_PRIORITY_PAGES_MAX \
       AUDIT_COMPETITORS_MAX AUDIT_PARALLEL_DEFAULT AUDIT_PARALLEL_MAX \
       AUDIT_SCORE_WEIGHTS AUDIT_SCORE_MIDDLE_SHARE AUDIT_PROFILE_HOSTS \
       CRAWL_ECONOMY_PAUSE_SECONDS CRAWL_PAGE_HREFS_MAX AUDIT_FORECAST_URGENT_BASE_SECONDS \
       AUDIT_FORECAST_URGENT_PAGE_MS AUDIT_FORECAST_ECONOMY_BASE_SECONDS \
       AUDIT_FORECAST_ECONOMY_PAGE_MS REPORT_STOPLIST_HOST_FILE PAGESPEED_API_KEY; do
       grep -q "^$name=" .env && continue
       [ -n "$(tail -c1 .env)" ] && echo >> .env
       echo "$name=CHANGE_ME" >> .env
     done
     ```
4. **Копии у владельца.** Без файла окружения и мастер-ключа данные не вернуть: в файле — пароли
   ролей базы, мастер-ключом зашифрованы ключи сервисов. `.env` и `master.key` владелец переносит
   к себе сам — `scp` из своего терминала — и хранит у себя; сессии их не читают и не переносят,
   в чатах, письмах и репозитории их нет.
5. **`deploy.py check`** — строка на тему: файл окружения, образы, пары «пароль — адрес», имена,
   порт, подсеть, ресурсы, журнал, снимок чужих стеков — «ок», отказ с причинами или названное
   исключение («образов ещё нет — первый выкат»). Код не 0 — отказ хоть в одной строке:
   поправить и снова. «Журнал» — сокет journald `/run/systemd/journal/socket`: боевое наложение
   пишет журналы им, без него старт падает; нет сокета — «journald не принимает записи: сокета
   нет».
   «Сверить» — порт или подсеть из чужого файла compose не прочитаны: переменная без умолчания,
   тег, якорь или список в несколько строк; сверить руками. Памяти после наших пределов нужно
   не меньше 10 ГБ, места в каталоге докера и в корне копий — не меньше 20 ГБ.
6. **`wall`** — правила хоста для сети worker: без них `up` отказывает «правил хоста нет». Раздел
   «Правила хоста для сети worker».
7. **`last`** — последний журнал хода и идёт ли выкат.

## Выкат — команда `up`

```sh
python3 -I deploy/deploy.py up <SHA> --backend-digest <дайджест> --web-digest <дайджест> \
  --browser-digest <дайджест>
```

`up` сверяет полный SHA, дайджесты из итога публикации, дерево на SHA и адрес `origin`, снимает
копию базы, пишет строки образов в файл сервера, поднимает db и redis, сводит роли, проходит
разовым migrate и поднимает стек, кладёт снимок выката чужих стеков и сверяет стек той же сверкой,
что `verify`, в своём замке; конец — «стек поднят, сверка — ок», в строке истории «выкат» — ревизия
базы. Сверка красная — «стек поднят, сверка красная: <темы>», код 1 и строка истории «отказ»:
стек не снимается и не откатывается, разбор — по строкам сверки. На сервере — после всей 6в,
по памятке выката.

Служба браузера `browser` — без сети, самоподъёма у неё нет. `up` достаёт её профиль seccomp из
скачанного образа созданным, но не запущенным контейнером, сверяет отпечаток и кладёт файл
`deploy/browser/seccomp.json` в клон; чужой отпечаток — отказ до подъёма. После стека `up`
поднимает службу с новым ключом поколения и ставит единицу сброса — файлы
`ai-geo-audit-render-reset.path` и `.service` в `/etc/systemd/system`, `systemctl enable --now`;
не включена или не запущена — отказ с командой разбора `systemctl status
ai-geo-audit-render-reset.path`. Ход сбросов — `journalctl -u ai-geo-audit-render-reset.service`.
Ручной `docker compose up` службу не поднимет: ключ поколения даёт только выкат или сброс.

Копий worker — столько, сколько `AUDIT_PARALLEL_DEFAULT` файла сервера: `up` пишет из него
наложение `.deploy/copies.yml` и зовёт compose третьим файлом с ним. Ручной `docker compose` —
только тем же набором файлов, что у `deploy.py`: основной, боевое наложение и наложение копий;
без него worker сойдёт к одной копии.

## Сверка — команда `verify`

```sh
python3 -I deploy/deploy.py verify
```

`verify` только читает: здоровье, migrate, образы, ревизия, режим, окружение, порты, дерево и
чужие стеки против снимка выката, что кладёт `up`, — строка на сверку; итог — «сверено строк: 9,
красных: N». Красная — код 1 и «сверка красная: <темы> — нужен `up` или разбор». Значений в
строках нет: имена, сервисы и пути. Во время чужого `up` — отказ сразу: замок общий. У worker
сверка судит каждую копию — метки `worker-N` — и их число против наложения копий: «как
задано», меньше или больше заданного — без чисел.

## Выкат по шагам

SHA и дайджесты — из итога джобы публикации на main: строка на образ, `<путь>@<дайджест>`.
Метка `:<SHA>` в реестре перезаписывается: перезапуск публикации того же SHA даёт новые
дайджесты, и прежний итог с меткой уже не сходится — `up` откажет на сверке. Дайджесты — из итога
последнего прогона публикации этого SHA. Выкат на сервер — только словом владельца.

Строк в итоге три: backend, web и browser — `up` берёт все. Отправка сорвалась посреди — джоба
красная, дайджестов в итоге нет ни у одного образа, хотя часть из них уже в реестре: выкатывать
нечего, перезапустить джобу.
Красная сборка или тесты browser держат публикацию всех трёх, и срочную правку backend или web
тоже: случайный сбой — перезапустить джобу, повторился — чинить образ browser.

```sh
cd /srv/ai-geo-audit
git fetch origin
git checkout --detach <SHA>
tmux new -d -s ai-geo-audit-up python3 -I deploy/deploy.py up <SHA> \
  --backend-digest <дайджест backend> --web-digest <дайджест web> \
  --browser-digest <дайджест browser>
python3 -I deploy/deploy.py last
python3 -I deploy/deploy.py verify
```

1. **`git checkout --detach`** — дерево на SHA выката: `up` сверяет `HEAD` с SHA и чистоту дерева,
   иначе отказ с этой же командой.
2. **`up` под `tmux`** — обрыв связи выкат не роняет. Пока он идёт, `last` отвечает «идёт выкат»;
   конец — «стек поднят, сверка — ок» или красная сверка с темами. Со второго выката — до `up` во
   втором сеансе запись выходов копий worker, раздел «Наблюдение после выката — копии worker»:
   после `up` их уже не снять.
3. **`verify`** — та же сверка ещё раз, только чтение. Обрыв посреди `up` — повтор той же
   команды доводит выкат; метку «идёт выкат» снимает повтор.
4. **Возврат к прежнему образу** — сначала прежняя редакция справочника, потом образ: порог в
   месяцах образ без этой единицы не прочтёт.

## Прокси хоста

На сервер — только словом владельца и после зелёного стенда прокси в джобе `stack`: он проводит эти
же команды на настоящем nginx. Двух ходов стенд не видит, на сервере они пойдут впервые: выпуск
сертификата — у стенда он свой, готовый — и `proxy forget-password`.

До начала: стек поднят (`up`), имя сайта указывает на машину, порты 80 и 443 открыты, у nginx машины
на обоих портах есть сервер по умолчанию. nginx общий с чужими сайтами: каждая команда сверяет его
конфиг до записи и после, при сбое возвращает прежнее, а чужое только читает.

```sh
cd /srv/ai-geo-audit
python3 -I deploy/deploy.py proxy password
python3 -I deploy/deploy.py cert
python3 -I deploy/deploy.py proxy install
python3 -I deploy/deploy.py verify --proxy
```

1. **`proxy password`** — один пароль на весь сайт: хеш — в файле паролей nginx, открытый текст — в
   `/etc/ai-geo-audit/site-password`, права 600; в выводе значения нет. Владелец забирает файл сам,
   `scp` из своего терминала. Второй запуск — отказ. Пароль ушёл не туда — `proxy password
   --replace`: прежний больше не входит, новый — снова владельцу.
2. **`cert`** — первый сертификат на имя сайта: прокси встаёт одним обычным портом, затем пробный
   выпуск, выпуск и пробное продление. Сертификат уже есть — строка со сроком, больше ничего. Отказ
   до любого шага — решение владельца: общие крючки certbot (флаг `--allow-directory-hooks`), ключи
   общего `cli.ini` (`--allow-shared-cli`), учётка ACME не одна (`--account <номер>`). Выпуск не
   прошёл — обычный порт остаётся и ведёт на https, где сайта ещё нет: повтор `cert` или `proxy
   rollback`.
3. **`proxy install`** — порт TLS с паролем; конец — «прокси установлен; чужих сайтов: N, коды те
   же». Отказ до записи ничего не меняет, сбой после неё возвращает прежний файл. Обрыв посреди, и
   во время сверки чужих сайтов тоже, — повтор той же команды: она начнёт с прежнего состояния.
   «Прежнее не вернулось» — чужие сайты и без нашего блока отвечают не так, как до установки: сразу
   смотреть nginx машины. «Откат не загружен» — чужие сайты отвечают иначе, а прежнее до nginx не
   дошло: повторить `proxy rollback`. «Молчат на порту TLS: N» — эти сайты сверка не видит: открыть
   их самим.
4. **`verify --proxy`** — к сверке `verify` строка на каждую пробу прокси, с самой машины, до двух
   минут. Красное — разбор по строке; «не проверено» и «предупреждение» — с причиной, но не красное.
   Пробы с паролем идут, пока открытый текст на месте. «Заголовки — через N с» — срок чужого сервера
   по умолчанию на порту TLS, обычно 60 с: наш блок его не меняет. Дольше 63 с — «предупреждение»:
   до web и api такой запрос не дошёл, но соединение nginx он держит; смотреть у того сервера
   `client_header_timeout`. Повторять после каждого `proxy install`, после обновления
   пакета nginx и раз в неделю: срок сертификата больше никто не сторожит, меньше 14 дней — красное.
5. **`proxy forget-password`** — только когда владелец сказал, что пароль у него: открытый текст
   снят, вход не меняется. Раньше — пароль не прочесть, нужен новый (`proxy password --replace`).

```sh
python3 -I deploy/deploy.py proxy forget-password
```

Откат — одной командой: прежний файл прокси на месте. После первой установки прежнего нет —
команда снимает всё своё, и сайт из сети недоступен; сертификат остаётся, но без прокси не
продлевается. Чужие сайты сверяются с замером до отката: если наш блок ломал один из них,
«ответили иначе» скажет и о том, что он вернулся; открыть его самим.

```sh
python3 -I deploy/deploy.py proxy rollback
```

## Смена пароля роли сервиса

Пара — пароль роли `audit_app` у db и адреса api и worker с ним. Команда ниже правит в файле
сервера все три строки разом: новый пароль — 48 знаков hex, как у `env-init`; значений нет ни в
выводе, ни в аргументах; файл — целиком через временный и переименование, права 600. Пароля нет
или он в адресе не ровно раз — отказ, файл прежний.

```sh id=password-app
python3 -I - <<'EOF'
import os, secrets
names = ("POSTGRES_APP_PASSWORD", "API_DATABASE_URL", "WORKER_DATABASE_URL")
rows = open(".env", encoding="utf-8").read().splitlines(keepends=True)
found = {n: v.rstrip("\n") for n, s, v in (r.partition("=") for r in rows) if s and n in names}
old = found.get(names[0], "")
if len(old) < 12 or any(found.get(n, "").count(old) != 1 for n in names[1:]):
    raise SystemExit("пары роли сервиса нет — пароль в адресе не ровно раз; файл прежний")
new = secrets.token_hex(24)


def swap(row):
    name = row.partition("=")[0]
    if name == names[0]:
        return f"{name}={new}\n"
    return row.replace(old, new) if name in names else row


tmp = f".env.{os.getpid()}.tmp"
try:
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("".join(swap(row) for row in rows))
    os.replace(tmp, ".env")
finally:
    if os.path.exists(tmp):
        os.unlink(tmp)
print("пара роли сервиса: пароль и адреса api и worker — новые")
EOF
python3 -I deploy/deploy.py check
```

Затем `up` того же SHA (раздел «Выкат по шагам»). `check` — «пары «пароль — адрес»: ок». `up`
снимает копию, пересоздаёт db с новым паролем в окружении, скрипт ролей ставит его роли, api и
копии worker пересоздаются с новым адресом; migrate ходит своей ролью и не пересоздаётся. Прежний
адрес больше не входит — `28P01`.

## Восстановление копии — только словом владельца

Копии `up` — `/srv/ai-geo-audit-backups/predeploy/<имя>/`: `db.dump`, рядом `revision` —
ревизия базы, `version` — SHA выката и образы, с которыми база работала. Владелец называет копию;
снос тома необратим, поэтому сначала — копия нынешней базы той же командой, что у `up`. Паролей
ролей в копии нет: роли с паролями файла сервера ставит скрипт ролей.

```sh id=compose
cd /srv/ai-geo-audit
dc() { docker compose --project-name ai-geo-audit --file docker-compose.yml \
  --file docker-compose.prod.yml --file .deploy/copies.yml "$@"; }
```

```sh id=restore-keep
(umask 077; dc exec -T db sh -c \
  'exec pg_dump -Fc --lock-wait-timeout=10s -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
  > "/srv/ai-geo-audit-backups/before-restore-$(date -u +%Y%m%dT%H%M%SZ).dump")
```

```sh id=restore-stop
dc stop api worker
dc rm --stop --force db
docker volume rm ai-geo-audit_db-data
```

```sh id=restore-db
dc up -d --no-deps --wait db
```

```sh id=restore-load
dc exec -T db sh -c 'exec pg_restore --exit-on-error -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
  < <копия>/db.dump
```

1. Копия нынешней базы — код 0; база уже не читается — дальше только словом владельца.
2. db на пустом томе: образ заводит суперпользователя и роли скриптом ролей.
3. `pg_restore` суперпользователем — код 0; таблицы — снова у роли миграций, как в копии.
4. Затем `up` того же SHA: скрипт ролей, migrate, подъём api и worker и сверка — его шаги. Копия
   старше кода — migrate доводит её ревизию до кода; копия новее кода — это откат, не этот рецепт.

## Разовые наблюдения

Готовые команды с ожидаемым выводом — после выката, из корня сервиса, с `dc` из раздела выше.
Подменённое значение — только этому разовому контейнеру: окружением команды и `-e ИМЯ` без
значения, в строке процесса его нет. В выводе отказа нет ни `Traceback`, ни подменённого
значения; ожидаемые строки идут подряд, прочие строки докера — не в счёт. База — движком сервиса
из контейнера api, код — в самой команде.

Разовый старт api с заглушкой секрета подписи:

```sh id=observe-api-stub
JWT_SECRET='CHANGE_ME' dc run --rm -T --no-deps -e JWT_SECRET api  # pragma: allowlist secret
```

```text id=observe-api-stub code=!0
Процесс «api» не стартует в боевом режиме:
  JWT_SECRET — стоит заглушка из .env.example — подпись пропусков: openssl rand -hex 32
```

Разовый старт migrate с заглушкой адреса базы:

```sh id=observe-migrate-stub
stub='postgresql+asyncpg://audit_migrate:CHANGE_ME@db:5432/audit'  # pragma: allowlist secret
DATABASE_URL="$stub" dc run --rm -T --no-deps -e DATABASE_URL migrate
```

```text id=observe-migrate-stub code=!0
Процесс «migrate» не стартует в боевом режиме:
  DATABASE_URL — стоит заглушка из .env.example — подключение
```

Разовый migrate с негодной настройкой ожидания замка:

```sh id=observe-migrate-lock-wait
MIGRATION_LOCK_WAIT_SECONDS='abc' dc run --rm -T --no-deps -e MIGRATION_LOCK_WAIT_SECONDS migrate
```

```text id=observe-migrate-lock-wait code=!0
Процесс «migrate» не стартует, негодные настройки:
  MIGRATION_LOCK_WAIT_SECONDS — Input should be a valid integer, unable to parse string as an integer
```

Разовый migrate с паролем базы короче 12 знаков:

```sh id=observe-migrate-short-password
short='postgresql+asyncpg://audit_migrate:short-pw-11@db:5432/audit'  # pragma: allowlist secret
DATABASE_URL="$short" dc run --rm -T --no-deps -e DATABASE_URL migrate
```

```text id=observe-migrate-short-password code=!0
Процесс «migrate» не стартует в боевом режиме:
  DATABASE_URL — пароль базы короче 12 знаков
```

Два migrate разом — оба код 0:

```sh id=observe-migrate-twice
dc run --rm -T --no-deps migrate & one=$!
dc run --rm -T --no-deps migrate & two=$!
wait "$one"; first=$?; wait "$two"; second=$?
echo "migrate разом: коды $first и $second"
[ "$first" = 0 ] && [ "$second" = 0 ]
```

```text id=observe-migrate-twice code=0
migrate разом: коды 0 и 0
```

Сверка моделей и базы из образа:

```sh id=observe-alembic-check
dc run --rm -T --no-deps migrate alembic check
```

```text id=observe-alembic-check code=0
No new upgrade operations detected.
```

Ревизия, соединения api, соединения задач worker и пояс сеанса — движком сервиса из контейнера
api. Задача worker ходит в базу своим движком `ai-geo-audit:task` и закрывает его в конце: на
пустой очереди таких соединений нет.

```sh id=observe-database
dc exec -T api python - <<'EOF'
import asyncio
from sqlalchemy import text
from ai_geo_audit.storage import build_engine

ASK = {
    "rows": "SELECT count(*) FROM alembic_version",
    "api": "SELECT count(*) FROM pg_stat_activity WHERE application_name = 'ai-geo-audit:api'",
    "task": "SELECT count(*) FROM pg_stat_activity WHERE application_name = 'ai-geo-audit:task'",
    "zone": "SHOW timezone",
}


async def main() -> int:
    engine = build_engine("observe")
    async with engine.connect() as db:
        got = {key: (await db.execute(text(sql))).scalar_one() for key, sql in ASK.items()}
    await engine.dispose()
    print(f"строк alembic_version: {got['rows']}")
    many = "не больше 10" if got["api"] <= 10 else f"{got['api']} — больше 10"
    print(f"соединений ai-geo-audit:api: {many}")
    print(f"соединений ai-geo-audit:task: {got['task']}")
    print(f"пояс сеанса: {got['zone']}")
    good = got["rows"] == 1 and got["api"] <= 10 and got["task"] == 0 and got["zone"] == "UTC"
    return 0 if good else 1


raise SystemExit(asyncio.run(main()))
EOF
```

```text id=observe-database code=0
строк alembic_version: 1
соединений ai-geo-audit:api: не больше 10
соединений ai-geo-audit:task: 0
пояс сеанса: UTC
```

Разовый старт worker с заглушкой адреса базы. Очередь у разовой копии — неотвечающий адрес на
петле контейнера: пропусти проверка старта заглушку, копия не возьмёт ждущие аудиты из настоящей
очереди, а откажет «очередь не ответила».

```sh id=observe-worker-stub
stub='postgresql+asyncpg://audit_app:CHANGE_ME@db:5432/audit'  # pragma: allowlist secret
silent='redis://:observe-stub-queue-0123@127.0.0.1:1/0'  # pragma: allowlist secret
DATABASE_URL="$stub" REDIS_URL="$silent" \
  dc run --rm -T --no-deps -e DATABASE_URL -e REDIS_URL worker
```

```text id=observe-worker-stub code=!0
Процесс «worker» не стартует в боевом режиме:
  DATABASE_URL — стоит заглушка из .env.example — подключение
```

Прогноз срока обоих режимов при пределе страниц по умолчанию, в секундах. Ожидаемых чисел здесь
нет: значения ключей — у владельца, с его расчётом и сверяют. Срочный и экономный поменялись
местами — перепутаны пары ключей в файле сервера. Вывод остаётся в терминале.

```sh
dc exec -T api python - <<'EOF'
from ai_geo_audit import config
from ai_geo_audit.audits import forecast
from ai_geo_audit.audits.models import AuditMode

pages = config.need(config.audit, "page_limit_default")
for mode in AuditMode:
    print(mode.value, forecast.seconds(mode, pages))
EOF
```

Мягкий перезапуск копий worker по одной: `docker restart` с пределом остановки из файла compose.
Блок — в скобках: отказ не закрывает оболочку. По шагам:

1. Копия worker читает, без уборки, задачи в работе и ждущие в очереди аудитов: перезапуск занятой
   копии остановил бы аудит на границе шага. Не ноль или счёт не прочитан — красное, ни одна копия
   не перезапущена. Счёт читается один раз: аудит, поставленный до конца цикла, копия может прервать
   на границе шага.
2. Список — все копии стека, и остановленные, без разовых контейнеров. Лежащую копию блок поднимет,
   но красным: мягкого выхода у неё нет. Копий нет — красное.
3. У каждой копии — событие докера `die` с кодом 0 и одна запись «воркер: остановлен» в её журнале,
   по Id копии и с секунды её перезапуска. Окно событий кончается на секунду позже «сейчас»: команда
   кончается сама, а выход в последнюю секунду в окно попадает. Выходы прежних `up` не судятся:
   события докер отдаёт не за всё время.
4. Перезапуск не удался или цикл прерван (Ctrl-C, и на чтении исхода тоже) — остальные копии блок
   не трогает и называет.
5. После всех перезапусков каждая копия должна снова слушать очередь: её старт ждём в журнале раз в
   секунду, до 30 раз. Не поднялась — красное «k из n»: посмотреть `dc ps -a worker` и её журнал.
   Упала одна — аудиты берут оставшиеся; при общей причине — Redis или файл мастер-ключа — лягут
   все: блок перезапускает следующую, не дождавшись прежней. Файл сервера причиной не будет: его
   правка доходит до копий только через `up`.

```sh id=observe-worker-exits
(
busy=$(dc exec -T worker python - <<'EOF'
from redis import Redis
from rq import Queue
from rq.registry import StartedJobRegistry

from ai_geo_audit import config
from ai_geo_audit.queue.contract import QUEUE_NAME

url = config.storage.redis_url.get_secret_value()
with Redis.from_url(url, socket_timeout=10) as client:
    started = StartedJobRegistry(QUEUE_NAME, connection=client).get_job_count(cleanup=False)
    waiting = Queue(QUEUE_NAME, connection=client).count
print(f"задач в работе: {started}, ждут в очереди: {waiting}")
EOF
)
echo "${busy:-задачи копий worker не прочитаны}"
if [ "$busy" != "задач в работе: 0, ждут в очереди: 0" ]; then
  echo "перезапуск копий не делаю"
  exit 1
fi
copies=$(docker ps -aq --no-trunc --filter label=com.docker.compose.project=ai-geo-audit \
  --filter label=com.docker.compose.service=worker --filter label=com.docker.compose.oneoff=False)
all=0; soft=0; said=0; marks=""; stuck=""; left=""; cut=""
trap 'cut=да' INT
for id in $copies; do
  if [ -n "$stuck" ]; then left="$left $id"; continue; fi
  since=$(date -u +%s)
  marks="$marks $id@$since"
  if ! docker restart "$id" >/dev/null; then stuck=$id; continue; fi
  code=$(docker events --since "$since" --until "$(( $(date -u +%s) + 1 ))" \
    --filter "container=$id" --filter event=die --format '{{.Actor.Attributes.exitCode}}')
  stops=$(journalctl -t ai-geo-audit-worker "CONTAINER_ID_FULL=$id" --since "@$since" -o cat \
    --no-pager | grep -c 'воркер: остановлен')
  all=$((all + 1))
  if [ "$code" = 0 ]; then soft=$((soft + 1)); fi
  if [ "$stops" = 1 ]; then said=$((said + 1)); fi
  if [ -n "$cut" ]; then stuck=$id; fi
done
trap - INT
if [ -n "$stuck" ]; then
  echo "копия $stuck: перезапуск или чтение исхода не удались или прерваны — остальные не трогаю"
  echo "не перезапускались:${left:- нет}"
  exit 1
fi
reads=0
while :; do
  back=0
  for mark in $marks; do
    starts=$(journalctl -t ai-geo-audit-worker "CONTAINER_ID_FULL=${mark%@*}" \
      --since "@${mark#*@}" -o cat --no-pager | grep -c 'воркер: слушаю очередь')
    if [ "$starts" -gt 0 ]; then back=$((back + 1)); fi
  done
  reads=$((reads + 1))
  if [ "$back" = "$all" ] || [ "$reads" -ge 30 ]; then break; fi
  sleep 1
done
zero=$([ "$all" -gt 0 ] && [ "$soft" = "$all" ] && echo все || echo "$soft из $all")
once=$([ "$all" -gt 0 ] && [ "$said" = "$all" ] && echo все || echo "$said из $all")
live=$([ "$all" -gt 0 ] && [ "$back" = "$all" ] && echo все || echo "$back из $all")
echo "копии worker с кодом выхода 0 после мягкого перезапуска: $zero"
echo "копии worker с одной записью «воркер: остановлен»: $once"
echo "копии worker снова слушают очередь: $live"
[ "$zero" = все ] && [ "$once" = все ] && [ "$live" = все ]
)
```

```text id=observe-worker-exits code=0
задач в работе: 0, ждут в очереди: 0
копии worker с кодом выхода 0 после мягкого перезапуска: все
копии worker с одной записью «воркер: остановлен»: все
копии worker снова слушают очередь: все
```

Затем — и после зелёного, и после красного или обрыва — `python3 -I deploy/deploy.py verify`: он
судит число копий и их здоровье и ловит копию, которая записала «слушаю очередь» и упала, и лежащую.

Журнал копий worker за последние 2 ч. У каждой нынешней копии — по её Id — старт и звонок на старте
без сбоя. Звонок идёт на каждый старт копии, а его задачу берёт любая слушающая копия, поэтому исход
звонка на пустой очереди — «в очереди нет ждущих аудитов» — считается по всем копиям: таких строк не
меньше, чем стартов за то же окно. Исход после недавнего старта пишется не сразу: журнал
перечитывается раз в секунду, до 30 раз. Реестр упавших задач rq читает копия worker, без уборки:
наблюдение в Redis не пишет.

```sh id=observe-worker-journal
all=0; started=0; missed=0
for id in $(dc ps -q worker); do
  log=$(journalctl -t ai-geo-audit-worker "CONTAINER_ID_FULL=$id" --since '2 hours ago' -o cat \
    --no-pager)
  all=$((all + 1))
  if printf '%s\n' "$log" | grep -q 'воркер: слушаю очередь'; then started=$((started + 1)); fi
  missed=$((missed + $(printf '%s\n' "$log" | grep -c 'воркер: звонок на старте не прошёл')))
done
reads=0
while :; do
  log=$(journalctl -t ai-geo-audit-worker --since '2 hours ago' -o cat --no-pager)
  starts=$(printf '%s\n' "$log" | grep -c 'воркер: слушаю очередь')
  idle=$(printf '%s\n' "$log" | grep -c 'задача аудита: в очереди нет ждущих аудитов')
  reads=$((reads + 1))
  if [ "$idle" -ge "$starts" ] || [ "$reads" -ge 30 ]; then break; fi
  sleep 1
done
whole=$([ "$all" -gt 0 ] && [ "$started" = "$all" ] && echo все || echo "$started из $all")
enough=$([ "$idle" -ge "$starts" ] && echo да || echo "нет — $idle при стартах $starts")
echo "копии worker со стартом за 2 ч: $whole"
echo "звонок на старте не прошёл: $missed"
echo "исходов «в очереди нет ждущих аудитов» не меньше стартов: $enough"
registry=$(dc exec -T worker python - <<'EOF'
from redis import Redis
from rq.registry import FailedJobRegistry

from ai_geo_audit import config
from ai_geo_audit.queue.contract import QUEUE_NAME

url = config.storage.redis_url.get_secret_value()
with Redis.from_url(url, socket_timeout=10) as client:
    failed = FailedJobRegistry(QUEUE_NAME, connection=client).get_job_count(cleanup=False)
print(f"упавших задач в реестре: {failed}")
EOF
)
echo "$registry"
[ "$whole" = все ] && [ "$missed" = 0 ] && [ "$enough" = да ] \
  && [ "$registry" = "упавших задач в реестре: 0" ]
```

```text id=observe-worker-journal code=0
копии worker со стартом за 2 ч: все
звонок на старте не прошёл: 0
исходов «в очереди нет ждущих аудитов» не меньше стартов: да
упавших задач в реестре: 0
```

## Наблюдение после выката — копии worker

`up` пересоздаёт копии worker по очереди: каждой — сигнал остановки и до 90 с на мягкий выход.
Старых контейнеров после `up` нет — код выхода копии дают события докера, запись «воркер:
остановлен» — её журнал в journald. События снимают не после `up`, а во время него: докер держит в
памяти только последние 256 событий, и проверки здоровья копий вытесняют выходы за минуты. Команда —
во втором сеансе, до `up`, без конца окна; файл — вне клона: лишний файл в клоне `verify` назовёт
красным. Отбор — теми же метками, что в блоке перезапуска: у разовой проверки конфига внутри `up`
метка сервиса та же, и без `oneoff=False` её код 0 попал бы в счёт копий. У первого выката прежних
копий нет — снимать нечего.

```sh
docker events --filter event=die --filter label=com.docker.compose.project=ai-geo-audit \
  --filter label=com.docker.compose.service=worker --filter label=com.docker.compose.oneoff=False \
  --format '{{.Actor.Attributes.name}} {{.Actor.Attributes.exitCode}}' > ~/worker-exits.txt
```

После `up` — Ctrl-C во втором сеансе; затем коды копий и их записи. Начало и конец окна журнала — по
строкам хода `up`, время UTC: `ГГГГ-ММ-ДД ЧЧ:ММ:СС UTC`.

```sh
cat ~/worker-exits.txt
journalctl -t ai-geo-audit-worker --since '<начало>' --until '<конец>' -o cat --no-pager \
  | grep -c 'воркер: остановлен'
rm ~/worker-exits.txt
```

Ждём строку с кодом 0 у каждой прежней копии и столько же записей «воркер: остановлен».

Пик памяти копий — после первого аудита на сервере: счёт ядра с подъёма копии, следующий `up` его
обнуляет. Лимит копии — 384 МиБ, ждём не больше 336:

```sh
docker ps -q --filter label=com.docker.compose.project=ai-geo-audit \
  --filter label=com.docker.compose.service=worker \
  | while read -r id; do docker exec "$id" cat /sys/fs/cgroup/memory.peak < /dev/null; done \
  | awk '{ printf "пик копии worker: %.0f МиБ%s\n", $1 / 1048576,
      ($1 > 336 * 1048576 ? " — выше 336" : "") }'
```

По строке на копию. Выше 336 — записать число и размер карт сайта этого аудита и сказать ведущей:
до лимита меньше 48 МиБ, а у лимита ядро снимает процесс копии.

## Сети стека и выход worker

Сети проекта — `ai-geo-audit_data` и `ai-geo-audit_front` без выхода наружу, `ai-geo-audit_edge`
у web и `ai-geo-audit_out` у копий worker: выход наружу — только у web и worker. Почему так, что
стережёт выход worker и какие у него секреты — README корня, «Стек compose и оракул». Сеть `out`
заводит `up`, копии worker пересоздаются уже в ней.

Маршрут наружу после `up`: у worker есть, у api нет. Соединение UDP пакета не шлёт и судит только
маршрут ядра; ждём «worker: маршрут наружу есть» и «api: ENETUNREACH» — сразу, без ожидания:

```sh
for name in worker api; do
  printf '%s: ' "$name"
  docker exec "ai-geo-audit-$name-1" python -c 'import errno, socket
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
try:
    s.connect(("192.0.2.86", 80))
    print("маршрут наружу есть")
except OSError as error:
    print(errno.errorcode.get(error.errno or 0, error))'
done
```

Ответ сайта — живой шаг ведущей после `up`: из копии worker — чтение robots.txt известного сайта,
исход «прочитан» или «недоступен».

Откат на ревизию без сети `out` может её оставить (без пробы): без контейнеров она ничего не
открывает. Снять — после зелёной `verify`: `docker network rm ai-geo-audit_out`. Сеть, к которой
подключена копия worker, докер не снимает: значит, откат до worker не дошёл — разбор по `verify`.

## Правила хоста для сети worker

Адреса внутри сети worker закрыты дважды: защитой исходящих запросов в его процессе и правилами на
машине. Взломанный процесс обойдёт первую, вторую — нет.

```sh
python3 -I deploy/deploy.py wall
python3 -I deploy/deploy.py wall-check
```

`wall` запускает ведущая от root: до первого `up`, после смены `WORKER_SUBNET` и когда `up` или
тревога говорят «правил хоста нет». Повтор безвреден. Шаг сверяет подсеть с чужими сетями, ставит
набор одним вызовом `iptables-restore --noflush` — целиком или никак, — записывает подсеть в
`wall.json` каталога мастер-ключа и включает юниты из `deploy/systemd/`.

Пакетам из `WORKER_SUBNET` закрыто:

- сама машина, все её адреса и порты — цепочка `AIGEO-WORKER-IN`, в неё первым правилом ведёт
  `INPUT`;
- частные сети, адреса провайдеров, метаданные облака, служебные, испытательные, групповые и
  резерв, с ними чужие контейнеры и их порты — цепочка `AIGEO-WORKER-FWD`, в неё первым правилом
  ведёт `DOCKER-USER`.

Протокол в правилах не назван — закрыты все. Ответ — `icmp-admin-prohibited`: процесс видит «нет
маршрута», а не «порт закрыт». Чужие правила — ufw, fail2ban, докера — шаг не трогает.

- **Резолвер на внутреннем адресе.** До шага посмотреть, куда ходит докер:
  `cat /run/systemd/resolve/resolv.conf`, а нет файла — `/etc/resolv.conf`. Адреса публичные —
  ничего не нужно. Внутренние — `wall --resolvers <адрес>,<адрес>`: им открыт только порт 53,
  UDP и TCP; без этого обход потеряет имена. Повтор без флага исключение помнит, `--resolvers ""` —
  снимает.
- **Перезагрузка и докер.** Юнит `ai-geo-audit-wall.service` ставит набор до старта докера, по
  `wall.json`. Перезапуск докера правил не снимает.
- **Сверка.** Таймер `ai-geo-audit-wall-check.timer` раз в 15 минут зовёт `wall-check`: стены нет —
  тревога в Telegram, одна на пропажу, вернулась — «восстановлено». Причина —
  `journalctl -u ai-geo-audit-wall-check`. Копия worker проверяет стену сама на старте. Правила
  стоят, а у сети `ai-geo-audit_out` другая подсеть — тоже тревога: повторить `up`. Докер не
  ответил — строка в журнале, без тревоги.
- **«До перехода … стоит разрешение».** Чужое правило встало раньше нашего и пропускает worker мимо
  стены. Повтор `wall` возвращает её на первое место; повторяется — искать, кто ставит правило.
- **Смена подсети.** Новая — `put-secret`, затем `wall` и сразу `up`: между ними worker работает в
  прежней сети, а правила стоят уже для новой.
- **Снять.** `wall --off` убирает свои цепочки, переходы, юниты и запись; после этого `up`
  отказывает, пока `wall` не пройдёт снова. «Юниты остались» — правила уже сняты, юнит снять
  руками: `systemctl disable --now <юнит>`.

Чего правила не закрывают:

- сеть `edge` у web: выход наружу есть, правил хоста у неё нет — web чужих адресов не запрашивает;
- сайт на этой же машине: её публичный адрес закрыт, и обходу такой сайт недоступен; сайт только с
  IPv6 — тоже: IPv6 у сети `out` выключен;
- секреты worker: правила закрывают путь внутрь, а не наружу;
- адрес worker в сети `data`: у моста этой сети адреса машины нет, соединиться через него не с чем,
  но пакет без ответа с этого адреса через `out` правила не увидят.

Живая проверка из копии worker, мимо защиты в процессе, — ждём «стена хоста стоит»:

```sh
docker exec ai-geo-audit-worker-1 python -m ai_geo_audit.worker.wall
```
