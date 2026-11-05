#!/usr/bin/env sh
set -eu

if [ ! -f .env ]; then
  echo "Файл .env не найден. Скопируйте .env.example в .env и задайте секреты." >&2
  exit 1
fi

exec docker compose up --build -d
