// OtO satellite map card: live zones over Esri World Imagery, with an Align mode
// to place the OtO on its mounting spot and turn the zones until they line up.
// Pins come from the integration in meters (nozzle frame: x right, y toward the
// nozzle's home direction), so the only unknowns are position and compass bearing.

const BASE = new URL(".", import.meta.url).href;
const ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer";
const TILES = ESRI + "/tile/{z}/{y}/{x}";
const ATTRIBUTION =
  'Tiles &copy; <a href="https://www.esri.com/" target="_blank" rel="noopener">Esri</a> &mdash; ' +
  "Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community";

let leafletP, cssP;
const loadLeaflet = () => (leafletP ||= import(BASE + "leaflet/leaflet-src.esm.js"));
const loadCss = () => (cssP ||= fetch(BASE + "leaflet/leaflet.css").then((r) => r.text()));

// Deepest zoom with real imagery at this spot (Esri serves a "no data" tile past it).
async function deepestZoom(lat, lon) {
  const tile = (z) => {
    const n = 2 ** z, r = (lat * Math.PI) / 180;
    return [Math.floor(((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2) * n), Math.floor(((lon + 180) / 360) * n)];
  };
  const has = await Promise.all([20, 21, 22, 23].map(async (z) => {
    try {
      const [y, x] = tile(z);
      const j = await (await fetch(`${ESRI}/tilemap/${z}/${y}/${x}/1/1`)).json();
      return j.data && j.data[0] === 1 ? z : 0;
    } catch (e) {
      return 0;
    }
  }));
  return Math.max(19, ...has);
}

const rad = (d) => (d * Math.PI) / 180;
// meters per degree at this latitude (WGS84)
const mPerLat = (lat) => 111132.92 - 559.82 * Math.cos(2 * rad(lat)) + 1.175 * Math.cos(4 * rad(lat));
const mPerLon = (lat) => 111412.84 * Math.cos(rad(lat)) - 93.5 * Math.cos(3 * rad(lat));

function toLatLng(a, [x, y]) {
  const b = rad(a.bearing), s = a.scale;
  const east = s * (x * Math.cos(b) + y * Math.sin(b));
  const north = s * (-x * Math.sin(b) + y * Math.cos(b));
  return [a.lat + north / mPerLat(a.lat), a.lon + east / mPerLon(a.lat)];
}

function bearingTo(a, ll) {
  const n = (ll.lat - a.lat) * mPerLat(a.lat);
  const e = (ll.lng - a.lon) * mPerLon(a.lat);
  return ((Math.atan2(e, n) * 180) / Math.PI + 360) % 360;
}

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

function ago(iso) {
  if (!iso) return "no run in the last 89 days";
  const d = (Date.now() - Date.parse(iso)) / 86400000;
  if (d < 1) return "watered today";
  if (d < 2) return "watered yesterday";
  return `watered ${Math.floor(d)} days ago`;
}

class OtoMapCard extends HTMLElement {
  static getStubConfig(hass) {
    const e = Object.keys(hass.states).find((id) => id.startsWith("image.") && id.endsWith("zone_map"));
    return { entity: e || "" };
  }

  setConfig(config) {
    if (!config || !config.entity) throw new Error("Set entity: to your OtO zone map (image.…_zone_map)");
    this._config = { height: 420, labels: true, ...config };
    if (this._map) this._el.map.style.height = `${this._config.height}px`;
  }

  getCardSize() {
    return Math.ceil(this._config.height / 50) + 1;
  }

  getGridOptions() {
    // "auto": the card grows when the Align panel opens instead of spilling over the next card
    return { columns: "full", rows: "auto", min_columns: 6 };
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._built) this._build();
    const st = hass.states[this._config.entity];
    const key = st ? `${st.state}|${st.last_updated}` : "missing";
    if (key !== this._lastKey) {
      this._lastKey = key;
      this._fetch();
    }
  }

  connectedCallback() {
    if (this._map) setTimeout(() => this._map.invalidateSize(), 0);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
    this._timer = null;
  }

  // ---- data ----

  async _fetch() {
    if (!this._hass) return;
    if (!this._timer) this._timer = setInterval(() => this._fetch(), 120000); // keep "days ago" fresh
    try {
      this._data = await this._hass.connection.sendMessagePromise({ type: "oto/map", entity_id: this._config.entity });
      this._error = null;
    } catch (err) {
      this._error = err.message || String(err);
    }
    if (!this._aligning) this._anchor = this._savedAnchor();
    await this._ready;
    if (!this._config.max_native_zoom && !this._probed) {
      this._probed = true;
      deepestZoom(this._anchor.lat, this._anchor.lon).then((z) => {
        if (z !== this._tiles.options.maxNativeZoom) {
          this._tiles.options.maxNativeZoom = z;
          this._tiles.redraw();
        }
      });
    }
    this._draw(!this._fitted);
  }

  _savedAnchor() {
    const a = this._data && this._data.anchor;
    if (a) return { ...a };
    const c = this._hass.config;
    return { lat: c.latitude, lon: c.longitude, bearing: 0, scale: 1, unplaced: true };
  }

  // ---- layout ----

  _build() {
    this._built = true;
    const root = this.attachShadow({ mode: "open" });
    root.innerHTML = `
      <style id="lcss"></style>
      <style>
        ha-card { overflow: hidden; }
        .head { display: flex; align-items: center; gap: 8px; padding: 12px 16px 8px; }
        .title { font-size: 16px; font-weight: 600; flex: 1; }
        .status { font-size: 13px; color: var(--secondary-text-color); }
        .status.on { color: #17a34a; font-weight: 600; }
        #map { width: 100%; background: #26303a; }
        .note { padding: 8px 16px; font-size: 13px; color: var(--secondary-text-color); }
        .note.warn { color: var(--warning-color, #b26a00); }
        .note.err { color: var(--error-color, #c62828); }
        .legend { display: flex; flex-wrap: wrap; gap: 4px 12px; padding: 8px 16px 12px; font-size: 12px; color: var(--secondary-text-color); align-items: center; }
        .sw { display: inline-block; width: 12px; height: 10px; border: 1px solid #2f4b63; vertical-align: -1px; margin-right: 4px; }
        button { font: inherit; font-size: 13px; padding: 6px 10px; border-radius: 6px; cursor: pointer;
          border: 1px solid var(--divider-color, #ccc); background: var(--card-background-color, #fff); color: var(--primary-text-color); }
        button.primary { background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); border-color: var(--primary-color, #03a9f4); }
        button:disabled { opacity: .5; cursor: default; }
        .align { display: none; padding: 10px 16px 12px; border-top: 1px solid var(--divider-color, #ddd); font-size: 13px; }
        .align.on { display: block; }
        .align button { padding: 6px 8px; min-width: 44px; }
        .align p { margin: 0 0 8px; color: var(--secondary-text-color); }
        .row { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin: 6px 0; }
        .row label { min-width: 64px; color: var(--secondary-text-color); }
        .row input[type=range] { flex: 1; min-width: 120px; }
        .val { min-width: 64px; font-variant-numeric: tabular-nums; }
        .leaflet-container { font: inherit; }
        .oto-label { background: rgba(255,255,255,.85); border: 0; box-shadow: none; padding: 1px 5px; font-size: 11px; font-weight: 600; color: #1d2b36; }
        .oto-label::before { display: none; }
        .oto-label.off { color: #7b858d; }
        .far .oto-label { display: none; }
        .oto-active { animation: oto-pulse 1.6s ease-in-out infinite; }
        @keyframes oto-pulse { 50% { opacity: .45; } }
        .oto-dot { width: 14px; height: 14px; border-radius: 50%; background: #333; border: 2px solid #fff; box-shadow: 0 0 0 1px #0006; box-sizing: border-box; }
        .oto-dot.on { background: #17a34a; }
        .oto-dot.drag { width: 22px; height: 22px; background: #ff9800; cursor: move; }
        .oto-handle { width: 26px; height: 26px; border-radius: 50%; background: #ff9800; border: 2px solid #fff; box-shadow: 0 0 0 1px #0006;
          box-sizing: border-box; color: #fff; font: 700 14px/22px sans-serif; text-align: center; cursor: grab; }
      </style>
      <ha-card>
        <div class="head">
          <div class="title"></div>
          <div class="status"></div>
          <button id="alignBtn" hidden>Align</button>
        </div>
        <div id="map"></div>
        <div class="note" id="note" hidden></div>
        <div class="align" id="align">
          <p>Drag the orange dot onto the spot where your OtO is mounted, then drag the arrow until the zones sit on the lawn and beds.
             The white dashed line is the wall the OtO is mounted on. Fine-tune with the buttons.</p>
          <div class="row"><label>Turn</label>
            <button data-rot="-5">⟲ 5°</button><button data-rot="-1">⟲ 1°</button><button data-rot="-0.2">⟲ 0.2°</button>
            <button data-rot="0.2">⟳ 0.2°</button><button data-rot="1">⟳ 1°</button><button data-rot="5">⟳ 5°</button>
            <span class="val" id="bearingVal"></span></div>
          <div class="row"><label>Move</label>
            <button data-mv="0,0.1">↑</button><button data-mv="0,-0.1">↓</button><button data-mv="-0.1,0">←</button><button data-mv="0.1,0">→</button>
            <span class="val">10 cm steps</span></div>
          <div class="row"><label>Scale</label>
            <input type="range" id="scale" min="90" max="110" step="0.5"><span class="val" id="scaleVal"></span></div>
          <div class="row" style="margin-top:10px">
            <button class="primary" id="saveBtn">Save</button><button id="cancelBtn">Cancel</button>
            <span class="val" id="saveMsg"></span></div>
        </div>
        <div class="legend" id="legend"></div>
      </ha-card>`;
    const $ = (s) => root.querySelector(s);
    this._el = {
      title: $(".title"), status: $(".status"), map: $("#map"), note: $("#note"), legend: $("#legend"),
      alignBtn: $("#alignBtn"), align: $("#align"), bearingVal: $("#bearingVal"), scale: $("#scale"),
      scaleVal: $("#scaleVal"), saveBtn: $("#saveBtn"), cancelBtn: $("#cancelBtn"), saveMsg: $("#saveMsg"),
    };
    this._el.map.style.height = `${this._config.height}px`;
    this._el.alignBtn.addEventListener("click", () => this._startAlign());
    this._el.cancelBtn.addEventListener("click", () => this._endAlign(false));
    this._el.saveBtn.addEventListener("click", () => this._endAlign(true));
    root.querySelectorAll("[data-rot]").forEach((b) =>
      b.addEventListener("click", () => {
        this._anchor.bearing = (this._anchor.bearing + Number(b.dataset.rot) + 360) % 360;
        this._draw();
      }));
    root.querySelectorAll("[data-mv]").forEach((b) =>
      b.addEventListener("click", () => {
        const [e, n] = b.dataset.mv.split(",").map(Number);
        this._anchor.lat += n / mPerLat(this._anchor.lat);
        this._anchor.lon += e / mPerLon(this._anchor.lat);
        this._draw();
      }));
    this._el.scale.addEventListener("input", () => {
      this._anchor.scale = Number(this._el.scale.value) / 100;
      this._draw();
    });
    this._ready = this._initMap(root);
  }

  async _initMap(root) {
    const [L, css] = await Promise.all([loadLeaflet(), loadCss()]);
    this.L = L;
    root.querySelector("#lcss").textContent = css;
    const map = L.map(this._el.map, { zoomControl: true, maxZoom: 22, zoomSnap: 0.25, attributionControl: true });
    map.attributionControl.setPrefix('<a href="https://leafletjs.com" target="_blank" rel="noopener">Leaflet</a>');
    // Light seams between tiles at fractional zoom: Leaflet 1.9 places each tile with
    // translate3d, so each is its own compositor layer with antialiased edges, and the
    // overlapping edges add up under its plus-lighter blending. Place tiles with a 2D
    // translate so they paint into one layer (backport of Leaflet PR #10471).
    const Tiles = L.TileLayer.extend({
      _addTile(coords, container) {
        L.TileLayer.prototype._addTile.call(this, coords, container);
        const t = this._tiles[this._tileCoordsToKey(coords)];
        const p = t && L.DomUtil.getPosition(t.el);
        if (p) t.el.style.transform = `translate(${p.x}px,${p.y}px)`;
      },
    });
    this._tiles = new Tiles(TILES, { maxZoom: 22, maxNativeZoom: this._config.max_native_zoom || 19, attribution: ATTRIBUTION }).addTo(map);
    this._map = map;
    this._layer = L.layerGroup().addTo(map);
    const c = this._hass.config;
    map.setView([c.latitude, c.longitude], 19);
    new ResizeObserver(() => map.invalidateSize()).observe(this._el.map);
    // no names when zoomed far out; otherwise hide the ones that would overlap
    const labels = () => {
      this._el.map.classList.toggle("far", map.getZoom() < 19);
      this._declutter();
    };
    map.on("zoomend", labels);
    this._relabel = labels;
    labels();
  }

  // ---- drawing ----

  _reach() {
    const pts = (this._data?.zones || []).flatMap((z) => z.pins);
    return Math.max(4, ...pts.map(([x, y]) => Math.hypot(x, y)));
  }

  _draw(fit = false) {
    const L = this.L, d = this._data, a = this._anchor, el = this._el;
    if (!L || !a) return;
    el.title.textContent = d?.name || "OtO";
    const active = d?.zones?.find((z) => z.active);
    el.status.textContent = d ? (d.watering ? `watering${active ? " · " + active.name : ""}` : "idle") : "";
    el.status.className = "status" + (d?.watering ? " on" : "");
    el.alignBtn.hidden = !this._hass.user?.is_admin || this._aligning;
    el.note.hidden = !(this._error || a.unplaced) || this._aligning;
    el.note.className = "note" + (this._error ? " err" : " warn");
    el.note.textContent = this._error ? `Couldn't load the zones: ${this._error}`
      : "Not placed yet: the zones are drawn at your Home location, facing north. Press Align to put them where they belong.";
    if (d?.legend) {
      el.legend.innerHTML = "Last watered: " + d.legend.map((l) => `<span><i class="sw" style="background:${l.color}"></i>${esc(l.label)}</span>`).join("")
        + `<span><i class="sw" style="background:#17a34a"></i>watering now</span>`;
    }

    this._layer.clearLayers();
    this._labels = [];
    if (!d) return;
    const ll = (p) => toLatLng(a, p);
    const fade = this._aligning ? 0.25 : 0.55;

    if (d.wall) {
      L.polyline([ll(d.wall.a), ll(d.wall.b)], { color: "#fff", weight: 4, opacity: 0.9, dashArray: "8 6", interactive: false }).addTo(this._layer);
    }
    for (const z of d.zones) {
      const stroke = z.error ? "#ff5252" : z.disabled ? "#cfd6dc" : "#0d2a40";
      const fill = z.color === "none" ? "#ffffff" : z.color;
      const cls = z.active ? "oto-active" : "";
      const dash = z.disabled ? "5 4" : null;
      const pts = z.pins.map(ll);
      let shape, at;
      if (z.kind === "area") {
        shape = L.polygon(pts, { color: stroke, weight: 2, fillColor: fill, fillOpacity: z.color === "none" ? 0.05 : fade, dashArray: dash, className: cls });
        at = shape.getBounds().getCenter();
      } else if (z.kind === "line") {
        L.polyline(pts, { color: stroke, weight: 9, opacity: 0.9, dashArray: dash, interactive: false }).addTo(this._layer);
        shape = L.polyline(pts, { color: fill, weight: 5, opacity: 0.95, className: cls });
        at = pts[Math.floor(pts.length / 2)];
      } else {
        shape = L.featureGroup(pts.map((p) => L.circleMarker(p, { radius: 7, color: stroke, weight: 2, fillColor: fill, fillOpacity: 0.9, className: cls })));
        at = pts[0];
      }
      const above = z.kind === "spot";
      const info = `<b>${esc(z.name)}</b><br>${z.disabled ? "disabled" : esc(ago(z.last_done))}${z.area_m2 ? `<br>${z.area_m2} m²` : ""}${z.error ? "<br>last run errored" : ""}`;
      shape.bindPopup(info).addTo(this._layer);
      if (this._config.labels && z.name) {
        const tip = L.tooltip({ permanent: true, direction: above ? "top" : "center", offset: above ? [0, -8] : [0, 0], className: "oto-label" + (z.disabled ? " off" : ""), interactive: false })
          .setLatLng(at).setContent(esc(z.name)).addTo(this._layer);
        // running zone first, then enabled before disabled, then bigger zones
        this._labels.push({ tip, rank: [z.active ? 0 : 1, z.disabled ? 1 : 0, -(z.area_m2 || 0)] });
      }
    }

    const center = [a.lat, a.lon];
    if (this._aligning) {
      L.polyline([center, this._handlePos()], { color: "#ff9800", weight: 2, dashArray: "4 4", interactive: false }).addTo(this._layer);
      this._placeMarkers();
      el.bearingVal.textContent = `${a.bearing.toFixed(1)}°`;
      el.scale.value = String(Math.round(a.scale * 200) / 2);
      el.scaleVal.textContent = `${(a.scale * 100).toFixed(1)}%`;
    } else {
      L.marker(center, { interactive: false, icon: L.divIcon({ className: "", html: `<div class="oto-dot${d.watering ? " on" : ""}"></div>`, iconSize: [14, 14], iconAnchor: [7, 7] }) }).addTo(this._layer);
    }

    this._relabel?.();

    if (fit) {
      const pts = d.zones.flatMap((z) => z.pins.map(ll)).concat([center]);
      if (pts.length > 1) this._map.fitBounds(this.L.latLngBounds(pts), { padding: [24, 24], maxZoom: 21 });
      this._fitted = true;
    }
  }

  _declutter() {
    const items = (this._labels || []).map((l) => ({ ...l, el: l.tip.getElement() })).filter((l) => l.el);
    for (const l of items) l.el.style.visibility = "";
    if (this._el.map.classList.contains("far")) return;
    const cmp = (a, b) => { for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return a[i] - b[i]; return 0; };
    items.sort((a, b) => cmp(a.rank, b.rank));
    const pad = 2, shown = [];
    for (const l of items) {
      const r = l.el.getBoundingClientRect();
      const hit = shown.some((s) => r.left < s.right + pad && r.right > s.left - pad && r.top < s.bottom + pad && r.bottom > s.top - pad);
      if (hit) l.el.style.visibility = "hidden";
      else shown.push(r);
    }
  }

  _handlePos() {
    return toLatLng(this._anchor, [0, this._reach() + 1.5]);
  }

  // The two drag markers live outside the redrawn layer so a drag survives redraws.
  _makeMarkers() {
    const L = this.L, a = this._anchor;
    this._dot = L.marker([a.lat, a.lon], { draggable: true, zIndexOffset: 1000,
      icon: L.divIcon({ className: "", html: '<div class="oto-dot drag"></div>', iconSize: [22, 22], iconAnchor: [11, 11] }) });
    this._dot.on("drag", (e) => { a.lat = e.latlng.lat; a.lon = e.latlng.lng; this._redrawSoon(); });
    this._handle = L.marker(this._handlePos(), { draggable: true, zIndexOffset: 1000,
      icon: L.divIcon({ className: "", html: '<div class="oto-handle">↑</div>', iconSize: [26, 26], iconAnchor: [13, 13] }) });
    this._handle.on("dragstart", () => { this._turning = true; });
    this._handle.on("drag", (e) => { this._anchor.bearing = bearingTo(this._anchor, e.latlng); this._redrawSoon(); });
    this._handle.on("dragend", () => { this._turning = false; this._draw(); });
    this._dot.addTo(this._map);
    this._handle.addTo(this._map);
  }

  _placeMarkers() {
    if (!this._dot) this._makeMarkers();
    const a = this._anchor;
    if (!this._dot.dragging?._draggable?._moving) this._dot.setLatLng([a.lat, a.lon]);
    if (!this._turning) this._handle.setLatLng(this._handlePos());
    const arrow = this._handle.getElement()?.firstChild;
    if (arrow) arrow.style.transform = `rotate(${a.bearing}deg)`;
  }

  _removeMarkers() {
    this._dot?.remove();
    this._handle?.remove();
    this._dot = this._handle = null;
  }

  _redrawSoon() {
    if (this._raf) return;
    this._raf = requestAnimationFrame(() => { this._raf = null; this._draw(); });
  }

  _startAlign() {
    this._aligning = true;
    this._anchor = this._savedAnchor();
    delete this._anchor.unplaced;
    this._el.align.classList.add("on");
    this._el.saveMsg.textContent = "";
    this._draw();
    // show the whole turning circle so the arrow is on screen
    const a = this._anchor, r = this._reach() + 2.5;
    const ring = [0, 90, 180, 270].map((deg) => toLatLng({ ...a, bearing: a.bearing + deg }, [0, r]));
    this._map.fitBounds(this.L.latLngBounds(ring), { padding: [16, 16], maxZoom: 21 });
  }

  async _endAlign(save) {
    if (save) {
      const a = this._anchor;
      this._el.saveBtn.disabled = true;
      this._el.saveMsg.textContent = "Saving…";
      try {
        const r = await this._hass.connection.sendMessagePromise({
          type: "oto/set_anchor", entity_id: this._config.entity, lat: a.lat, lon: a.lon, bearing: a.bearing, scale: a.scale,
        });
        this._data.anchor = r.anchor;
      } catch (err) {
        this._el.saveMsg.textContent = `Not saved: ${err.message || err}`;
        this._el.saveBtn.disabled = false;
        return;
      }
      this._el.saveBtn.disabled = false;
    }
    this._aligning = false;
    this._removeMarkers();
    this._el.align.classList.remove("on");
    this._anchor = this._savedAnchor();
    this._draw();
  }
}

customElements.get("oto-map-card") || customElements.define("oto-map-card", OtoMapCard);
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "oto-map-card")) {
  window.customCards.push({
    type: "oto-map-card",
    name: "OtO satellite map",
    description: "OtO zones over satellite imagery, with an Align mode to line them up with your yard.",
    preview: false,
  });
}
