/* Porthole skin maker.
   The skin is one JSON object (see skin-format.md); the Porthole app draws the
   same thing on the 320x480 screen with Pillow (custom_scene.py). */
(() => {
  "use strict";
  const W = 320, H = 480;
  const $ = (s, r = document) => r.querySelector(s);
  const LOCAL = ["127.0.0.1", "localhost"].includes(location.hostname);
  const API = LOCAL && location.port ? "" : "http://127.0.0.1:18850";
  if (LOCAL || location.protocol === "file:") { $("#back").hidden = true; }

  const FONTS = {
    pixel: '"VT323", monospace',
    clean: 'Bahnschrift, "Segoe UI", Arial, sans-serif',
    serif: 'Georgia, "Palatino Linotype", serif',
    mono: 'Consolas, "Courier New", monospace',
  };
  const BAR_METRICS = { cpu: "CPU", gpu: "GPU", ram: "RAM", vram: "VRAM", gpu_temp: "GPU temp" };
  const SOURCES = {
    clock: "Clock 14:05", clock_s: "Clock 14:05:09", clock12: "Clock 2:05 PM", day: "Day name", date: "Date",
    cpu: "CPU %", gpu: "GPU %", ram: "RAM %", vram: "VRAM %", gpu_temp: "GPU temperature",
    cpu_ghz: "CPU GHz", ram_used: "RAM used / total", vram_used: "VRAM used / total",
    down: "Download speed", up: "Upload speed", custom: "My own text",
  };

  /* ---------- presets ---------- */
  const seg = (metric, label, y, extra = {}) => Object.assign({
    type: "bar", metric, label, x: 20, y, w: 280, h: 16, style: "segments", segments: 20,
    color: "#3ddc84", track: "#0f2233", autocolor: true, text: "#e6eef6", size: 22, font: "pixel",
    show_label: true, show_value: true, shadow: true }, extra);
  const txt = (source, x, y, w, h, size, color, align = "left", extra = {}) => Object.assign({
    type: "text", source, x, y, w, h, size, font: "pixel", color, align, shadow: true }, extra);
  const PRESETS = {
    "Night watch": () => ({ porthole: 1, name: "Night watch", background: { color: "#06101f", image: "", fit: "fill" }, widgets: [
      txt("clock", 16, 28, 288, 80, 96, "#8fe8b8", "center"),
      txt("day", 16, 112, 288, 26, 26, "#00e5ff", "center"),
      txt("date", 16, 138, 288, 22, 22, "#5f86a8", "center"),
      seg("cpu", "CPU", 212), seg("gpu", "GPU", 270), seg("ram", "RAM", 328), seg("vram", "VRAM", 386),
      txt("down", 20, 434, 140, 24, 20, "#00e5ff"), txt("up", 160, 434, 140, 24, 20, "#e7c368", "right"),
    ] }),
    "Brass deck": () => {
      const vb = (metric, label, x) => ({ type: "bar", metric, label, x, y: 220, w: 46, h: 190, dir: "v", style: "rounded",
        color: "#e0a94a", track: "#2a1a08", outline: "#7a5320", autocolor: false, text: "#f6d58a", size: 16, font: "serif",
        show_label: true, show_value: false, shadow: true });
      return { porthole: 1, name: "Brass deck", background: { color: "#140c04", image: "", fit: "fill" }, widgets: [
        txt("clock", 10, 30, 300, 80, 64, "#f6d58a", "center", { font: "serif" }),
        txt("day", 10, 110, 300, 26, 20, "#c8913c", "center", { font: "serif" }),
        vb("cpu", "CPU", 26), vb("gpu", "GPU", 98), vb("ram", "RAM", 170), vb("vram", "VRAM", 242),
        txt("cpu", 16, 418, 64, 22, 18, "#f6d58a", "center", { font: "serif" }),
        txt("gpu", 88, 418, 64, 22, 18, "#f6d58a", "center", { font: "serif" }),
        txt("ram", 160, 418, 64, 22, 18, "#f6d58a", "center", { font: "serif" }),
        txt("vram", 232, 418, 64, 22, 18, "#f6d58a", "center", { font: "serif" }),
        txt("gpu_temp", 10, 448, 300, 24, 18, "#c8913c", "center", { font: "serif" }),
      ] };
    },
    "Clean glass": () => {
      const thin = (metric, label, y, color) => ({ type: "bar", metric, label, x: 24, y, w: 272, h: 8, style: "rounded",
        color, track: "#2a2f3a", autocolor: false, text: "#ffffff",
        size: 16, font: "clean", show_label: true, show_value: true, shadow: true });
      return { porthole: 1, name: "Clean glass", background: { color: "#101318", image: "", fit: "fill" }, widgets: [
        txt("clock", 24, 300, 272, 56, 52, "#ffffff", "left", { font: "clean" }),
        txt("date", 24, 352, 272, 20, 16, "#aab4c3", "left", { font: "clean" }),
        thin("cpu", "CPU", 400, "#7dd3fc"), thin("gpu", "GPU", 436, "#c4b5fd"),
        txt("ram", 24, 456, 136, 20, 14, "#aab4c3", "left", { font: "clean" }),
        txt("up", 160, 456, 136, 20, 14, "#aab4c3", "right", { font: "clean" }),
      ] };
    },
    "Empty": () => ({ porthole: 1, name: "My skin", background: { color: "#000000", image: "", fit: "fill" }, widgets: [] }),
  };

  /* ---------- state ---------- */
  let skin, sel = null, uid = 1;
  const stage = $("#stage"), items = $("#items"), bgimg = $("#bgimg");
  const tag = (w) => { if (!w._id) w._id = uid++; return w; };

  function load(s) {
    skin = s;
    skin.background = Object.assign({ color: "#000000", image: "", fit: "fill" }, skin.background || {});
    skin.widgets = (skin.widgets || []).map(tag);
    sel = null;
    renderAll();
  }
  function save() {
    try { localStorage.setItem("porthole-skin", JSON.stringify(clean())); } catch (e) { /* too big for storage: fine */ }
  }
  function clean() {
    return Object.assign({}, skin, { porthole: 1, widgets: skin.widgets.map(w => {
      const o = {}; for (const k in w) if (!k.startsWith("_")) o[k] = w[k]; return o; }) });
  }

  /* ---------- live values ---------- */
  let vals = {}, live = false;
  // on the website, only talk to 127.0.0.1 once the visitor asks to (browsers may show a permission prompt)
  let reach = LOCAL;
  function simulate() {
    const t = Date.now() / 1000;
    const wave = (a, b, s, p) => a + (b - a) * (0.5 + 0.5 * Math.sin(t / s + p));
    vals = { cpu: wave(8, 78, 6, 0), gpu: wave(20, 96, 9, 1), ram: wave(41, 63, 20, 2), ram_used: 13.2 + 4 * Math.sin(t / 20), ram_total: 32,
      vram: wave(30, 88, 14, 3), vram_used: 5.1, vram_total: 8, gpu_temp: wave(48, 74, 11, 4), cpu_ghz: wave(3.6, 4.9, 5, 0),
      down: wave(2e3, 4e6, 4, 1), up: wave(1e3, 3e5, 5, 2) };
  }
  const pad = (n) => String(n).padStart(2, "0");
  const rate = (b) => { if (b == null) return "--"; for (const u of ["B/s", "KB/s", "MB/s"]) { if (b < 1024) return `${b.toFixed(0)} ${u}`; b /= 1024; } return `${b.toFixed(1)} GB/s`; };
  function textFor(src, custom) {
    const d = new Date(), v = vals;
    const pct = (k) => v[k] == null ? "--" : `${v[k].toFixed(0)}%`;
    switch (src) {
      case "clock": return `${pad(d.getHours())}:${pad(d.getMinutes())}`;
      case "clock_s": return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
      case "clock12": { const h = d.getHours() % 12 || 12; return `${h}:${pad(d.getMinutes())} ${d.getHours() < 12 ? "AM" : "PM"}`; }
      case "date": return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()}`;
      case "day": return d.toLocaleDateString("en-GB", { weekday: "long" }).toUpperCase();
      case "cpu": case "gpu": case "ram": case "vram": return pct(src);
      case "gpu_temp": return v.gpu_temp == null ? "--" : `${v.gpu_temp.toFixed(0)}°C`;
      case "cpu_ghz": return v.cpu_ghz ? `${v.cpu_ghz.toFixed(1)} GHz` : "--";
      case "ram_used": return v.ram == null ? "--" : `${v.ram_used.toFixed(1)}/${v.ram_total.toFixed(0)} GB`;
      case "vram_used": return v.vram == null ? "--" : `${v.vram_used.toFixed(1)}/${v.vram_total.toFixed(0)} GB`;
      case "down": return "DL " + rate(v.down);
      case "up": return "UL " + rate(v.up);
      default: return custom || "";
    }
  }
  const autoColor = (p) => p == null ? "#6e7480" : p < 60 ? "#3ddc84" : p < 85 ? "#e7c368" : "#ff4d5e";

  /* ---------- drawing ---------- */
  const shadowCss = (w) => w.shadow === false ? "none" : "1px 1px 0 rgba(0,0,0,.78)";
  const fitCss = { fill: "cover", fit: "contain", stretch: "fill" };

  function renderAll() {
    const b = skin.background;
    stage.style.backgroundColor = b.color;
    if (b.image) { bgimg.src = b.image; bgimg.hidden = false; bgimg.style.objectFit = fitCss[b.fit] || "cover"; }
    else { bgimg.hidden = true; bgimg.removeAttribute("src"); }
    items.textContent = "";
    for (const w of skin.widgets) items.appendChild(build(w));
    updateValues();
    renderLayers();
    renderProps();
    gifHint();
    save();
  }

  function build(w) {
    const el = document.createElement("div");
    el.className = "it" + (sel === w ? " is-sel" : "");
    el.dataset.id = w._id;
    place(el, w);
    if (w.type === "image") {
      const im = document.createElement("img"); im.src = w.src || ""; im.alt = "";
      im.style.objectFit = fitCss[w.fit || "fit"]; el.appendChild(im);
    } else if (w.type === "text") {
      const t = document.createElement("div"); t.className = "txt";
      t.style.justifyContent = { left: "flex-start", center: "center", right: "flex-end" }[w.align || "left"];
      t.style.fontFamily = FONTS[w.font || "pixel"]; t.style.fontSize = (w.size || 28) + "px";
      t.style.color = w.color || "#fff"; t.style.textShadow = shadowCss(w);
      el.appendChild(t);
    } else if (w.type === "bar") {
      const bar = document.createElement("div"); bar.className = "bar";
      const r = w.style === "rounded" ? Math.floor(Math.min(w.w, w.h) / 2) : 0;
      if (w.style === "segments") {
        const s = document.createElement("div"); s.className = "segs";
        s.style.flexDirection = w.dir === "v" ? "column-reverse" : "row";
        for (let i = 0; i < Math.max(2, w.segments || 20); i++) s.appendChild(document.createElement("i"));
        bar.appendChild(s);
      } else {
        bar.style.background = w.track || "#1a2230"; bar.style.borderRadius = r + "px";
        const f = document.createElement("div"); f.className = "fill"; f.style.borderRadius = r + "px"; bar.appendChild(f);
      }
      if (w.outline) bar.style.boxShadow = `0 0 0 1px ${w.outline}`;
      el.appendChild(bar);
      const cap = document.createElement("div"); cap.className = "cap";
      cap.style.fontFamily = FONTS[w.font || "pixel"]; cap.style.fontSize = (w.size || 18) + "px";
      cap.style.color = w.text || "#e6e6e6"; cap.style.textShadow = shadowCss(w);
      cap.innerHTML = "<span></span><span></span>";
      el.appendChild(cap);
    }
    const g = document.createElement("div"); g.className = "grip"; el.appendChild(g);
    return el;
  }
  function place(el, w) { Object.assign(el.style, { left: w.x + "px", top: w.y + "px", width: w.w + "px", height: w.h + "px" }); }

  function updateValues() {
    for (const el of items.children) {
      const w = skin.widgets.find(x => x._id == el.dataset.id); if (!w) continue;
      if (w.type === "text") el.firstChild.textContent = textFor(w.source || "custom", w.text);
      else if (w.type === "bar") {
        const v = vals[w.metric || "cpu"], frac = v == null ? 0 : Math.max(0, Math.min(1, v / 100));
        const col = w.autocolor ? autoColor(v) : (w.color || "#3ddc84");
        const bar = el.firstChild;
        if (w.style === "segments") {
          const segs = bar.firstChild.children, lit = Math.round(segs.length * frac);
          for (let i = 0; i < segs.length; i++) segs[i].style.background = i < lit ? col : (w.track || "#1a2230");
        } else {
          const f = bar.firstChild; f.style.background = col;
          if (w.dir === "v") Object.assign(f.style, { left: 0, right: 0, bottom: 0, top: "auto", height: (frac * 100) + "%", width: "auto" });
          else Object.assign(f.style, { left: 0, top: 0, bottom: 0, width: (frac * 100) + "%", height: "auto" });
        }
        const cap = el.querySelector(".cap");
        const label = w.show_label === false ? "" : (w.label ?? BAR_METRICS[w.metric] ?? "");
        const value = w.show_value === false ? "" : (w.metric === "gpu_temp" ? textFor("gpu_temp") : textFor(w.metric));
        cap.children[0].textContent = label; cap.children[1].textContent = value;
      }
    }
  }

  const nameOf = (w) => w.type === "bar" ? `Bar: ${w.label || BAR_METRICS[w.metric]}` :
    w.type === "text" ? (w.source === "custom" ? `Text: ${w.text || ""}` : SOURCES[w.source] || "Text") : "Sticker";
  function renderLayers() {
    const ol = $("#layers"); ol.textContent = "";
    [...skin.widgets].reverse().forEach(w => {
      const li = document.createElement("li"); if (w === sel) li.className = "is-sel";
      const sw = document.createElement("span"); sw.className = "sw";
      sw.style.background = w.type === "bar" ? (w.autocolor ? "#3ddc84" : w.color) : w.type === "text" ? w.color : "#888";
      li.append(sw, document.createTextNode(nameOf(w)));
      li.onclick = () => select(w);
      ol.appendChild(li);
    });
    const li = document.createElement("li"); if (!sel) li.className = "is-sel";
    li.textContent = "Background"; li.onclick = () => select(null); ol.appendChild(li);
  }

  function gifHint() {
    const gif = (s) => typeof s === "string" && s.startsWith("data:image/gif");
    $("#gifhint").hidden = !gif(skin.background.image);
  }

  /* ---------- properties panel ---------- */
  function field(label, input) { const l = document.createElement("label"); l.className = "row"; l.append(label, input); return l; }
  function inp(type, value, on, attrs = {}) {
    const i = document.createElement("input"); i.type = type;
    if (type === "checkbox") i.checked = !!value; else i.value = value ?? "";
    Object.assign(i, attrs);
    i.addEventListener(type === "text" || type === "number" || type === "range" ? "input" : "change", () =>
      on(type === "checkbox" ? i.checked : type === "number" || type === "range" ? Number(i.value) : i.value));
    return i;
  }
  function sel_(opts, value, on) {
    const s = document.createElement("select");
    for (const [k, v] of Object.entries(opts)) { const o = new Option(v, k); s.add(o); }
    s.value = value; s.onchange = () => on(s.value); return s;
  }
  function check(label, value, on) { const l = document.createElement("label"); l.className = "check"; l.append(inp("checkbox", value, on), label); return l; }
  const set = (w, k, rebuild = true) => (v) => { w[k] = v; if (rebuild) refresh(w); else save(); };
  function refresh(w) {
    const old = items.querySelector(`[data-id="${w._id}"]`);
    if (old) old.replaceWith(build(w));
    updateValues(); renderLayers(); save();
  }

  function renderProps() {
    const body = $("#propBody"); body.textContent = "";
    const w = sel;
    if (!w) {
      $("#propTitle").textContent = "Background";
      const b = skin.background;
      body.append(
        field("Skin name", inp("text", skin.name || "", v => { skin.name = v; save(); })),
        field("Colour", inp("color", b.color, v => { b.color = v; stage.style.backgroundColor = v; save(); })),
        field("Picture fit", sel_({ fill: "Fill (crop edges)", fit: "Whole picture", stretch: "Stretch" }, b.fit, v => { b.fit = v; renderAll(); })),
      );
      const acts = document.createElement("div"); acts.className = "acts";
      const pick = btn("Choose picture…", () => $("#fileBg").click());
      acts.append(pick);
      if (b.image) acts.append(btn("Remove picture", () => { b.image = ""; renderAll(); }, "btn--danger"));
      body.append(acts);
      const n = document.createElement("p"); n.className = "note";
      n.textContent = "Click an item on the screen to change it. Drag to move, pull the corner to resize, arrow keys nudge (Shift = 10 px), Delete removes.";
      body.append(n);
      return;
    }
    $("#propTitle").textContent = w.type === "bar" ? "Bar" : w.type === "text" ? "Text" : "Sticker";
    const xywh = document.createElement("div"); xywh.className = "xywh";
    for (const k of ["x", "y", "w", "h"]) {
      const l = document.createElement("label"); l.append(k.toUpperCase(), inp("number", w[k], v => { w[k] = Math.round(v) || 0; place(items.querySelector(`[data-id="${w._id}"]`), w); save(); }, { min: k === "w" || k === "h" ? 1 : -480, max: 960 }));
      xywh.append(l);
    }
    if (w.type === "bar") {
      body.append(
        field("Shows", sel_(BAR_METRICS, w.metric, v => { w.metric = v; if (!w.label || Object.values(BAR_METRICS).includes(w.label)) w.label = BAR_METRICS[v].toUpperCase(); refresh(w); renderProps(); })),
        field("Label", inp("text", w.label ?? "", set(w, "label"))),
        field("Style", sel_({ solid: "Solid", rounded: "Rounded", segments: "Segments" }, w.style || "solid", v => { w.style = v; refresh(w); renderProps(); })),
        field("Direction", sel_({ h: "Across", v: "Upwards" }, w.dir || "h", v => { w.dir = v; refresh(w); })),
      );
      if (w.style === "segments") body.append(field("Segments", inp("number", w.segments || 20, v => { w.segments = Math.max(2, Math.min(60, v | 0)); refresh(w); }, { min: 2, max: 60 })));
      body.append(
        check("Traffic-light colour (green / amber / red)", w.autocolor, v => { w.autocolor = v; refresh(w); }),
        field("Bar colour", inp("color", w.color || "#3ddc84", v => { w.color = v; w.autocolor = false; refresh(w); renderProps(); })),
        field("Empty part", inp("color", w.track || "#1a2230", set(w, "track"))),
        field("Outline", sel_({ "": "None", custom: "On" }, w.outline ? "custom" : "", v => { w.outline = v ? (w.outline || "#ffffff") : ""; refresh(w); renderProps(); })),
      );
      if (w.outline) body.append(field("Outline colour", inp("color", w.outline, set(w, "outline"))));
      body.append(
        check("Show label", w.show_label !== false, v => { w.show_label = v; refresh(w); }),
        check("Show value", w.show_value !== false, v => { w.show_value = v; refresh(w); }),
        field("Text colour", inp("color", w.text || "#e6e6e6", set(w, "text"))),
        field("Font", sel_({ pixel: "Pixel", clean: "Clean", serif: "Serif", mono: "Mono" }, w.font || "pixel", set(w, "font"))),
        field("Text size", inp("range", w.size || 18, set(w, "size"), { min: 8, max: 60 })),
      );
    } else if (w.type === "text") {
      body.append(field("Shows", sel_(SOURCES, w.source || "custom", v => { w.source = v; refresh(w); renderProps(); })));
      if ((w.source || "custom") === "custom") body.append(field("Text", inp("text", w.text || "", set(w, "text"))));
      body.append(
        field("Colour", inp("color", w.color || "#ffffff", set(w, "color"))),
        field("Font", sel_({ pixel: "Pixel", clean: "Clean", serif: "Serif", mono: "Mono" }, w.font || "pixel", set(w, "font"))),
        field("Size", inp("range", w.size || 28, set(w, "size"), { min: 8, max: 160 })),
        field("Align", sel_({ left: "Left", center: "Centre", right: "Right" }, w.align || "left", set(w, "align"))),
      );
    } else {
      body.append(
        field("Fit", sel_({ fit: "Whole picture", fill: "Fill (crop)", stretch: "Stretch" }, w.fit || "fit", set(w, "fit"))),
        actsOf(btn("Replace picture…", () => { replaceTarget = w; $("#fileSticker").click(); })),
      );
    }
    if (w.type !== "image") body.append(check("Shadow behind text", w.shadow !== false, set(w, "shadow")));
    body.append(xywh);
    body.append(actsOf(
      btn("Bring forward", () => move(w, 1)), btn("Send back", () => move(w, -1)),
      btn("Duplicate", () => dup(w)), btn("Delete", () => remove(w), "btn--danger"),
    ));
  }
  function btn(text, on, cls = "") { const b = document.createElement("button"); b.className = "btn " + cls; b.textContent = text; b.onclick = on; return b; }
  function actsOf(...bs) { const d = document.createElement("div"); d.className = "acts"; d.append(...bs); return d; }

  function select(w) {
    sel = w;
    for (const el of items.children) el.classList.toggle("is-sel", w && el.dataset.id == w._id);
    renderLayers(); renderProps();
  }
  function move(w, d) {
    const a = skin.widgets, i = a.indexOf(w), j = i + d;
    if (j < 0 || j >= a.length) return;
    [a[i], a[j]] = [a[j], a[i]]; renderAll();
  }
  function dup(w) {
    const c = JSON.parse(JSON.stringify(clean().widgets[skin.widgets.indexOf(w)]));
    c.x += 8; c.y += 8; tag(c); skin.widgets.push(c); sel = c; renderAll();
  }
  function remove(w) { skin.widgets.splice(skin.widgets.indexOf(w), 1); sel = null; renderAll(); }
  function add(w) { tag(w); skin.widgets.push(w); sel = w; renderAll(); }

  /* ---------- adding ---------- */
  const ADD = {
    bar: () => seg("cpu", "CPU", 240, { autocolor: false, color: "#00e5ff" }),
    vbar: () => ({ type: "bar", metric: "gpu", label: "GPU", x: 140, y: 200, w: 40, h: 160, dir: "v", style: "rounded", color: "#00e5ff", track: "#0f2233", autocolor: false, text: "#e6eef6", size: 18, font: "pixel", show_label: true, show_value: true, shadow: true }),
    clock: () => txt("clock", 20, 40, 280, 80, 80, "#ffffff", "center"),
    date: () => txt("date", 20, 130, 280, 28, 24, "#9fb4cc", "center"),
    value: () => txt("cpu", 20, 200, 140, 40, 36, "#00e5ff"),
    label: () => txt("custom", 20, 200, 280, 36, 32, "#ffffff", "center", { text: "Ahoy!" }),
  };
  document.querySelectorAll("[data-add]").forEach(b => b.onclick = () => add(ADD[b.dataset.add]()));

  for (const [name, make] of Object.entries(PRESETS)) {
    const b = btn(name, () => { if (skin.widgets.length && !confirm(`Replace your skin with “${name}”? Your pictures and items will be cleared.`)) return; load(make()); });
    $("#presets").append(b);
  }

  /* ---------- pictures ---------- */
  const readURL = (file) => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = no; r.readAsDataURL(file); });
  async function shrink(file, maxW, maxH) {
    const url = await readURL(file);
    if (file.type === "image/gif") return { url, w: 0, h: 0 };  // keep the animation as it is
    const im = new Image(); im.src = url; await im.decode();
    const k = Math.min(1, maxW / im.naturalWidth, maxH / im.naturalHeight);
    const c = document.createElement("canvas");
    c.width = Math.max(1, Math.round(im.naturalWidth * k)); c.height = Math.max(1, Math.round(im.naturalHeight * k));
    c.getContext("2d").drawImage(im, 0, 0, c.width, c.height);
    const png = file.type === "image/png" || file.type === "image/webp";
    return { url: c.toDataURL(png ? "image/png" : "image/jpeg", 0.9), w: c.width, h: c.height };
  }
  async function natural(url) { const im = new Image(); im.src = url; await im.decode(); return [im.naturalWidth, im.naturalHeight]; }
  function tooBig(file) {
    if (file.size > 25 * 1024 * 1024) { msg(`${file.name} is ${(file.size / 1048576).toFixed(0)} MB. Please use a picture under 25 MB.`); return true; }
    if (!file.type.startsWith("image/")) { msg(`${file.name} is not a picture.`); return true; }
    return false;
  }
  async function setBackground(file) {
    if (tooBig(file)) return;
    const r = await shrink(file, 640, 960);
    skin.background.image = r.url; sel = null; renderAll();
    msg(file.type === "image/gif" ? "Background GIF added." : "Background picture added.");
  }
  let replaceTarget = null;
  async function addSticker(file) {
    if (tooBig(file)) return;
    const r = await shrink(file, 640, 640);
    const [nw, nh] = await natural(r.url);
    if (replaceTarget) { replaceTarget.src = r.url; const t = replaceTarget; replaceTarget = null; refresh(t); return; }
    const k = Math.min(1, 140 / nw, 140 / nh);
    add({ type: "image", src: r.url, fit: "fit", x: Math.round((W - nw * k) / 2), y: Math.round((H - nh * k) / 2), w: Math.round(nw * k), h: Math.round(nh * k) });
  }
  const wireDrop = (zone, fileInput, handler) => {
    zone.onclick = () => fileInput.click();
    zone.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fileInput.click(); } };
    zone.ondragover = (e) => { e.preventDefault(); zone.classList.add("is-over"); };
    zone.ondragleave = () => zone.classList.remove("is-over");
    zone.ondrop = (e) => { e.preventDefault(); zone.classList.remove("is-over"); const f = e.dataTransfer.files[0]; if (f) handler(f); };
    fileInput.onchange = () => { const f = fileInput.files[0]; fileInput.value = ""; if (f) handler(f); };
  };
  wireDrop($("#dropBg"), $("#fileBg"), setBackground);
  wireDrop($("#dropSticker"), $("#fileSticker"), addSticker);

  // dropping straight onto the screen: two zones, background or sticker
  const veil = $("#dropveil");
  let dragDepth = 0;
  const hasFiles = (e) => [...(e.dataTransfer?.types || [])].includes("Files");
  stage.addEventListener("dragenter", (e) => { if (!hasFiles(e)) return; e.preventDefault(); dragDepth++; veil.classList.add("is-on"); });
  stage.addEventListener("dragleave", () => { if (--dragDepth <= 0) { dragDepth = 0; veil.classList.remove("is-on"); } });
  stage.addEventListener("dragover", (e) => {
    if (!hasFiles(e)) return; e.preventDefault();
    veil.querySelectorAll(".zone").forEach(z => z.classList.toggle("is-over", z.contains(e.target)));
  });
  stage.addEventListener("drop", (e) => {
    e.preventDefault(); dragDepth = 0; veil.classList.remove("is-on");
    const f = e.dataTransfer.files[0]; if (!f) return;
    const z = e.target.closest?.("[data-zone]");
    (z && z.dataset.zone === "bg") || (!z && !skin.background.image) ? setBackground(f) : addSticker(f);
  });
  // a picture dropped anywhere else on the page shouldn't open it in the tab
  window.addEventListener("dragover", (e) => e.preventDefault());
  window.addEventListener("drop", (e) => e.preventDefault());

  /* ---------- moving and resizing ---------- */
  let drag = null;
  const snap = (v) => $("#snap").checked ? Math.round(v / 4) * 4 : Math.round(v);
  const scale = () => stage.getBoundingClientRect().width / W || 1;
  stage.addEventListener("pointerdown", (e) => {
    const el = e.target.closest(".it");
    if (!el) { select(null); stage.focus(); return; }
    const w = skin.widgets.find(x => x._id == el.dataset.id);
    if (sel !== w) select(w);
    drag = { w, el, sx: e.clientX, sy: e.clientY, x: w.x, y: w.y, ww: w.w, hh: w.h, resize: e.target.classList.contains("grip") };
    stage.setPointerCapture(e.pointerId);
    stage.focus({ preventScroll: true });
    e.preventDefault();
  });
  stage.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const k = scale(), dx = (e.clientX - drag.sx) / k, dy = (e.clientY - drag.sy) / k, w = drag.w;
    if (drag.resize) {
      w.w = Math.max(4, snap(drag.ww + dx)); w.h = Math.max(4, snap(drag.hh + dy));
      if (w.type === "bar" && w.style === "segments") { drag.el.replaceWith(drag.el = build(w)); updateValues(); }
    } else { w.x = snap(drag.x + dx); w.y = snap(drag.y + dy); }
    place(drag.el, w);
    $("#pos").textContent = `x ${w.x}  y ${w.y}  ·  ${w.w} × ${w.h}`;
  });
  const endDrag = () => { if (!drag) return; drag = null; renderProps(); save(); };
  stage.addEventListener("pointerup", endDrag);
  stage.addEventListener("pointercancel", endDrag);
  stage.addEventListener("keydown", (e) => {
    if (!sel) return;
    const step = e.shiftKey ? 10 : 1, k = e.key;
    if (k.startsWith("Arrow")) {
      e.preventDefault();
      if (k === "ArrowLeft") sel.x -= step; if (k === "ArrowRight") sel.x += step;
      if (k === "ArrowUp") sel.y -= step; if (k === "ArrowDown") sel.y += step;
      place(items.querySelector(`[data-id="${sel._id}"]`), sel); renderProps(); save();
    } else if (k === "Delete" || k === "Backspace") { e.preventDefault(); remove(sel); }
    else if ((e.ctrlKey || e.metaKey) && k.toLowerCase() === "d") { e.preventDefault(); dup(sel); }
    else if (k === "Escape") select(null);
  });
  $("#grid").onchange = (e) => stage.classList.toggle("is-grid", e.target.checked);

  /* ---------- the app on this PC ---------- */
  const pill = $("#appPill");
  async function call(path, opts = {}) {
    const ctl = new AbortController(); const t = setTimeout(() => ctl.abort(), opts.timeout || 2500);
    try { return await fetch(API + path, Object.assign({ signal: ctl.signal, cache: "no-store" }, opts)); }
    finally { clearTimeout(t); }
  }
  async function probe() {
    try {
      const r = await call("/api/status");
      const j = await r.json();
      live = j.app === "porthole";
    } catch { live = false; }
    pill.textContent = live ? "Porthole app found on this PC · live stats" :
      reach ? "Porthole app not found · showing sample stats" : "Showing sample stats";
    pill.classList.toggle("is-ok", live);
  }
  async function tick() {
    if (live) {
      try { const r = await call("/api/stats", { timeout: 1500 }); vals = await r.json(); }
      catch { live = false; simulate(); probe(); }
    } else simulate();
    updateValues();
  }
  function msg(t) { $("#sendMsg").textContent = t; }

  $("#btnSend").onclick = async () => {
    reach = true;
    msg("Sending…");
    try {
      const r = await call("/api/skin", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(clean()), timeout: 30000 });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.error || r.status);
      msg("On the screen now. A full-screen GIF takes a few seconds per frame; everything else updates every second.");
      probe();
    } catch (e) {
      msg("Couldn't reach the Porthole app on this PC. Is launcher.exe running? If your browser blocked it, use “Download skin” and pick the file in the launcher (Custom skin…).");
    }
  };
  $("#btnSave").onclick = () => {
    const blob = new Blob([JSON.stringify(clean(), null, 1)], { type: "application/json" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob);
    a.download = ((skin.name || "skin").replace(/[^\w\- ]+/g, "").trim() || "skin") + ".porthole.json";
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
    msg("Skin downloaded. Pictures are inside the file.");
  };
  $("#btnOpen").onclick = () => $("#fileSkin").click();
  $("#fileSkin").onchange = async (e) => {
    const f = e.target.files[0]; e.target.value = ""; if (!f) return;
    try { const s = JSON.parse(await f.text()); if (!Array.isArray(s.widgets)) throw 0; load(s); msg(`Opened ${f.name}.`); }
    catch { msg(`${f.name} isn't a Porthole skin.`); }
  };
  $("#btnClear").onclick = () => { if (confirm("Start with an empty screen? Your current skin will be cleared.")) load(PRESETS.Empty()); };

  /* ---------- start ---------- */
  simulate();
  let start = null;
  try { start = JSON.parse(localStorage.getItem("porthole-skin") || "null"); } catch { /* ignore */ }
  load(start && Array.isArray(start.widgets) ? start : PRESETS["Night watch"]());
  // opened from the app itself: start from what's on the screen now
  if (LOCAL && !start) call("/api/skin").then(r => r.json()).then(s => { if (s && Array.isArray(s.widgets)) load(s); }).catch(() => {});
  if (reach) probe(); else pill.textContent = "Showing sample stats";
  setInterval(tick, 1000);
  setInterval(() => { if (reach && !live) probe(); }, 6000);
})();
