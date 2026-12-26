import { Fleet, kindOf } from "./fleet.js";
import { FleetMap } from "./map.js";
import { Stream } from "./stream.js";

const ROWS = 100;
const REDRAW_MS = 250;
const STATS_MS = 2000;
const KINDS = { moving: "En marcha", idle: "Detenido", off: "Apagado" };
const HARSH = { 1: "Aceleración brusca", 2: "Frenada brusca", 3: "Curva brusca" };
const number = new Intl.NumberFormat("es");

const $ = (id) => document.getElementById(id);
const fleet = new Fleet();
let selected = null;
let follow = false;
let dirty = false;

const map = new FleetMap($("map"), select);
const address = new URL("../ws/telemetria", location.href);
address.protocol = address.protocol.replace("http", "ws");
const stream = new Stream(address.href, {
  onPacket(text) {
    fleet.add(text);
    selected ??= fleet.vehicles.keys().next().value;
    dirty = true;
  },
  onState(state, pause) {
    const messages = {
      connecting: "Conectando…",
      open: "Conectado",
      lost: `Sin conexión. Nuevo intento en ${pause} s`,
      closed: "Desconectado",
    };
    $("status").textContent = messages[state];
    $("status").dataset.state = state;
    $("toggle").textContent = stream.wanted ? "Desconectar" : "Conectar";
  },
});

function select(imei) {
  selected = imei;
  dirty = true;
}

function fill(list, values, alarms = {}) {
  for (const { firstChild: name, lastChild: value } of list.children) {
    value.textContent = values[name.textContent];
    value.toggleAttribute("data-alarm", Boolean(alarms[name.textContent]));
  }
}

function showVehicle({ imei, packet, speeds, hasFix }) {
  const { data } = packet;
  $("vehicle-title").textContent = `Vehículo ${imei}`;
  $("speed").textContent = data.speed;
  const top = Math.max(60, ...speeds);
  const points = speeds.map((speed, i) => `${(i * 300) / 59},${46 - (speed / top) * 44}`);
  $("history").firstElementChild.setAttribute("points", points.join(" "));
  fill($("fields"), {
    Estado: KINDS[kindOf(packet)],
    Motor: `${number.format(data.rpm)} rpm`,
    Carga: `${data.engine_load} %`,
    Temperatura: `${data.engine_temp} °C`,
    Consumo: `${number.format(data.instant_consumption)} L/h`,
    Combustible: `${data.fuel_level} %`,
    "Combustible usado": `${number.format(data.fuel_used_gps)} L`,
    Aceite: `${data.oil_level} %`,
    "Este viaje": `${number.format(data.odometer_trip / 1000)} km`,
    Odómetro: `${number.format(Math.round(data.odometer_total / 1000))} km`,
    "Señal GSM": `${data.gsm_signal} de 5`,
    Evento: HARSH[data.event_type] ?? "Ninguno",
    "Fallas OBD": data.obd_faults.join(", ") || "Ninguna",
    Posición: hasFix ? data.gps_location : "Sin señal",
    Hora: new Date(packet.timestamp).toLocaleTimeString("es"),
  }, { Evento: data.event_type, "Fallas OBD": data.obd_faults.length, Posición: !hasFix });
  $("raw").textContent = JSON.stringify(packet, null, 2);
}

function showFleet() {
  const wanted = $("search").value.trim();
  const found = [...fleet.vehicles.values()].filter(({ imei }) => imei.includes(wanted));
  const rows = $("rows");
  found.slice(0, ROWS).forEach((vehicle, index) => {
    const row = rows.rows[index] ?? newRow(rows);
    const { data } = vehicle.packet;
    const texts = [KINDS[kindOf(vehicle.packet)], data.speed, `${data.fuel_level} %`, data.obd_faults.join(", ")];
    row.cells[0].firstChild.textContent = vehicle.imei;
    texts.forEach((text, cell) => (row.cells[cell + 1].textContent = text));
    row.toggleAttribute("data-selected", vehicle.imei === selected);
    row.cells[0].firstChild.setAttribute("aria-pressed", vehicle.imei === selected);
  });
  while (rows.rows.length > Math.min(found.length, ROWS)) rows.deleteRow(-1);
  $("fleet-title").textContent = `Flota (${number.format(fleet.vehicles.size)})`;
  $("more").hidden = found.length > 0 && found.length <= ROWS;
  $("more").textContent = found.length
    ? `Se ven ${ROWS} de ${number.format(found.length)}. Busca un IMEI para llegar al resto.`
    : wanted ? `Ningún vehículo tiene «${wanted}» en el IMEI.` : "Todavía no ha llegado ningún vehículo.";
}

function newRow(rows) {
  const row = rows.insertRow();
  const button = document.createElement("button");
  button.type = "button";
  button.addEventListener("click", () => select(button.textContent));
  row.insertCell().append(button);
  for (let cell = 1; cell < 5; cell++) row.insertCell();
  return row;
}

async function showStats() {
  const response = await fetch("../stats").catch(() => null);
  if (!response?.ok) return;
  const { packets, clients, target_packets_per_s: rate, interval_s: interval, seed } = await response.json();
  fill($("stats"), {
    "Ritmo previsto": `${number.format(rate)}/s`,
    Intervalo: `${number.format(interval)} s`,
    Generados: number.format(packets.generated),
    Perdidos: number.format(packets.lost),
    Duplicados: number.format(packets.duplicated),
    Tardíos: number.format(packets.late),
    "Con sensor averiado": number.format(packets.broken_sensor),
    Clientes: clients.connected,
    Semilla: seed,
  });
}

function redraw() {
  if (!dirty) return;
  dirty = false;
  showFleet();
  const vehicle = fleet.vehicles.get(selected);
  if (vehicle) showVehicle(vehicle);
  map.draw(fleet.vehicles, vehicle, follow);
}

$("toggle").addEventListener("click", () => (stream.wanted ? stream.stop() : stream.start()));
$("follow").addEventListener("click", ({ currentTarget }) => {
  follow = !follow;
  currentTarget.setAttribute("aria-pressed", follow);
  dirty = true;
});
$("search").addEventListener("input", () => (dirty = true));
new ResizeObserver(() => (dirty = true)).observe($("map"));

$("packet").open = matchMedia("(min-width: 60rem)").matches;
showFleet();
stream.start();
showStats();
setInterval(redraw, REDRAW_MS);
setInterval(showStats, STATS_MS);
