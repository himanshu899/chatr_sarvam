// Pictures drawn in code, so they weigh almost nothing on a slow connection.
const ICONS = {
  picture: '<rect x="4" y="5" width="16" height="14" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="M4 17l5-4 3 2 4-4 4 4"/>',
  camera: '<path d="M4 8h4l2-3h4l2 3h4v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
  back: '<path d="M15 5l-7 7 7 7"/>',
  say: '<path d="M4 10v4h4l5 4V6L8 10zM16.5 9a4 4 0 010 6M19 6.5a8 8 0 010 11"/>',
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0014 0M12 18v3"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor"/>',
  home: '<path d="M4 11l8-7 8 7v9h-5v-6H9v6H4z"/>',
  children: '<circle cx="8" cy="9" r="3"/><circle cx="16" cy="9" r="3"/><path d="M3 19c0-6 10-6 10 0M13 15c3-3 8-1 8 4"/>',
  map: '<circle cx="6" cy="18" r="2.5"/><circle cx="18" cy="18" r="2.5"/><circle cx="12" cy="6" r="2.5"/><path d="M7 16l4-8M17 16l-4-8"/>',
  send: '<path d="M4 12l16-8-6 16-3-6z"/>',
  add: '<path d="M12 5v14M5 12h14"/>',
  play: '<path d="M8 5l11 7-11 7z" fill="currentColor"/>',
};
export const icon = (name) => `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">${ICONS[name]}</svg>`;

const GROUNDS = ["#ffcf33", "#8fd3f0", "#ffb3a0", "#a9dfb0", "#c9b6f2", "#ffd9a0", "#9fd9d4", "#f5b8d4", "#d3dd8d"];
const SKINS = ["#c98a5b", "#a9683f", "#d9a070"];
export const LOOKS = 27; // pictures to choose from
// The first picture is only a guess to tell children apart. The teacher or child can change it.
export function face(look) {
  const hair = [1, 0, 1, 2, 0, 1, 0, 1, 0][look % 9], skin = SKINS[(look + Math.floor(look / 9)) % 3];
  const ground = GROUNDS[(look + 4 * Math.floor(look / 9)) % 9];
  const behind = ["", '<circle cx="17" cy="46" r="9" fill="#2a1a14"/><circle cx="63" cy="46" r="9" fill="#2a1a14"/>',
    '<path d="M14 40q0-30 26-30t26 30v34H14z" fill="#e2431e"/>'][hair];
  const front = hair === 2 ? '<path d="M22 38q0-20 18-20t18 20q-6-11-18-11t-18 11z" fill="#e2431e"/>'
    : '<path d="M21 38q-1-24 19-24t19 24q-4-13-19-13t-19 13z" fill="#2a1a14"/>';
  return `<svg class="face" viewBox="0 0 80 80" aria-hidden="true"><circle cx="40" cy="40" r="40" fill="${ground}"/>${behind}
    <path d="M14 70q6-10 26-10t26 10a40 40 0 01-52 0z" fill="#fff"/><path d="M33 52h14v12q-7 6-14 0z" fill="${skin}"/>
    <ellipse cx="40" cy="40" rx="17" ry="19" fill="${skin}"/>${front}<circle cx="33.5" cy="41" r="2.2" fill="#20110c"/><circle cx="46.5" cy="41" r="2.2" fill="#20110c"/>
    <path d="M33 48q7 6 14 0" stroke="#20110c" stroke-width="2" fill="none" stroke-linecap="round"/></svg>`;
}
export const teacherFace = '<svg class="face" viewBox="0 0 80 80" aria-hidden="true"><circle cx="40" cy="40" r="40" fill="#ffcf33"/><path d="M14 70q6-12 26-12t26 12a40 40 0 01-52 0z" fill="#0c7c7a"/><path d="M33 50h14v12q-7 6-14 0z" fill="#a9683f"/><ellipse cx="40" cy="39" rx="16" ry="18" fill="#a9683f"/><path d="M22 38q-2-22 18-22t18 22q-5-12-18-12t-18 12z" fill="#2a1a14"/><circle cx="33" cy="40" r="5" fill="none" stroke="#20110c" stroke-width="1.5"/><circle cx="47" cy="40" r="5" fill="none" stroke="#20110c" stroke-width="1.5"/><path d="M38 40h4" stroke="#20110c" stroke-width="1.5"/><circle cx="33" cy="40" r="1.8" fill="#20110c"/><circle cx="47" cy="40" r="1.8" fill="#20110c"/><path d="M34 48q6 5 12 0" stroke="#20110c" stroke-width="2" fill="none" stroke-linecap="round"/></svg>';
export const star = '<svg viewBox="0 0 120 120" aria-hidden="true"><path d="M60 8l15 33 36 4-27 24 8 36-32-18-32 18 8-36L9 45l36-4z" fill="#ffcf33" stroke="#e0a800" stroke-width="4" stroke-linejoin="round"/></svg>';

