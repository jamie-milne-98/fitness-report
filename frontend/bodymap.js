/* Clickable front/back body figure. Region ids match Hevy muscle groups, plus running joints
   (knee, shin, ankle/achilles, foot, hip flexors). Shapes are drawn for the viewer-left half and mirrored. */
(function () {
  const LABELS = {
    neck: "Neck", traps: "Traps", shoulders: "Shoulders", chest: "Chest", biceps: "Biceps", triceps: "Triceps",
    forearms: "Forearms", abdominals: "Abs / core", lats: "Lats", upper_back: "Upper back", lower_back: "Lower back",
    glutes: "Glutes", hip_flexors: "Hip flexors", abductors: "Hip abductors", adductors: "Adductors",
    quadriceps: "Quads", hamstrings: "Hamstrings", calves: "Calves", knee: "Knee", shin: "Shin",
    ankle: "Ankle / Achilles", foot: "Foot",
  };
  const PAIRED = new Set(["shoulders", "chest", "biceps", "triceps", "forearms", "lats", "glutes", "hip_flexors",
    "abductors", "adductors", "quadriceps", "hamstrings", "calves", "knee", "shin", "ankle", "foot"]);
  const JOINTS = new Set(["knee", "shin", "ankle", "foot", "hip_flexors"]);

  const e = (cx, cy, rx, ry) => `M${cx - rx},${cy} A${rx},${ry} 0 1 0 ${cx + rx},${cy} A${rx},${ry} 0 1 0 ${cx - rx},${cy} Z`;
  const ARM_UPPER = "M56,98 Q66,96 70,104 L68,134 Q60,138 54,132 Q52,112 56,98 Z";
  const FOREARM = "M54,138 L68,138 Q66,162 62,186 L50,186 Q48,160 54,138 Z";

  // [region, path, paired?]  paired shapes are mirrored to the other half automatically
  const FRONT = [
    ["neck", "M91,54 L109,54 L111,68 L89,68 Z", false],
    ["abdominals", "M87,108 Q100,112 113,108 L113,160 Q100,166 87,160 Z", false],
    ["abdominals", "M76,104 L85,108 L85,160 L78,156 Q72,130 76,104 Z", "mirror-same"],
    ["shoulders", e(66, 84, 13, 13), true],
    ["chest", "M99,74 L80,76 Q70,84 74,100 Q86,110 99,104 Z", true],
    ["biceps", ARM_UPPER, true],
    ["forearms", FOREARM, true],
    ["abductors", "M73,160 L80,166 L80,192 Q74,186 72,172 Z", true],
    ["hip_flexors", "M82,164 L97,174 L95,182 L82,176 Z", true],
    ["quadriceps", "M80,180 L94,186 Q97,220 94,252 L82,252 Q76,220 80,180 Z", true],
    ["adductors", "M95,186 L99.5,190 L99.5,232 L96,240 Q98,212 95,186 Z", true],
    ["knee", e(89, 264, 9, 9), true],
    ["shin", "M82,276 L96,276 Q96,304 93,332 L85,332 Q81,304 82,276 Z", true],
    ["ankle", e(89, 341, 7, 5), true],
    ["foot", "M81,348 L97,348 L99,362 Q90,366 78,362 Z", true],
  ];
  const BACK = [
    ["neck", "M91,54 L109,54 L111,64 L89,64 Z", false],
    ["traps", "M100,60 L78,74 L90,82 L100,108 L110,82 L122,74 Z", false],
    ["upper_back", "M90,88 L100,112 L110,88 L113,94 L112,128 L100,132 L88,128 L87,94 Z", false],
    ["lower_back", "M88,134 L112,134 L113,160 L87,160 Z", false],
    ["shoulders", e(66, 84, 13, 13), true],
    ["triceps", ARM_UPPER, true],
    ["forearms", FOREARM, true],
    ["lats", "M76,96 L86,98 L87,132 L94,150 L84,152 Q72,124 76,96 Z", true],
    ["glutes", "M82,164 Q99,160 99.5,170 L99.5,196 Q86,202 78,192 Q76,174 82,164 Z", true],
    ["hamstrings", "M80,200 L98,202 Q98,230 95,252 L82,252 Q76,226 80,200 Z", true],
    ["knee", e(89, 262, 8, 7), true],
    ["calves", "M81,272 Q78,292 85,318 L94,318 Q100,292 97,272 Z", true],
    ["ankle", "M86,322 L93,322 L92,344 L87,344 Z", true],
    ["foot", e(89, 354, 8, 7), true],
  ];
  const BASE = [e(100, 32, 18, 22), "M80,66 L120,66 L128,96 L124,166 L76,166 L72,96 Z", e(56, 198, 6, 10), e(144, 198, 6, 10)];

  // mirror every "x,y" pair across x = 100 (polygon/quadratic paths only)
  const mirror = (d) => d.replace(/(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)/g, (_, x, y) => `${200 - x},${y}`);
  // ellipses: rebuild from centre, since the arc radii must not be mirrored
  const mirrorEllipse = (d) => {
    const [, x1, y1, rx, ry] = d.match(/M(-?[\d.]+),(-?[\d.]+) A([\d.]+),([\d.]+)/);
    return e(200 - (+x1 + +rx), +y1, +rx, +ry);
  };
  const flip = (d) => (d.includes(" A") ? mirrorEllipse(d) : mirror(d));

  const NS = "http://www.w3.org/2000/svg";
  function el(tag, attrs, parent) {
    const n = document.createElementNS(NS, tag);
    for (const k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }

  function render(container, opts) {
    container.innerHTML = "";
    const svg = el("svg", { viewBox: "0 0 420 390", role: "group", "aria-label": "Body map" }, container);
    const views = [["front", FRONT, 0], ["back", BACK, 220]];
    for (const [view, shapes, dx] of views) {
      const g = el("g", { transform: `translate(${dx},0)` }, svg);
      for (const b of BASE) el("path", { d: b, class: "base" }, g);
      el("text", { x: 100, y: 384, "text-anchor": "middle" }, g).textContent = view === "front" ? "Front" : "Back";
      for (const [region, d, paired] of shapes) {
        const halves = paired ? [[d, false], [flip(d), true]] : [[d, false]];
        for (const [path, isMirror] of halves) {
          let side = "both";
          if (paired === true) {
            // front view: viewer-left = person's right. back view: viewer-left = person's left.
            const viewerLeft = !isMirror;
            side = view === "front" ? (viewerLeft ? "right" : "left") : (viewerLeft ? "left" : "right");
          }
          const p = el("path", { d: path, class: "rg", tabindex: 0, role: "button" }, g);
          p.dataset.region = region; p.dataset.side = side;
          const name = (side !== "both" ? side[0].toUpperCase() + side.slice(1) + " " : "") + LABELS[region].toLowerCase();
          p.setAttribute("aria-label", name);
          p.style.fill = opts.fill(region, side);
          if (opts.pain && opts.pain(region, side)) p.classList.add("pain");
          if (opts.selected && opts.selected.region === region && (opts.selected.side === side || !PAIRED.has(region))) p.classList.add("sel");
          const choose = () => opts.onSelect(region, side);
          p.addEventListener("click", choose);
          p.addEventListener("keydown", (ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); choose(); } });
          if (opts.tooltip) {
            p.addEventListener("mousemove", (ev) => opts.tooltip(ev, region, side));
            p.addEventListener("mouseleave", () => opts.tooltip(null));
          }
        }
      }
    }
  }

  window.BodyMap = { render, LABELS, PAIRED, JOINTS };
})();
