#!/usr/bin/env bash
# Проба к подъёму: блок «снять всё» из чек-листа — дословно, затем что осталось; повторный подъём и блок ещё раз.
set -u
P=ai-geo-audit; D="python3 -I deploy/deploy.py"; RED=0
bad() { echo "КРАСНОЕ: $*"; RED=$((RED + 1)); }
ours() { docker ps -a --filter label=com.docker.compose.project=$P --format '{{.Names}}'; }
state() {
  echo "== $1"; echo "контейнеры: $(ours | sort | tr '\n' ' ')"; echo "сети: $(docker network ls --format '{{.Name}}' | grep "^$P" | sort | tr '\n' ' ')"
  echo "тома: $(docker volume ls --format '{{.Name}}' | grep "^$P" | sort | tr '\n' ' ')"; echo "правил AIGEO: $(iptables -S | grep -c AIGEO) / ip6: $(ip6tables -S 2>/dev/null | grep -c AIGEO)"
  echo "юниты: $(systemctl list-unit-files --no-legend 'ai-geo-audit*' | awk '{print $1"="$2}' | tr '\n' ' ')"; echo "работают: $(systemctl list-units --all --no-legend --plain 'ai-geo-audit*' | awk '{print $1"="$3"/"$4}' | tr '\n' ' ')"
  echo "имён прокси в nginx -T: $(nginx -T 2>/dev/null | grep -c ai_geo_audit_)"; echo "чужие контейнеры: $(docker ps --format '{{.Names}}' | grep -vc "^$P-")"
}
block() {
  # --- дословно из чек-листа, начало ---
  cd /srv/ai-geo-audit
  # 1. Сайт. «Откатывать нечего» — норма, если прокси не ставили.
  python3 -I deploy/deploy.py proxy rollback
  # 2. Сброс браузера — раньше контейнеров, иначе он может поднять браузер заново.
  systemctl disable --now ai-geo-audit-render-reset.path
  systemctl stop ai-geo-audit-render-reset.service
  rm -f /etc/systemd/system/ai-geo-audit-render-reset.path \
    /etc/systemd/system/ai-geo-audit-render-reset.service
  systemctl daemon-reload
  # 3. Контейнеры и сети. Тома остаются.
  docker compose --project-name ai-geo-audit --file docker-compose.yml \
    --file docker-compose.prod.yml --file .deploy/copies.yml down
  # 4. Правила экрана — последними: пока воркер жив, они нужны.
  python3 -I deploy/deploy.py wall --off
  systemctl reset-failed 'ai-geo-audit*'
  # 5. Проверка: обе команды должны ничего не вывести.
  docker ps -a --filter label=com.docker.compose.project=ai-geo-audit --format '{{.Names}}'
  iptables -S | grep AIGEO
  # --- дословно из чек-листа, конец ---
}
gone() {
  [ -z "$(ours)" ] || bad "$1: контейнеры остались"
  [ "$(iptables -S | grep -c AIGEO)" = 0 ] || bad "$1: правила остались"
  [ "$(docker network ls --format '{{.Name}}' | grep -c "^$P")" = 0 ] || bad "$1: сети остались"
  [ "$(systemctl list-unit-files --no-legend 'ai-geo-audit*' | wc -l)" = 0 ] || bad "$1: юниты остались"
  [ "$(nginx -T 2>/dev/null | grep -c ai_geo_audit_)" = 0 ] || bad "$1: прокси остался"
  [ "$(systemctl list-units --failed --no-legend --plain 'ai-geo-audit*' | wc -l)" = 0 ] || bad "$1: юнит в состоянии failed"
  [ "$(docker volume ls --format '{{.Name}}' | grep -c "^${P}_db-data$")" = 1 ] || bad "$1: тома базы нет"
  [ -f /srv/$P/.env ] && [ -f /etc/$P/master.key ] || bad "$1: файла сервера или ключа нет"
}
state "до снятия"
[ -n "$(ours)" ] || bad "снимать нечего: стека нет"
[ "$(nginx -T 2>/dev/null | grep -c ai_geo_audit_)" != 0 ] || bad "прокси не стоит — проба его не судит"
[ "$(iptables -S | grep -c AIGEO)" != 0 ] || bad "правил нет — проба их не судит"
t=$(date +%s); block; echo "блок: $(( $(date +%s) - t )) с"
state "после снятия"; gone "первое снятие"
cd /srv/$P; SHA=$(git rev-parse HEAD)
# --- «Поднять снова» из чек-листа, дословно, начало ---
docker compose --project-name ai-geo-audit --file docker-compose.yml \
  --file docker-compose.prod.yml --file .deploy/copies.yml up -d --no-deps --wait db
DB=$?
# --- «Поднять снова», конец; дальше — шаги 5, 6, 7 и 10 таблицы ---
[ "$DB" = 0 ] || bad "база перед повторным up не поднялась"
$D wall | tail -2; [ "${PIPESTATUS[0]}" = 0 ] || bad "wall после снятия"
$D up --rehearsal "$SHA" | tail -12; [ "${PIPESTATUS[0]}" = 0 ] || bad "повторный up после снятия"
$D verify --rehearsal | tail -3; [ "${PIPESTATUS[0]}" = 0 ] || bad "verify после повторного up"
$D proxy install | tail -3; [ "${PIPESTATUS[0]}" = 0 ] || bad "proxy install после снятия"
state "снова поднят"
block; state "после второго снятия"; gone "второе снятие"
block >/dev/null 2>&1; gone "третье снятие, уже пусто"
echo "итог пробы: красных $RED"; [ "$RED" = 0 ]
