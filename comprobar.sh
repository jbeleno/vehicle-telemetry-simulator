#!/usr/bin/env bash
# Todo lo que tiene que pasar antes de publicar: estilo, tipos, tests con cobertura y la imagen.
# Necesita uv y Docker. No ocupa puertos fijos y borra su contenedor al acabar.
set -euo pipefail
cd "$(dirname "$0")"

paso() {
  printf '\n— %s\n' "$*"
  "$@"
}

for python in 3.12 3.14; do
  con_python=(uv run --isolated --locked --python "$python")
  paso "${con_python[@]}" ruff check .
  paso "${con_python[@]}" mypy
  paso "${con_python[@]}" pytest --cov
done

nombre="vehicle-telemetry-simulator-comprobar-$$"
trap 'docker rm --force "$nombre" >/dev/null 2>&1 || true' EXIT
paso docker build --tag vehicle-telemetry-simulator .
paso docker run --detach --name "$nombre" --env FLEET_SIZE=5 --publish 127.0.0.1::8000 \
  vehicle-telemetry-simulator
direccion=$(docker port "$nombre" 8000/tcp)
paso curl --retry 20 --retry-delay 1 --retry-all-errors -fsS "http://$direccion/health"

printf '\n\nTodo en verde.\n'
