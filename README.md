# Vehicle Telemetry Simulator

Simula una **flota de vehículos** y emite su telemetría por WebSocket como lo haría un rastreador GPS conectado al puerto OBD-II: IMEI, velocidad, posición, RPM, temperatura, combustible, odómetro y códigos de falla. Sirve para desarrollar y poner a prueba sistemas que reciben datos de dispositivos telemáticos sin tener el hardware.

- **Datos con física detrás.** La posición, el odómetro, el consumo y la temperatura salen del mismo movimiento, y están [comparados con coches reales](docs/modelo.md#comparación-con-coches-reales).
- **De 1 a miles de vehículos.** 10 000 vehículos cada 5 segundos son 2000 paquetes por segundo.
- **Fallos a propósito.** Paquetes perdidos, repetidos y desordenados, y sensores averiados, con la cuenta exacta de lo que se inyectó.
- **Reproducible.** Con la misma semilla, los mismos viajes.

![El panel con una flota de 60 vehículos](docs/panel.png)

## Instalación

Requisitos: [uv](https://docs.astral.sh/uv/) (instala Python si no lo tienes; 3.12 o superior).

```bash
git clone https://github.com/jbeleno/vehicle-telemetry-simulator.git
cd vehicle-telemetry-simulator
uv sync
cp .env.example .env            # 20 vehículos; se cambia con FLEET_SIZE
uv run uvicorn app.main:app --port 8003
```

Abre http://localhost:8003/panel/ para ver el mapa y las lecturas. Desde la consola:

```bash
curl http://localhost:8003/health
uv run python ws_client.py      # imprime 5 paquetes
```

La documentación HTTP está en http://localhost:8003/docs.

### Con Docker

```bash
docker compose up --build
```

Queda en el mismo puerto, 8003, con recarga automática. Lleva el IMEI definido en `docker-compose.yml`, y los vehículos que diga `FLEET_SIZE` en `.env` (uno, si no hay). Para arrancar otra flota: `FLEET_SIZE=500 docker compose up --build`.

Para que otros contenedores lo alcancen en `ws://telemetry_simulator:8000/ws/telemetria` a través de la red `shared_net`:

```bash
docker network create shared_net      # solo si no existe
docker compose -f docker-compose.yml -f docker-compose.override.yml -f docker-compose.shared-net.yml up --build
```

## Configuración

Por variables de entorno o en `.env`. Hace falta al menos una de las cuatro primeras; si no hay ninguna, el servicio no arranca.

| Variable | Qué hace |
|---|---|
| `DEVICE_IMEI` | Un IMEI fijo. Si no tiene 15 dígitos, el servicio no arranca |
| `DEVICE_IMEI_LIST` | IMEIs separados por comas, un vehículo por cada uno. Los inválidos se descartan con un aviso |
| `FLEET_SIZE` | Vehículos en total. Los que falten hasta esa cifra llevan IMEI de prueba, que no pueden ser de un dispositivo real |
| `ALLOW_GENERATE_IMEI` | Con `true` y sin las anteriores, un vehículo con IMEI de prueba |
| `EMIT_INTERVAL` | Segundos entre dos paquetes del mismo vehículo. Por defecto, 5 |
| `SEED` | Semilla. Si no se fija, se elige una al azar y sale en el registro y en `/stats` |
| `FAULT_LOSS`, `FAULT_DUPLICATE`, `FAULT_LATE` | Probabilidad, de 0 a 1, de que un paquete se pierda, se repita o llegue después de otros más nuevos |
| `FAULT_SENSOR` | Probabilidad por paquete de que un sensor se averíe durante 5 a 40 paquetes: temperatura en −40 °C, combustible o velocidad en 0, posición 0,0 |
| `LOG_LEVEL` | `DEBUG`, `INFO` (por defecto), `WARNING` o `ERROR` |

## Probar un sistema de ingesta

Arranca una flota con fallos y conecta tu sistema a `ws://localhost:8003/ws/telemetria`:

```bash
FLEET_SIZE=1000 SEED=7 FAULT_LOSS=0.01 FAULT_DUPLICATE=0.01 FAULT_LATE=0.02 FAULT_SENSOR=0.0005 \
  uv run uvicorn app.main:app --port 8003 --ws-per-message-deflate false
```

`GET /stats` dice lo que se simuló de verdad, para compararlo con lo que guardaste: los paquetes distintos que han salido son `generated` − `lost` − `in_transit`. Si la máquina no da abasto, `behind_schedule` crece y los paquetes llegan tarde, con la hora a la que les tocaba salir. El cliente de consola mide el flujo como lo vería un consumidor:

```bash
uv run python ws_client.py --medir 30
```

Un cliente que acumula 10 segundos sin leer se desconecta con el código 1013, para que no frene a los demás.

Para no esperar al reloj, la misma simulación se escribe en un fichero, un paquete por línea y siempre los mismos bytes para la misma semilla:

```bash
uv run python -m app.generate --vehiculos 50 --minutos 60 --semilla 7 --duplicado 0.01 > traza.ndjson
```

### Rendimiento

Medido en un portátil Apple Silicon con 16 GB que compartía la máquina con otros procesos, sin compresión y con `ws_client.py --medir`. El retraso cuenta desde la hora a la que le tocaba salir al paquete; es el peor p95 de tres rondas:

| Flota | Clientes | Paquetes por segundo a cada uno | CPU de un núcleo | Retraso p95 |
|---|---|---|---|---|
| 10 000 cada 5 s | 1 | 2000 | 8 a 14 % | 7 ms |
| 10 000 cada 5 s | 10 | 2000 | 29 a 36 % | 9 ms |
| 10 000 cada 0,5 s | 1 | 20 000 | 47 a 50 % | 8 ms |
| 10 000 cada 0,2 s | 1 | 41 000 a 45 000 de los 50 000 | 100 % | crece sin parar |

El techo está ahí, en unos 40 000 por segundo, y con la máquina saturada por otros trabajos baja a la mitad: mira `behind_schedule` en la tuya.

## API

| Ruta | Qué devuelve |
|---|---|
| `GET /` | Información del servicio |
| `GET /panel/` | Panel web: mapa, vehículo elegido y emisión |
| `GET /health` | Estado y los IMEI configurados. `503` si la emisión se ha parado |
| `GET /stats` | Paquetes generados, fallos inyectados y clientes |
| `GET /docs` | Swagger UI |
| `WS /ws/telemetria` | Los paquetes de toda la flota, los mismos para todos los clientes |

Un paquete:

```json
{
  "imei": "001001000000015",
  "timestamp": "2026-01-01T06:02:20.000000Z",
  "data": {
    "ignition_status": 1,
    "movement_status": 1,
    "speed": 58,
    "gps_location": "+04.60066-074.08977/",
    "gsm_signal": 5,
    "rpm": 1861,
    "engine_temp": 61,
    "engine_load": 86,
    "oil_level": 89,
    "fuel_level": 55,
    "fuel_used_gps": 263.13,
    "instant_consumption": 9.1,
    "obd_faults": [],
    "odometer_total": 3604059,
    "odometer_trip": 629,
    "event_type": null,
    "event_g_value": 11
  }
}
```

Los campos son los de un rastreador Teltonika (sus identificadores AVL están en `app/models/telemetry_data.py`). `gps_location` va en ISO 6709, `odometer_*` en metros, `instant_consumption` en L/h y `gsm_signal` de 1 a 5, donde 5 es la mejor cobertura. `event_g_value` es el pico de aceleración desde el paquete anterior en centésimas de g, y `event_type` avisa cuando pasa del umbral: 1 (aceleración), 2 (frenado), 3 (curva) o `null`.

Cada vehículo hace viajes de 2 a 12 km, más lo que falte hasta la siguiente parada, por los alrededores de Bogotá, aparca entre 3 y 20 minutos con el motor apagado y reposta cuando hace falta. Las calles son inventadas y no coinciden con el mapa.

### Cliente en JavaScript

```javascript
const ws = new WebSocket("ws://localhost:8003/ws/telemetria");
ws.onmessage = (event) => {
  const { imei, data } = JSON.parse(event.data);
  console.log(`[${imei}] ${data.speed} km/h, combustible ${data.fuel_level}%`);
};
```

## Problemas típicos

- **`DEVICE_IMEI no configurado`**: falta `.env` (`cp .env.example .env`).
- **`ws_client.py` no conecta**: apunta al puerto 8003; arranca con `--port 8003` o pásale `--url`.
- **`port is already allocated`**: otro proceso usa el 8003.

## Comprobar antes de publicar

```bash
./comprobar.sh
```

Pasa estilo, tipos y tests con cobertura en Python 3.12 y 3.14, construye la imagen y comprueba que arranca. Necesita uv y Docker, y borra su contenedor al acabar.

Para una vuelta rápida mientras programas:

```bash
uv run ruff check .
uv run mypy
uv run pytest
```

Los tests levantan el servidor ellos mismos en un puerto libre.

## Estructura

```
app/
  main.py          aplicación y arranque de la emisión
  config.py        variables de entorno
  generate.py      traza a un fichero
  api/             rutas y difusión por WebSocket
  simulator/       motor, recorrido, vehículo, rastreador, fallos y flota
  models/          esquema del paquete
  panel/           panel web, sin dependencias
docs/modelo.md     arquitectura, física y comparación con datos reales
tests/
ws_client.py       cliente de consola
```

La telemetría es inventada, pero el servicio no pide autenticación: no lo expongas a internet.

## Licencia

MIT.

## Autor

Desarrollado por Jesús Beleño como componente del sistema de gestión de maquinaria y nómina.
