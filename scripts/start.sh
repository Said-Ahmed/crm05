#!/usr/bin/env sh
set -eu
umask 077

PROJECT_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$PROJECT_ROOT"

if ! command -v docker >/dev/null 2>&1; then
  echo "Установите Docker Desktop / Docker с Compose v2." >&2
  exit 1
fi
if ! docker info >/dev/null 2>&1; then
  echo "Docker недоступен. Запустите Docker Desktop и повторите команду." >&2
  exit 1
fi
docker compose version >/dev/null

if [ ! -f .env ]; then
  if command -v python3 >/dev/null 2>&1; then
    python3 scripts/init_env.py
  else
    docker run --rm --user "$(id -u):$(id -g)" \
      --volume "$PROJECT_ROOT:/workspace" --workdir /workspace \
      python:3.12-slim python scripts/init_env.py
  fi
fi

docker compose config --quiet
printf '%s\n' 'Сборка и запуск CRM…'
docker compose up --build --detach --wait --wait-timeout 180 --renew-anon-volumes
printf '%s\n' 'Применение миграций…'
docker compose exec -T backend alembic upgrade head
printf '%s\n' 'Проверка первого администратора…'
# Run as the host owner so the 600 credentials file is readable outside Docker.
docker compose exec -T --user "$(id -u):$(id -g)" backend \
  python -m app.bootstrap \
  --email "${CRM_ADMIN_EMAIL:-admin@example.com}" \
  --full-name "${CRM_ADMIN_NAME:-Администратор}" \
  --credentials-file /app/.local/first-admin.json

attempt=0
until docker compose exec -T backend python -c \
  'from urllib.request import urlopen; urlopen("http://127.0.0.1:8000/api/v1/health", timeout=3).close()' \
  >/dev/null 2>&1; do
  attempt=$((attempt + 1))
  if [ "$attempt" -ge 30 ]; then
    echo 'Backend не прошёл health-check. Выполните: docker compose logs --tail=100 backend' >&2
    exit 1
  fi
  sleep 2
done

mapping=$(docker compose port frontend 5173)
first_mapping=$(printf '%s\n' "$mapping" | sed -n '1p')
port=${first_mapping##*:}
printf '\nCRM запущена: http://localhost:%s\n' "$port"
if [ -f backend/.local/first-admin.json ]; then
  printf 'Файл начальных учётных данных: %s/backend/.local/first-admin.json\n' "$PROJECT_ROOT"
else
  printf '%s\n' 'Файла начальных учётных данных нет: администратор был создан ранее другим способом.'
fi
printf '%s\n' 'Остановка: ./scripts/stop.sh (данные БД сохраняются).'
