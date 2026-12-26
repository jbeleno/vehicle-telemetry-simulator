# Cómo está hecho

## Arquitectura

```mermaid
flowchart LR
  subgraph simulator["app/simulator: no sabe de red ni de configuración"]
    route[route.py<br>calles, giros, posición] --> vehicle
    engine[engine.py<br>marcha, rpm, carga,<br>consumo, temperatura] --> vehicle[vehicle.py<br>conductor y fuerzas]
    vehicle --> tracker[tracker.py<br>lo que mide el dispositivo]
    tracker --> fleet[fleet.py<br>turnos e IMEI]
    faults[faults.py<br>averías a propósito] --> fleet
  end
  config[config.py] --> main[main.py]
  fleet --> stream[api/stream.py<br>una cola por cliente]
  stream --> routes[api/routes.py]
  routes --> main
  fleet --> generate[generate.py<br>traza NDJSON]
  routes --> panel[panel/]
```

Las flechas van de quien se usa a quien lo usa. `models/telemetry_data.py` es el contrato del paquete.

**Un paquete.** `Fleet.report` da el turno al siguiente vehículo, que avanza `EMIT_INTERVAL` segundos en pasos de un segundo como mucho. El rastreador convierte el estado físico en lo que mediría un dispositivo (redondeos, error del GPS, códigos guardados) y los fallos deciden qué sale de verdad. Los turnos se reparten por todo el intervalo: 500 vehículos cada 5 segundos son 100 paquetes por segundo seguidos, no 500 de golpe.

**Un cliente lento no frena a los demás.** Cada uno tiene su cola, con sitio para 10 segundos de emisión (20 000 paquetes como mucho). Si se llena, se cierra esa conexión con el código 1013 y queda contado en `/stats`: perder paquetes en silencio se confundiría con los fallos inyectados.

**Reproducible.** Cada vehículo tiene su propio generador aleatorio, sembrado con `SEED` y su IMEI, así que añadir vehículos no cambia a los que ya estaban. Con `app.generate` la traza es idéntica byte a byte; por WebSocket cambian las marcas de tiempo, que son la hora en que le tocaba salir a cada paquete. Si la máquina se retrasa, los atrasados salen seguidos pero conservan la suya, así que la distancia y el tiempo entre dos paquetes siempre cuadran.

## Física

| Qué | Cómo |
|---|---|
| Velocidad | Regla de Gipps: se acelera hacia la velocidad deseada sin pasar de la que aún permite frenar con comodidad para el siguiente semáforo, giro o límite |
| Recorrido | Cadena de tramos de curvatura constante; un cruce es un tramo corto de 8 a 16 m de radio. Rumbo y posición son la integral de lo avanzado |
| Fuerza | `m·a + m·g·Crr + ½·ρ·CdA·v²` para un coche de 1350 kg |
| Marcha | La más larga que da la potencia pedida por encima de 1250 rpm |
| Consumo y carga | Línea de Willans: el combustible paga el trabajo en las ruedas más la fricción del motor. Al retener se cortan los inyectores |
| Temperatura | Balance de calor con termostato a 88 °C; apagado, se enfría en horas |
| Eventos | Umbrales de fábrica de la familia FMC de Teltonika: 2,5 m/s² al acelerar, 2,7 al frenar y 3,4 en curva |

Las calles son inventadas: el vehículo se mueve a escala por los alrededores de Bogotá, pero su recorrido no coincide con el mapa.

## Comparación con coches reales

El [Vehicle Energy Dataset](https://github.com/gsoh/VED) tiene lecturas OBD-II de 383 coches de Ann Arbor (Estados Unidos). La tabla compara sus coches de gasolina en la semana del 28 de marzo de 2018 (316 viajes, 32 horas) con 150 vehículos simulados durante dos horas, los dos remuestreados a un segundo.

| | Coches reales | Simulador |
|---|---|---|
| Aceleración p5 / p95 (m/s²) | −1,30 / 1,11 | −1,82 / 1,51 |
| Aceleración p1 / p99 (m/s²) | −2,22 / 2,07 | −2,31 / 1,98 |
| Velocidad media del viaje, con paradas (km/h) | 36,5 (mediana) | 34,7 |
| Paradas por kilómetro | 0,64 (mediana) | 1,06 |
| Consumo (L/100 km), p5 a p95 | 6,4 a 14,4 | 7,3 de media |
| Ralentí (rpm / carga %), mediana | 704 / 21 | 750 / 18 |
| rpm a 30–60 km/h, mediana | 1499 | 1439 |
| rpm a 60–90 km/h, mediana | 1577 | 1841 |
| Carga a 30–60 / 60–90 km/h, mediana (%) | 31 / 34 | 30 / 36 |

Se para más y corre menos porque los límites son los de una ciudad (30 a 80 km/h) y no hay autopistas. Gasta menos que la mediana porque el motor es de 1,6 litros. `tests/test_physics.py` comprueba estos rangos y que ningún paquete dé un salto imposible respecto al anterior.
