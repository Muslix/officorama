// Der Stift: zeichnet weiche Körper im Raum. Jede Fläche bekommt ihre Helligkeit aus ihrer Richtung.
// Maße in Metern, Farben als `#rrggbb`; wie hell es an der Stelle ist, steht in `light`.

import { tone } from "./colours.mjs";
import { across, EYE, nearness, project } from "./projection.mjs";

const ROUND = 22;
const TURN = Math.PI * 2;

/** Umriss eines Rechtecks mit runden Ecken, `steps` Teile je Ecke. */
export function rounded(x0, y0, x1, y1, radius, steps = 5) {
  const r = Math.min(radius, (x1 - x0) / 2, (y1 - y0) / 2);
  if (r <= 0) return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]];
  const corners = [[x1 - r, y1 - r, 0], [x0 + r, y1 - r, 1], [x0 + r, y0 + r, 2], [x1 - r, y0 + r, 3]];
  return corners.flatMap(([x, y, quarter]) =>
    Array.from({ length: steps + 1 }, (_, step) => {
      const angle = ((quarter + step / steps) * Math.PI) / 2;
      return [x + r * Math.cos(angle), y + r * Math.sin(angle)];
    }),
  );
}

export const circle = (x, y, radius, parts = ROUND) =>
  Array.from({ length: parts }, (_, step) => {
    const angle = (step / parts) * TURN;
    return [x + radius * Math.cos(angle), y + radius * Math.sin(angle)];
  });

/** Konvexe Hülle von Bildpunkten, immer im selben Drehsinn. */
function hull(points) {
  const sorted = [...points].sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const half = (list) => {
    const line = [];
    for (const point of list) {
      while (line.length > 1) {
        const [a, b] = line.slice(-2);
        if ((b[0] - a[0]) * (point[1] - a[1]) - (b[1] - a[1]) * (point[0] - a[0]) > 0) break;
        line.pop();
      }
      line.push(point);
    }
    return line.slice(0, -1);
  };
  return [...half(sorted), ...half(sorted.reverse())];
}

export class Pen {
  light = 1;

  constructor(context, view, mood) {
    this.context = context;
    this.view = view;
    this.mood = mood;
    /** Ein Bildpunkt feiner Linien, wächst mit dem Raum. */
    this.hair = view.scale / 60;
  }

  at(x, y, z = 0) {
    return project(this.view, x, y, z);
  }

  colour(hex, shade = 0) {
    return tone(hex, shade, this.light, this.mood);
  }

  trace(points) {
    const { context } = this;
    points.forEach(([x, y], index) => (index ? context.lineTo(x, y) : context.moveTo(x, y)));
    context.closePath();
  }

  /** Ebene Fläche aus Raumpunkten; `fill` ist eine fertige Farbe oder ein Verlauf. */
  face(points, fill, seam = 0) {
    const { context } = this;
    context.beginPath();
    this.trace(points.map((point) => this.at(...point)));
    context.fillStyle = fill;
    context.fill();
    if (!seam) return;
    context.strokeStyle = fill;
    context.lineWidth = seam;
    context.lineJoin = "round";
    context.stroke();
  }

  /** Offene Linie aus Raumpunkten. */
  line(points, stroke, width) {
    const { context } = this;
    context.beginPath();
    points.map((point) => this.at(...point)).forEach(([x, y], i) => (i ? context.lineTo(x, y) : context.moveTo(x, y)));
    context.strokeStyle = stroke;
    context.lineWidth = width * this.hair;
    context.lineCap = "round";
    context.lineJoin = "round";
    context.stroke();
  }

  /** Verlauf zwischen zwei Raumpunkten. */
  gradient(from, to, ...stops) {
    const fill = this.context.createLinearGradient(...this.at(...from), ...this.at(...to));
    stops.forEach((stop, index) => fill.addColorStop(index / (stops.length - 1), stop));
    return fill;
  }

