// Draws the fleet to scale on a blank grid: the simulated streets are not real ones.
import { kindOf } from "./fleet.js";

const FOLLOW_SPAN_M = 1500;
const MARGIN_PX = 28;

export class FleetMap {
  #points = [];

  constructor(canvas, onPick) {
    this.canvas = canvas;
    this.pen = canvas.getContext("2d");
    canvas.addEventListener("click", ({ offsetX, offsetY }) => {
      const away = ({ x, y }) => Math.hypot(x - offsetX, y - offsetY);
      const nearest = this.#points.reduce((a, b) => (a && away(a) <= away(b) ? a : b), null);
      if (nearest && away(nearest) < 40) onPick(nearest.imei);
    });
  }

  draw(vehicles, selected, follow) {
    const { canvas, pen } = this;
    const { clientWidth: width, clientHeight: height } = canvas;
    const density = window.devicePixelRatio || 1;
    canvas.width = width * density;
    canvas.height = height * density;
    pen.scale(density, density);

    const placed = [...vehicles.values()].filter((v) => v.trail.length);
    if (!placed.length) return;
    const view = this.#frame(placed, follow && selected?.trail.length ? selected : null, width, height);
    const style = getComputedStyle(canvas);
    const colour = (name) => style.getPropertyValue(name);
    const colours = { moving: colour("--sign"), idle: colour("--idle"), off: colour("--quiet") };

    this.#drawGrid(view, width, height, colour("--line"), colour("--quiet"));
    this.#points = placed.map((v) => ({ imei: v.imei, ...view.project(v.trail.at(-1)), v }));
    if (selected) this.#drawTrail(selected.trail.map(view.project), colours.moving);
    for (const { x, y, v } of this.#points) this.#drawVehicle(x, y, v, colours);
    const chosen = this.#points.find(({ imei }) => imei === selected?.imei);
    if (chosen) {
      pen.strokeStyle = colour("--ink");
      pen.lineWidth = 2;
      pen.beginPath();
      pen.arc(chosen.x, chosen.y, 13, 0, Math.PI * 2);
      pen.stroke();
    }
  }

  #frame(placed, followed, width, height) {
    let left = Infinity, right = -Infinity, top = Infinity, bottom = -Infinity;
    for (const { trail } of followed ? [followed] : placed) {
      const { x, y } = trail.at(-1);
      left = Math.min(left, x), right = Math.max(right, x);
      top = Math.min(top, y), bottom = Math.max(bottom, y);
    }
    const span = Math.max(right - left, FOLLOW_SPAN_M);
    const drop = Math.max(bottom - top, FOLLOW_SPAN_M * (height / width));
    const scale = Math.min((width - 2 * MARGIN_PX) / span, (height - 2 * MARGIN_PX) / drop);
    const cx = (left + right) / 2, cy = (top + bottom) / 2;
    const project = ({ x, y }) => ({ x: width / 2 + (x - cx) * scale, y: height / 2 + (y - cy) * scale });
    return { scale, project };
  }

  #drawGrid({ scale }, width, height, line, text) {
    const { pen } = this;
    const step = [100, 200, 500, 1000, 2000, 5000].find((m) => m * scale >= 60) ?? 10_000;
    const gap = step * scale;
    pen.strokeStyle = line;
    pen.lineWidth = 0.5;
    pen.beginPath();
    for (let x = (width / 2) % gap; x < width; x += gap) pen.moveTo(x, 0), pen.lineTo(x, height);
    for (let y = (height / 2) % gap; y < height; y += gap) pen.moveTo(0, y), pen.lineTo(width, y);
    pen.stroke();
    pen.strokeStyle = pen.fillStyle = text;
    pen.lineWidth = 2;
    pen.beginPath();
    pen.moveTo(12, height - 12);
    pen.lineTo(12 + gap, height - 12);
    pen.stroke();
    pen.font = "13px system-ui, sans-serif";
    pen.fillText(step < 1000 ? `${step} m` : `${step / 1000} km`, 12, height - 20);
  }

  #drawTrail(points, colour) {
    const { pen } = this;
    pen.strokeStyle = colour;
    pen.lineWidth = 2;
    pen.beginPath();
    for (const { x, y } of points) pen.lineTo(x, y);
    pen.stroke();
  }

  #drawVehicle(x, y, vehicle, colours) {
    const { pen } = this;
    const kind = kindOf(vehicle.packet);
    pen.save();
    pen.translate(x, y);
    pen.fillStyle = pen.strokeStyle = colours[kind];
    pen.beginPath();
    if (kind === "moving") {
      pen.rotate(vehicle.heading);
      pen.moveTo(0, -8), pen.lineTo(5.5, 6), pen.lineTo(-5.5, 6);
      pen.fill();
    } else if (kind === "idle") {
      pen.fillRect(-4, -4, 8, 8);
    } else {
      pen.arc(0, 0, 4, 0, Math.PI * 2);
      pen.lineWidth = 1.5;
      pen.stroke();
    }
    pen.restore();
  }
}
