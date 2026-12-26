// What the panel knows about each vehicle, built only from the packets it receives.
const HISTORY = 60;
const LOCATION = /^([+-]\d+\.\d+)([+-]\d+\.\d+)\/$/;
const METRES_PER_DEGREE = 111_320;

export class Fleet {
  vehicles = new Map();
  repeated = 0;
  disordered = 0;

  add(text) {
    const packet = JSON.parse(text);
    const vehicle = this.vehicles.get(packet.imei) ?? { imei: packet.imei, trail: [], speeds: [], heading: 0 };
    if (packet.timestamp === vehicle.packet?.timestamp) return void this.repeated++;
    if (packet.timestamp < vehicle.packet?.timestamp) return void this.disordered++;
    vehicle.packet = packet;
    vehicle.speeds = [...vehicle.speeds, packet.data.speed].slice(-HISTORY);
    this.#place(vehicle, packet.data.gps_location);
    this.vehicles.set(packet.imei, vehicle);
  }

  #place(vehicle, location) {
    const [, lat, lon] = LOCATION.exec(location) ?? [];
    vehicle.hasFix = lat !== undefined && (Number(lat) !== 0 || Number(lon) !== 0);
    if (!vehicle.hasFix) return;
    const scale = METRES_PER_DEGREE * Math.cos((lat * Math.PI) / 180);
    const point = { x: lon * scale, y: -lat * METRES_PER_DEGREE };
    const last = vehicle.trail.at(-1);
    if (last && Math.hypot(point.x - last.x, point.y - last.y) > 3) {
      vehicle.heading = Math.atan2(point.x - last.x, last.y - point.y);
    }
    vehicle.trail = [...vehicle.trail, point].slice(-HISTORY);
  }
}

export function kindOf({ data }) {
  if (!data.ignition_status) return "off";
  return data.movement_status ? "moving" : "idle";
}