  /** Senkrechter Körper über einem konvexen Umriss, mit heller Kante oben. */
  prism(outline, z0, z1, hex, { top = hex, edge = 0.5 } = {}) {
    const middle = outline.reduce(([a, b], [x, y]) => [a + x / outline.length, b + y / outline.length], [0, 0]);
    const rim = [];
    outline.forEach(([ax, ay], index) => {
      const [bx, by] = outline[(index + 1) % outline.length];
      let [nx, ny] = [by - ay, ax - bx];
      if (nx * (ax - middle[0]) + ny * (ay - middle[1]) < 0) [nx, ny] = [-nx, -ny];
      if (nx + ny <= 1e-9) return;
      const length = Math.hypot(nx, ny);
      const right = Math.min(1, Math.max(0, (nx - ny) / length / 2 + 0.5));
      const shade = 0.12 - 1.12 * right;
      const fill = this.gradient([ax, ay, z1], [ax, ay, z0], this.colour(hex, shade), this.colour(hex, shade - 0.35));
      this.face([[ax, ay, z0], [bx, by, z0], [bx, by, z1], [ax, ay, z1]], fill, 0.7 * this.hair);
      rim.push([[ax, ay, z1], [bx, by, z1]]);
    });
    if (top === null) return;
    this.face(outline.map(([x, y]) => [x, y, z1]), this.colour(top, 0.85));
    if (edge) for (const part of rim) this.line(part, this.colour(top, 1 + edge), 1.1);
  }

  box([x0, y0, z0, x1, y1, z1], hex, { round = 0.02, ...options } = {}) {
    const [xa, xb, ya, yb] = [Math.min(x0, x1), Math.max(x0, x1), Math.min(y0, y1), Math.max(y0, y1)];
    this.prism(rounded(xa, ya, xb, yb, round), z0, z1, hex, options);
  }

  /**
   * Runder Körper aus waagerechten Scheiben: `[z, Halbmesser]` oder
   * `[z, quer, tief, vor, seitlich]` für eine Person, die in Richtung `facing` schaut.
   */
  loft(x, y, sections, hex, { facing = [0, 1], top = hex, parts = ROUND } = {}) {
    const [fx, fy] = facing;
    const discs = sections.map(([z, wide, deep = wide, forward = 0, aside = 0]) =>
      circle(0, 0, 1, parts).map(([a, b]) => {
        const [side, ahead] = [a * wide + aside, b * deep + forward];
        return this.at(x + ahead * fx - side * fy, y + ahead * fy + side * fx, z);
      }),
    );
    const { context } = this;
    const columns = discs.flat().map(([column]) => column);
    const [from, to] = [Math.min(...columns), Math.max(...columns)];
    const fill = context.createLinearGradient(from, 0, to, 0);
    fill.addColorStop(0, this.colour(hex, 0.15));
    fill.addColorStop(0.3, this.colour(hex, 0.45));
    fill.addColorStop(0.65, this.colour(hex, -0.25));
    fill.addColorStop(1, this.colour(hex, -1));
    context.beginPath();
    for (let index = 1; index < discs.length; index += 1) {
      this.trace(hull([...discs[index - 1], ...discs[index]]));
    }
    context.fillStyle = fill;
    context.fill();
    if (top === null) return;
    context.beginPath();
    this.trace(discs.at(-1));
    context.fillStyle = this.colour(top, 0.85);
    context.fill();
  }

  /** Verlauf einer Kugel, das Licht kommt von links oben. */
  roundness([x, y], radius, hex) {
    const fill = this.context.createRadialGradient(
      x - radius * 0.4, y - radius * 0.5, radius * 0.1, x - radius * 0.1, y - radius * 0.1, radius * 1.15,
    );
    fill.addColorStop(0, this.colour(hex, 0.7));
    fill.addColorStop(0.45, this.colour(hex, 0.1));
    fill.addColorStop(1, this.colour(hex, -0.9));
    return fill;
  }

  ball([x, y, z], radius, hex, stretch = 1) {
    const { context } = this;
    const centre = this.at(x, y, z);
    const size = across(this.view, radius);
    context.beginPath();
    context.ellipse(...centre, size, size * stretch, 0, 0, TURN);
    context.fillStyle = this.roundness(centre, size, hex);
    context.fill();
  }

