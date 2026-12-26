# Vehicle Telemetry Simulator

[![CI](https://github.com/jbeleno/vehicle-telemetry-simulator/actions/workflows/ci.yml/badge.svg)](https://github.com/jbeleno/vehicle-telemetry-simulator/actions/workflows/ci.yml)

Microservicio que **simula la telemetría de un vehículo** y la emite por WebSocket: un paquete JSON cada 5 segundos con IMEI, velocidad, GPS, RPM, temperatura, combustible y fallas OBD. Sirve para desarrollar y probar sistemas que esperan datos de un dispositivo telemático sin tener el hardware.

## Instalación

Requisitos: [uv](https://docs.astral.sh/uv/) (instala Python si no lo tienes; 3.12 o superior).

```bash
git clone https://github.com/jbeleno/vehicle-telemetry-simulator.git
cd vehicle-telemetry-simulator
uv sync
cp .env.example .env
uv run uvicorn app.main:app --port 8003
```

Para comprobar que funciona, en otra terminal:

```bash
curl http://localhost:8003/health
uv run python ws_client.py      # imprime 5 paquetes, unos 20 segundos
```

También puedes abrir `test_client.html` en el navegador y pulsar **Conectar**. La documentación HTTP está en http://localhost:8003/docs.

### Con Docker

```bash
docker compose up --build
```

Queda en el mismo puerto, 8003, con recarga automática y el IMEI definido en `docker-compose.yml`.

Para que otros contenedores lo alcancen en `ws://telemetry_simulator:8000/ws/telemetria` a través de la red `shared_net`:

```bash
docker network create shared_net      # solo si no existe
docker compose -f docker-compose.yml -f docker-compose.override.yml -f docker-compose.shared-net.yml up --build
```

## Configuración

Por variables de entorno o en `.env`. Hace falta al menos una; si no hay ninguna, el servicio no arranca.

| Variable | Qué hace |
|---|---|
| `DEVICE_IMEI` | Un IMEI fijo. Si no tiene 15 dígitos, el servicio no arranca |
| `DEVICE_IMEI_LIST` | IMEIs separados por comas; se rotan en cada paquete. Los inválidos se descartan con un aviso |
| `ALLOW_GENERATE_IMEI` | Con `true` y sin las anteriores, cada paquete lleva un IMEI aleatorio |

## API

| Ruta | Qué devuelve |
|---|---|
| `GET /` | Información del servicio |
| `GET /health` | Estado y los IMEI configurados |
| `GET /docs` | Swagger UI |
| `WS /ws/telemetria` | Un paquete cada 5 segundos, el mismo para todos los clientes |

Un paquete:

```json
{
  "imei": "352099001761481",
  "timestamp": "2026-05-05T08:42:30.123456Z",
  "data": {
    "ignition_status": 1,
    "movement_status": 1,
    "speed": 45,
    "gps_location": "+4.60971-74.08175/",
    "gsm_signal": 4,
    "rpm": 2400,
    "engine_temp": 97,
    "engine_load": 55,
    "oil_level": 79,
    "fuel_level": 67,
    "fuel_used_gps": 150.0,
    "instant_consumption": 15.2,
    "obd_faults": [],
    "odometer_total": 2457140,
    "odometer_trip": 34918,
    "event_type": null,
    "event_g_value": 22
  }
}
```

`event_type` es 1 (aceleración), 2 (frenado), 3 (curva) o `null`. El vehículo parte de Bogotá y el estado se mantiene entre paquetes: con el motor apagado, velocidad y RPM son 0.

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
- **El cliente no conecta**: `ws_client.py` y `test_client.html` apuntan al puerto 8003; arranca con `--port 8003`.
- **`port is already allocated`**: otro proceso usa el 8003.

## Tests

```bash
uv run ruff check .
uv run pytest
```

Levantan el servidor ellos mismos en un puerto libre.

## Estructura

```
app/
  main.py                    rutas HTTP, WebSocket, CORS y arranque
  config.py                  variables de entorno y validación de IMEI
  api/websocket.py           conexiones y emisión
  simulator/generator.py     generación de datos
  models/telemetry_data.py   esquema del paquete
tests/
ws_client.py                 cliente de consola
test_client.html             cliente web
Dockerfile, docker-compose*.yml
```

CORS está abierto a cualquier origen (`allow_origins=["*"]`): restríngelo antes de exponerlo.

## Licencia

MIT.

## Autor

Desarrollado por Jesús Beleño como componente del sistema de gestión de maquinaria y nómina.