// The pictures a lesson can ask for: bundles of ten sticks, parts of a whole, or rows of things.
export function picture(what) {
  if (!what) return "";
  const { kind, a, b } = what;
  if (kind === "sticks") {
    const tens = Math.floor(a / 10), step = Math.min(38, 210 / Math.max(tens, 1)), ones = a % 10;
    const bundle = (x) => `<g transform="translate(${x} 10)">${[0, 6, 12, 18].map((d) => `<rect x="${d}" width="5" height="80" rx="2" fill="${d % 12 ? "#c98a3c" : "#dba458"}"/>`).join("")}<rect x="-2" y="34" width="27" height="11" rx="5" fill="#e2431e"/></g>`;
    const single = (n) => `<rect x="${6 + tens * step + (n % 5) * 14}" y="${ones > 5 ? 8 + Math.floor(n / 5) * 44 : 10}" width="6" height="${ones > 5 ? 38 : 80}" rx="3" fill="#dba458"/>`;
    const width = 6 + tens * step + Math.min(ones, 5) * 14;
    return `<svg class="picture" viewBox="0 0 ${width} 100" role="img" aria-label="${a}">${Array.from({ length: tens }, (_, n) => bundle(6 + n * step)).join("")}${Array.from({ length: ones }, (_, n) => single(n)).join("")}</svg>`;
  }
  if (kind === "parts") {
    const width = 280 / b;
    return `<svg class="picture" viewBox="0 0 300 70" role="img" aria-label="${a}/${b}">${Array.from({ length: b }, (_, n) => `<rect x="${10 + n * width}" y="8" width="${width}" height="54" fill="${n < a ? "#ffcf33" : "#fff"}" stroke="#10302f" stroke-width="2"/>`).join("")}</svg>`;
  }
  const gap = Math.min(26, 280 / b);
  return `<svg class="picture" viewBox="0 0 300 ${a * gap + 8}" role="img" aria-label="${a} × ${b}">${Array.from({ length: a * b }, (_, n) => `<circle cx="${150 + ((n % b) - (b - 1) / 2) * gap}" cy="${4 + (Math.floor(n / b) + 0.5) * gap}" r="${gap * 0.36}" fill="#e2431e"/>`).join("")}</svg>`;
}

const escape = (text) => String(text).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
function lines(text) {
  const result = [""];
  for (const word of text.split(" ")) {
    const last = `${result.at(-1)} ${word}`.trim();
    if (last.length > 14 && result.at(-1)) result.push(word); else result[result.length - 1] = last;
  }
  return result.length > 3 ? [...result.slice(0, 2), `${result[2]}…`] : result;
}

// The skills before a topic, nearest at the top. state(skill) is "known", "now" or "later".
export function topicMap(topic, skills, name, state) {
  const depth = { [topic]: 0 }, queue = [topic];
  while (queue.length) {
    const at = queue.shift();
    for (const need of skills[at].needs) {
      if (!skills[need] || depth[at] >= 4) continue;
      if (!(need in depth) || depth[need] < depth[at] + 1) { depth[need] = depth[at] + 1; queue.push(need); }
    }
  }
  const rows = [];
  for (let d = 0; d <= Math.max(...Object.values(depth)); d++) {
    const row = Object.keys(depth).filter((skill) => depth[skill] === d);
    while (row.length) rows.push(row.splice(0, 3));
  }
  const place = {};
  rows.forEach((row, y) => row.forEach((skill, x) => { place[skill] = [160 + (x - (row.length - 1) / 2) * 106, 28 + y * 76]; }));
  const colours = { known: ["#23803d", "#fff"], now: ["#d23a17", "#fff"], later: ["#fff", "#10302f"] };
  const links = Object.keys(place).flatMap((skill) => skills[skill].needs.filter((need) => place[need])
    .map((need) => `<path d="M${place[need]}L${place[skill]}" stroke="#9cc9c5" stroke-width="3"/>`));
  const boxes = Object.entries(place).map(([skill, [x, y]]) => {
    const [ground, ink] = colours[state(skill)], text = lines(name(skill));
    return `<rect x="${x - 50}" y="${y - 25}" width="100" height="50" rx="13" fill="${ground}" stroke="#9cc9c5" stroke-width="2"/><text text-anchor="middle" font-size="11.5" font-weight="700" fill="${ink}">${text.map((line, n) => `<tspan x="${x}" y="${y + 4 + (n - (text.length - 1) / 2) * 13}">${escape(line)}</tspan>`).join("")}</text>`;
  });
  return `<svg class="map" viewBox="0 0 320 ${rows.length * 76 - 18}" role="img">${links.join("")}${boxes.join("")}</svg>`;
}