  /**
   * Haube auf einer Kugel: alles, was höchstens `angle` von `axis` entfernt ist (Haar, Bart, Mütze).
   * Der sichtbare Rand der Haube und der Umriss der Kugel ergeben zusammen die Fläche.
   */
  cap([x, y, z], radius, axis, angle, hex) {
    const length = Math.hypot(...axis);
    const [ax, ay, az] = axis.map((value) => value / length);
    const helper = Math.abs(az) < 0.9 ? [-ay, ax, 0] : [1, 0, 0];
    const size = Math.hypot(...helper);
    const u = helper.map((value) => value / size);
    const v = [ay * u[2] - az * u[1], az * u[0] - ax * u[2], ax * u[1] - ay * u[0]];
    const steps = Array.from({ length: 36 }, (_, step) => (step / 36) * TURN);
    const border = steps.map((turn) =>
      [ax, ay, az].map(
        (value, i) => value * Math.cos(angle) + Math.sin(angle) * (u[i] * Math.cos(turn) + v[i] * Math.sin(turn)),
      ),
    );
    // Zwei Richtungen quer zum Blick spannen den Umriss auf.
    const [right, upright] = [[Math.SQRT1_2, -Math.SQRT1_2, 0], [-EYE[2] / Math.SQRT2, -EYE[2] / Math.SQRT2, Math.sqrt(0.75)]];
    const outline = steps.map((turn) => right.map((value, i) => value * Math.cos(turn) + upright[i] * Math.sin(turn)));
    const seen = run(border, (point) => point.reduce((sum, value, i) => sum + value * EYE[i], 0) > 0);
    const kept = run(outline, ([a, b, c]) => a * ax + b * ay + c * az > Math.cos(angle));
    if (!seen.length && !kept.length) return;
    const flat = (points) => points.map(([a, b, c]) => this.at(x + a * radius, y + b * radius, z + c * radius));
    const [edge, rim] = [flat(seen), flat(kept)];
    if (edge.length && rim.length && gap(edge.at(-1), rim[0]) > gap(edge.at(-1), rim.at(-1))) rim.reverse();
    const { context } = this;
    context.beginPath();
    if (rim.length === steps.length && edge.length === steps.length) {
      this.trace(rim);
      this.trace(edge);
    } else this.trace([...edge, ...rim]);
    context.fillStyle = this.roundness(this.at(x, y, z), across(this.view, radius), hex);
    context.fill("evenodd");
  }

  /** Arm, Bein, Zopf, Lampenarm: runder Strang durch mehrere Raumpunkte. */
  limb(points, radius, hex) {
    const { context } = this;
    const flat = points.map((point) => this.at(...point));
    const width = across(this.view, radius) * 2;
    for (const [share, shift, shade] of [[1, 0, -0.75], [0.8, 0.08, -0.15], [0.45, 0.17, 0.3]]) {
      context.beginPath();
      flat.forEach(([x, y], index) => {
        const point = [x - width * shift, y - width * shift * 0.7];
        if (index) context.lineTo(...point);
        else context.moveTo(...point);
      });
      context.strokeStyle = this.colour(hex, shade);
      context.lineWidth = width * share;
      context.lineCap = "round";
      context.lineJoin = "round";
      context.stroke();
    }
  }

  /**
   * Weicher Schatten auf dem Boden; das Licht kommt von den Fenstern links. Gezeichnet wird weit neben dem Bild,
   * nur der verwischte Schatten fällt hinein: So hat er keine Stufen und keinen Farbstich.
   */
  shadow(outline, spread, strength, z = 0.003) {
    const { context, mood } = this;
    const ratio = context.getTransform().a;
    const beside = 5000;
    context.save();
    context.shadowColor = `rgb(${mood.shadow.join(" ")} / ${Math.min(1, strength * mood.depth)})`;
    context.shadowBlur = across(this.view, spread) * 1.5 * ratio;
    context.shadowOffsetX = beside * ratio;
    context.beginPath();
    this.trace(
      outline.map(([x, y]) => {
        const [column, row] = this.at(x + spread * 0.45, y + spread * 0.1, z);
        return [column - beside, row];
      }),
    );
    context.fillStyle = "#000";
    context.fill();
    context.restore();
  }

  /** Schatten unter jemandem, der geht: ein weicher Fleck, billiger als `shadow`, denn er entsteht in jedem Bild neu. */
  spot(x, y, radius, strength) {
    const { context, mood } = this;
    const size = across(this.view, radius);
    context.save();
    context.translate(...this.at(x + radius * 0.3, y + radius * 0.08));
    context.scale(1, 0.5);
    const fill = context.createRadialGradient(0, 0, 0, 0, 0, size);
    for (const [stop, share] of [[0, 1], [0.45, 0.75], [1, 0]]) {
      fill.addColorStop(stop, `rgb(${mood.shadow.join(" ")} / ${Math.min(1, strength * mood.depth) * share})`);
    }
    context.fillStyle = fill;
    context.beginPath();
    context.arc(0, 0, size, 0, TURN);
    context.fill();
    context.restore();
  }

  /** Lichtschein: `flat` liegt er als Ellipse auf dem Boden, sonst schwebt er. */
  glow([x, y, z], radius, colour, strength, flat = false) {
    const { context } = this;
    const centre = this.at(x, y, z);
    const size = across(this.view, radius);
    context.save();
    context.globalCompositeOperation = "screen";
    context.translate(...centre);
    if (flat) context.scale(1, 0.5);
    const fill = context.createRadialGradient(0, 0, 0, 0, 0, size);
    for (const [stop, share] of [[0, 1], [0.35, 0.55], [0.7, 0.14], [1, 0]]) {
      fill.addColorStop(stop, `rgb(${colour.join(" ")} / ${strength * share})`);
    }
    context.fillStyle = fill;
    context.fillRect(-size, -size, size * 2, size * 2);
    context.restore();
  }

