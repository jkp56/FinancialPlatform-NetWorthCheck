#!/usr/bin/env bash
set -euo pipefail

app_root=/opt/apps/net-worth-check
source_root="${app_root}/app"
compose_file="${source_root}/deploy/compose.yaml"
env_file=/etc/apps/net-worth-check.env

if [[ "${EUID}" -ne 0 ]]; then
  echo "Voer dit script uit met: sudo bash deploy/install-ubuntu.sh" >&2
  exit 1
fi

if [[ ! -f "${compose_file}" ]]; then
  echo "Plaats de applicatie eerst in ${source_root}." >&2
  exit 1
fi

if [[ ! -f "${env_file}" ]]; then
  echo "Maak eerst ${env_file} met de productie-instellingen." >&2
  exit 1
fi

install -d -m 0755 /opt/apps "${app_root}"
install -d -m 0755 -o jkpieters -g jkpieters "${source_root}"
install -d -m 0750 "${app_root}/data"
chown 10001:10001 "${app_root}/data"

docker compose -f "${compose_file}" up -d --build
docker compose -f "${compose_file}" ps

