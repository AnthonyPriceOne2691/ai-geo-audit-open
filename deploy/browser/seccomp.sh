#!/usr/bin/env bash
# Профиль seccomp службы browser (К6) до сборки образа: исходный профиль Docker по тегу — по адресу
# из `deploy/seccomp_browser.py`, предел времени; сборка сверяет отпечаток исходного и кладёт
# собранный в `deploy/browser/seccomp.json`. Отпечаток чужой — профиля нет, шаг красный.
# Запуск из корня репозитория: seccomp.sh <файл для исходного>
set -euo pipefail
source_file="${1:?файл для исходного профиля}"
url="$(python3 -I -B deploy/seccomp_browser.py --url)"
curl --fail --silent --show-error --location --max-time 60 --output "$source_file" "$url"
python3 -I -B deploy/seccomp_browser.py "$source_file" deploy/browser/seccomp.json