  /**
   * Senkrechte Platte mit runden Ecken: Bildschirm, Tafel, Tür. `to(f, s, z)` rechnet in den Raum um,
   * `f0` bis `f1` ist die Dicke, `[s0, z0, s1, z1]` die Fläche. Gibt den Umriss der sichtbaren Seite zurück.
   */
  plate(to, f0, f1, [s0, z0, s1, z1], radius, hex, { fill = null, edge = hex } = {}) {
    const outline = rounded(s0, z0, s1, z1, radius);
    const [near, far] = nearness(to(f1, 0, 0)) > nearness(to(f0, 0, 0)) ? [f1, f0] : [f0, f1];
    const [front, back] = [near, far].map((f) => outline.map(([s, z]) => to(f, s, z)));
    const { context } = this;
    context.beginPath();
    this.trace(hull([...front, ...back].map((point) => this.at(...point))));
    context.fillStyle = this.colour(edge, -0.55);
    context.fill();
    outline.forEach(([a, z], index) => {
      const next = (index + 1) % outline.length;
      if (Math.min(z, outline[next][1]) < (z0 + z1) / 2 || Math.abs(outline[next][0] - a) < 1e-6) return;
      this.face([front[index], front[next], back[next], back[index]], this.colour(edge, 0.9), 0.5 * this.hair);
    });
    const turnedRight = Math.abs(front[0][0] - back[0][0]) > 1e-6;
    this.face(front, fill ?? this.colour(hex, turnedRight ? -0.75 : 0.12));
    return front;
  }

  /**
   * Ein fertiges Bild, flach auf einer Fläche parallel zur linken Wand. Es passt ganz hinein und bleibt in der Mitte.
   * @param {HTMLImageElement} image geladen
   */
  picture(image, { x, from, to, bottom, top }) {
    const { context, view } = this;
    const [wide, high] = [image.naturalWidth || 1, image.naturalHeight || 1];
    const share = Math.min((to - from) / wide, (top - bottom) / high);
    const [width, height] = [wide * share, high * share];
    // Wer davor steht, hat das Ende mit dem größeren `y` links.
    const [left, up] = this.at(x, (from + to + width) / 2, (bottom + top + height) / 2);
    const [, down] = this.at(x, (from + to + width) / 2, (bottom + top - height) / 2);
    context.save();
    context.transform(view.scale, -view.scale / 2, 0, (down - up) / height, left, up);
    context.imageSmoothingQuality = "high";
    context.drawImage(image, 0, 0, width, height);
    context.restore();
  }

  /** Alles, was `draw` zeichnet, bleibt innerhalb der Raumpunkte `points`. */
  inside(points, draw) {
    const { context } = this;
    context.save();
    context.beginPath();
    this.trace(points.map((point) => this.at(...point)));
    context.clip();
    draw();
    context.restore();
  }

  /** Blatt einer Pflanze von `from` nach `tip`, eine Hälfte heller. */
  leaf(from, tip, width, hex) {
    const { context } = this;
    const [[ax, ay], [bx, by]] = [this.at(...from), this.at(...tip)];
    const bend = [(-(by - ay)) * width, (bx - ax) * width];
    const middle = [ax + (bx - ax) * 0.45, ay + (by - ay) * 0.45];
    for (const [side, shade] of [[1, 0.35], [-1, -0.3]]) {
      context.beginPath();
      context.moveTo(ax, ay);
      context.quadraticCurveTo(middle[0] + bend[0] * side, middle[1] + bend[1] * side, bx, by);
      context.closePath();
      context.fillStyle = this.colour(hex, bend[1] * side < 0 ? Math.abs(shade) : -0.35);
      context.fill();
    }
  }
}

const gap = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

/** Der zusammenhängende Teil einer Ringliste, für den `keep` gilt, von seinem Anfang an. */
function run(ring, keep) {
  const flags = ring.map(keep);
  if (flags.every(Boolean)) return ring;
  const start = flags.findIndex((flag, index) => flag && !flags.at(index - 1));
  if (start < 0) return [];
  const turned = [...ring.slice(start), ...ring.slice(0, start)];
  const end = turned.findIndex((point) => !keep(point));
  return turned.slice(0, end);
}
