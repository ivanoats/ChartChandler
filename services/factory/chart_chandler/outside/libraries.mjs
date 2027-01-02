// What the review can learn from each map library. Runs inside the page, before the page's own code.
// A library that is not here, or one that hides its parts, still gets the page checks.

// Passed whole to the browser, so it can use nothing from outside itself.
export function watchLibraries() {
  const found = [];
  let current = null;

  // Each library sets one property of its own while it builds a map. Watching for that property finds
  // maps inside a bundle too. The property then behaves as usual.
  const watch = (key, kind, fits, begin) => Object.defineProperty(Object.prototype, key, {
    configurable: true, enumerable: false, get() { return undefined; },
    set(value) {
      Object.defineProperty(this, key, {value, writable: true, configurable: true, enumerable: true});
      begin?.();
      if (fits.every(name => typeof this[name] === "function")) found.push({kind, map: this});
    },
  });

  const words = html => new DOMParser().parseFromString(html, "text/html").body.textContent.trim();
  const unique = rows => [...new Set(rows)];
  const brush = document.createElement("canvas").getContext("2d");
  // A canvas rewrites any color as #rrggbb, or as rgba(...) when it is partly clear.
  const plainly = color => { brush.fillStyle = "#000"; brush.fillStyle = color; return brush.fillStyle; };
  const alpha = color => Number(/^rgba\(.*,\s*([\d.e-]+)\)$/.exec(color)?.[1] ?? 1);
  // Page styles can fade or recolor the whole map, so its own colors are not the ones drawn.
  const recolored = surface => {
    for (let e = surface; e; e = e.parentElement) {
      const {opacity, filter, mixBlendMode} = getComputedStyle(e);
      if (Number(opacity) < 1 || filter !== "none" || mixBlendMode !== "normal") return true;
    }
    return false;
  };
  // From pixels inside an element, measured before any transform, to pixels on the screen.
  const onScreen = (element, width, height) => {
    const box = element.getBoundingClientRect(), v = window.visualViewport;
    const wide = box.width / width, tall = box.height / height;
    return {unit: tall * v.scale, place: (x, y) => [(x * wide + box.left - v.offsetLeft) * v.scale,
      (y * tall + box.top - v.offsetTop) * v.scale]};
  };
  const collect = () => {
    const marks = new Map(), clear = new Set();
    return {marks, clear, add(type, paint, opacity, layer) {
      const color = plainly(paint), shown = alpha(color) * opacity;
      // What shows through a partly clear layer changes its color, and its paint does not say how.
      if (shown > .01 && shown < .99) clear.add(layer);
      else if (shown >= .99) marks.set(type + color, {type, color, layer});
    }};
  };

  // MapLibre and Mapbox GL keep their style as data, and say what they drew.
  const gl = {
    shows: map => map.getCanvas().isConnected && !!map.getStyle(),
    name: map => map.getContainer().classList.contains("maplibregl-map") ? "MapLibre" : "Mapbox GL",
    state: map => ({zoom: map.getZoom(), min: map.getMinZoom(), max: map.getMaxZoom(),
      layers: (map.getStyle().layers ?? []).length, style: JSON.stringify(map.getStyle())}),
    settled: map => map.loaded() && map.areTilesLoaded() && !map.isMoving(),
    look: map => [map.getZoom(), map.getCenter()],
    zoom: (map, zoom) => { map.jumpTo({zoom}); return map.getZoom(); },
    read(map) {
      const surface = map.getCanvas(), style = map.getStyle(), faded = recolored(surface);
      const {unit, place} = onScreen(surface, surface.offsetWidth, surface.offsetHeight);
      const project = c => { const p = map.project(c); return place(p.x, p.y); };
      const labels = new Map(), {marks, clear, add} = collect();
      const text = value => value == null ? null : String(value);
      let truncated = false;
      for (const f of map.queryRenderedFeatures()) {
        const id = f.layer.id, paint = f.layer.paint ?? {}, layout = f.layer.layout ?? {};
        if (f.layer.type === "symbol") {
          const name = (text(layout["text-field"]) ?? "").trim();
          const letters = alpha(plainly(text(paint["text-color"] ?? "#000"))), edge = alpha(plainly(text(paint["text-halo-color"] ?? "transparent")));
          if (!name || (paint["text-opacity"] ?? 1) * Math.max(letters, paint["text-halo-width"] ? edge : 0) < .01) continue;
          const g = f.geometry;
          const points = g.type === "Point" ? [g.coordinates] : g.type === "LineString" ? g.coordinates
            : g.type === "MultiPoint" ? g.coordinates : g.type === "MultiLineString" ? g.coordinates.flat()
              : g.type === "Polygon" ? g.coordinates[0] : g.type === "MultiPolygon" ? g.coordinates.flatMap(rings => rings[0]) : [];
          // Only the extent matters. The label's own pixels are found inside it.
          const [xs, ys] = [0, 1].map(axis => points.map(c => Math.round(project(c)[axis])));
          const label = {
            layer: id, text: name.slice(0, 80), size: (layout["text-size"] ?? 16) * unit, color: text(paint["text-color"] ?? "#000"),
            opacity: paint["text-opacity"] ?? 1, halo: text(paint["text-halo-color"]), haloWidth: (paint["text-halo-width"] ?? 0) * unit,
            line: g.type.includes("Line"), grouped: faded,
            points: points.length ? [[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]] : [],
          };
          // Neighboring tiles can return one label twice. The same name elsewhere is another label.
          const key = JSON.stringify(label);
          if (labels.size < 800) labels.set(key, label);
          else if (!labels.has(key)) truncated = true;
        } else if (["line", "circle", "fill"].includes(f.layer.type) && !paint[f.layer.type + "-pattern"]) {
          add(f.layer.type, text(paint[f.layer.type + "-color"] ?? "#000"), paint[f.layer.type + "-opacity"] ?? 1, id);
          if (paint["circle-stroke-width"] > 0) add("ring", text(paint["circle-stroke-color"] ?? "#000"), paint["circle-stroke-opacity"] ?? 1, id);
        }
      }
      const plain = ["background", "line", "circle", "fill", "symbol"];
      // Mapbox can import a whole base map, such as Standard, and lists none of the layers inside it.
      const unread = [...(style.layers ?? []).filter(l => !plain.includes(l.type)).map(l => l.id),
        ...(style.imports ?? []).map(i => `imported style ${i.id}`)];
      const lit = !!(style.lights?.length || style.imports?.length); // Mapbox lights darken or tint the colors a style names
      return {truncated, recolored: faded, lit, clear: [...clear], labels: [...labels.values()],
        marks: faded || lit ? [] : [...marks.values()], unread,
        credits: Object.keys(style.sources ?? {}).map(id => map.getSource(id)?.attribution ?? style.sources[id].attribution)
          .filter(Boolean).map(words)};
    },
    hideLabels(map, hide) {
      if (hide) {
        this.before = [];
        for (const layer of map.getStyle().layers ?? []) {
          if (layer.type !== "symbol" || layer.layout?.["text-field"] == null) continue;
          this.before.push([layer.id, map.getPaintProperty(layer.id, "text-opacity"),
            map.getPaintProperty(layer.id, "text-opacity-transition")]);
          map.setPaintProperty(layer.id, "text-opacity-transition", {duration: 0, delay: 0});
          map.setPaintProperty(layer.id, "text-opacity", 0);
        }
      } else {
        for (const [id, opacity, transition] of this.before) {
          map.setPaintProperty(id, "text-opacity", opacity);
          map.setPaintProperty(id, "text-opacity-transition", transition);
        }
      }
    },
  };

  // OpenLayers draws its labels on a canvas, and only the drawing says which ones it kept. So note each
  // piece of text as it is drawn, and skip them all to see the ground.
  const ink = {hidden: false, drawn: null, outlines: null, pictures: false, worded: new WeakSet(), ready: false};
  function watchText() {
    if (ink.ready) return;
    ink.ready = true;
    const note = (context, filled, text, x, y) => {
      const rows = filled ? ink.drawn : ink.outlines, paint = filled ? context.fillStyle : context.strokeStyle;
      if (typeof paint === "string" && alpha(paint) < .01) return; // drawn, but nobody can see it
      const m = context.getTransform(), size = context.measureText(text), unit = Math.hypot(m.c, m.d);
      const corners = [[-size.actualBoundingBoxLeft, -size.actualBoundingBoxAscent], [size.actualBoundingBoxRight, size.actualBoundingBoxDescent]];
      const points = corners.flatMap(([, v]) => corners.map(([h]) => m.transformPoint(new DOMPoint(x + h, y + v))));
      const xs = points.map(p => p.x), ys = points.map(p => p.y);
      const row = {text, size: Number.parseFloat(context.font.split(" ").find(part => part.endsWith("px"))) * unit, opacity: context.globalAlpha,
        weight: /\bbold\b/.test(context.font) ? 700 : Number(/\b([1-9]00)\b/.exec(context.font)?.[1] ?? 400),
        box: [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)]};
      row.center = [(row.box[0] + row.box[2]) / 2, (row.box[1] + row.box[3]) / 2];
      // Half of an outline lies outside the letter.
      Object.assign(row, {color: typeof paint === "string" ? paint : null}, filled ? {} : {width: context.lineWidth * unit / 2});
      if (!rows.has(context.canvas)) rows.set(context.canvas, []);
      rows.get(context.canvas).push(row);
    };
    for (const {prototype} of [CanvasRenderingContext2D, OffscreenCanvasRenderingContext2D]) {
      for (const [name, filled] of [["fillText", true], ["strokeText", false]]) {
        const draw = prototype[name];
        prototype[name] = function (text, x, y, ...rest) {
          ink.worded.add(this.canvas);
          if (ink.hidden) return;
          if (ink.drawn && String(text).trim()) note(this, filled, String(text), x, y);
          draw.call(this, text, x, y, ...rest);
        };
      }
      const paste = prototype.drawImage;
      prototype.drawImage = function (source, ...rest) {
        if (ink.drawn && ink.worded.has(source)) {
          const same = source.width === this.canvas.width && source.height === this.canvas.height;
          // A layer with its own opacity is drawn on a second canvas of the same size first.
          for (const rows of same ? [ink.drawn, ink.outlines] : []) {
            if (!rows.has(source)) continue;
            rows.set(this.canvas, [...rows.get(this.canvas) ?? [],
              ...rows.get(source).map(row => ({...row, opacity: row.opacity * this.globalAlpha}))]);
            rows.delete(source);
          }
          if (!same) ink.pictures = true;
        }
        return paste.call(this, source, ...rest);
      };
    }
  }
  // A label along a line is drawn one letter at a time. Put its letters back together.
  const spell = rows => {
    const labels = [];
    for (const row of rows) {
      const last = labels.at(-1);
      if (last && [...row.text].length === 1 && last.single && row.color === last.color && row.size === last.size
          && Math.hypot(row.center[0] - last.center[0], row.center[1] - last.center[1]) < row.size * 1.5) {
        last.text += row.text;
        last.center = row.center;
        last.box = [0, 1, 2, 3].map(i => (i < 2 ? Math.min : Math.max)(last.box[i], row.box[i]));
      } else labels.push({...row, single: [...row.text].length === 1});
    }
    return labels;
  };
  const paints = value => Array.isArray(value) ? `rgba(${value.slice(0, 3).join(",")},${value[3] ?? 1})` : value;
  // Few pages name their layers, so say where an unnamed one gets its pictures.
  const nameOf = (layer, i) => {
    const given = layer.get("title") ?? layer.get("name") ?? layer.get("id");
    if (given != null) return String(given);
    const url = layer.getSource?.()?.getUrls?.()?.[0];
    return `layer ${i + 1}` + (url && URL.canParse(url, location.href) ? ` from ${new URL(url, location.href).host}` : "");
  };
  // A layer can be limited to one area. This is the part of that area in view, if any.
  const overlap = (a, b) => {
    if (!b) return a;
    const both = [Math.max(a[0], b[0]), Math.max(a[1], b[1]), Math.min(a[2], b[2]), Math.min(a[3], b[3])];
    return both[0] <= both[2] && both[1] <= both[3] ? both : null;
  };
  const layersOf = map => {
    const view = map.getView(), resolution = view.getResolution(), zoom = view.getZoom() ?? 0;
    const extent = view.calculateExtent(map.getSize());
    return map.getLayerGroup().getLayerStatesArray().map((state, i) => ({...state,
      name: nameOf(state.layer, i), area: overlap(extent, state.extent)}))
      .filter(s => s.visible && s.opacity > 0 && s.area && resolution >= s.minResolution && resolution < s.maxResolution
        && zoom > (s.minZoom ?? -Infinity) && zoom <= (s.maxZoom ?? Infinity));
  };
  const open = {
    shows: map => !!map.getTargetElement()?.isConnected && map.getView().isDef(),
    name: () => "OpenLayers",
    state(map) {
      map.on("rendercomplete", () => {}); // OpenLayers keeps track of loading only while something listens
      map.render();
      const view = map.getView();
      return {zoom: view.getZoom() ?? null, min: view.getMinZoom(), max: view.getMaxZoom(), layers: layersOf(map).length};
    },
    settled: map => map.renderComplete_ !== false && !map.getView().getAnimating(),
    look: map => [map.getView().getResolution(), map.getView().getCenter()],
    zoom(map, zoom) {
      map.getView().cancelAnimations();
      map.getView().setZoom(zoom);
      return map.getView().getZoom();
    },
    read(map) {
      const view = map.getView(), extent = view.calculateExtent(map.getSize()), resolution = view.getResolution();
      const target = map.getTargetElement(), faded = recolored(target);
      const {marks, clear, add} = collect(), unread = new Set(), credits = [], labels = [];
      let truncated = false;
      for (const {layer, name, opacity, area} of layersOf(map)) {
        const source = layer.getSource?.();
        try {
          const ask = source?.getAttributions?.();
          credits.push(...[ask?.({extent, viewState: view.getState()}) ?? []].flat().map(words).filter(Boolean));
        } catch { unread.add(`${name} (its credit)`); }
        const near = layer.getFeaturesInExtent ? layer : source;
        // A heat map takes a style function too, and ignores it.
        if (typeof layer.getStyleFunction !== "function" || layer.getBlur || !near?.getFeaturesInExtent) { unread.add(name); continue; }
        try {
          const drawnBy = layer.getRenderer?.(), surface = drawnBy?.context?.canvas ?? drawnBy?.container;
          if (!faded && surface && recolored(surface)) { unread.add(`${name} (recolored by the page)`); continue; }
          // The second question also finds features repeated from across the date line.
          const features = unique([...near.getFeaturesInExtent(area), ...near.getFeaturesInExtent([...area], view.getProjection())]);
          truncated ||= features.length > 5000;
          for (const feature of features.slice(0, 5000)) {
            const styles = (feature.getStyleFunction?.() ?? layer.getStyleFunction())?.(feature, resolution) ?? [];
            for (const style of [styles].flat()) {
              const shape = style.getGeometryFunction()(feature)?.getType();
              if (!shape) continue; // a style without a shape draws nothing
              if (style.getRenderer()) { unread.add(`${name} (custom drawing)`); continue; }
              const image = style.getImage(), dot = /Point|Collection/.test(shape) && image?.getScaleArray().every(Boolean) && image;
              if (dot && !image.getFill) unread.add(`${name} (pictures)`);
              for (const [type, paint, fade] of [["line", !/Point/.test(shape) && style.getStroke(), 1],
                ["fill", /Polygon|Circle|Collection/.test(shape) && style.getFill(), 1],
                ["circle", dot && image.getFill && (image.getFill() ?? image.getStroke()), dot ? image.getOpacity() : 1],
                ["ring", dot && image.getFill?.() && image.getStroke(), dot ? image.getOpacity() : 1]]) {
                if (!paint) continue;
                const color = paints(paint.getColor()) ?? "#000"; // OpenLayers draws black when no color is given
                if (typeof color === "string") add(type, color, opacity * fade, name);
                else unread.add(`${name} (patterns)`);
              }
            }
          }
        } catch { unread.add(name); } // one odd layer should not end the review
      }
      Object.assign(ink, {drawn: new Map(), outlines: new Map(), pictures: false});
      map.renderSync();
      const {drawn, outlines, pictures} = ink;
      Object.assign(ink, {drawn: null, outlines: null});
      if (pictures) unread.add("labels drawn as pictures");
      for (const [canvas, edges] of outlines) {
        if (canvas.isConnected && edges.some(e => !(drawn.get(canvas) ?? []).some(row => row.text === e.text))) unread.add("labels drawn as outlines");
      }
      for (const [canvas, rows] of drawn) {
        if (!canvas.isConnected || !target.contains(canvas)) continue;
        const {unit, place} = onScreen(canvas, canvas.width, canvas.height), grouped = recolored(canvas);
        for (const row of rows) {
          const edge = (outlines.get(canvas) ?? []).find(e => e.text === row.text
            && Math.hypot(e.center[0] - row.center[0], e.center[1] - row.center[1]) < row.size / 2);
          Object.assign(row, {halo: edge?.color ?? null, haloWidth: edge?.width ?? 0});
        }
        for (const row of spell(rows.filter(r => r.opacity >= .01))) {
          const box = [...place(row.box[0], row.box[1]), ...place(row.box[2], row.box[3])], v = window.visualViewport;
          const at = document.elementFromPoint((box[0] + box[2]) / 2 / v.scale + v.offsetLeft, (box[1] + box[3]) / 2 / v.scale + v.offsetTop);
          if (!at || !target.contains(at)) continue; // off the screen, or under something else on the page
          if (labels.length >= 800) { truncated = true; break; }
          labels.push({layer: null, text: row.text.slice(0, 80), size: row.size * unit, weight: row.weight, color: row.color,
            opacity: row.opacity, halo: row.halo, haloWidth: row.haloWidth * unit, line: false, grouped, box, points: []});
        }
      }
      return {truncated, recolored: faded, clear: [...clear], labels, marks: faded ? [] : [...marks.values()], unread: [...unread], credits: unique(credits)};
    },
    hideLabels(map, hide) { ink.hidden = hide; map.renderSync(); },
  };

  // Google does not say how it draws its map, and its terms limit what may be taken from it. Read only what
  // the page put on top, through the public interface.
  const SHAPES = ["Polyline", "Polygon", "Rectangle", "Circle"], shapes = new Set(), wrapped = new WeakSet();
  const inView = (map, shape) => {
    let box = shape.getBounds?.();
    if (!box && !shape.getPath) return false; // a circle or box that has no place yet
    if (!box) {
      box = new window.google.maps.LatLngBounds();
      for (const path of shape.getPaths?.().getArray() ?? [shape.getPath()]) path.forEach(point => box.extend(point));
    }
    return map.getBounds().intersects(box);
  };
  const google = {
    shows: map => map.getDiv().isConnected && map.getZoom() != null,
    name: () => "Google Maps",
    state(map) {
      map.addListener("idle", () => { this.busy = false; });
      return {zoom: map.getZoom(), min: map.get("minZoom") ?? 0, max: map.get("maxZoom") ?? 22, layers: shapes.size};
    },
    settled() { return !this.busy; },
    look: map => [map.getZoom(), map.getCenter().toJSON()],
    zoom(map, zoom) {
      if (Math.round(zoom) !== map.getZoom()) { this.busy = true; map.setZoom(Math.round(zoom)); }
      return map.getZoom();
    },
    read(map) {
      const {marks, clear, add} = collect(), faded = recolored(map.getDiv()), unread = ["Google's own map"];
      const name = "shapes added by the page";
      if (SHAPES.some(kind => window.google.maps[kind] && !wrapped.has(window.google.maps[kind]))) unread.push(name);
      for (const shape of shapes) {
        if (shape.getMap() !== map || shape.get("visible") === false) continue;
        try { if (!inView(map, shape)) continue; } catch { unread.push(name); continue; }
        if (shape.get("strokeWeight") !== 0) add("line", shape.get("strokeColor") ?? "#000", shape.get("strokeOpacity") ?? 1, name);
        if (!shape.getPath || shape.getPaths) add("fill", shape.get("fillColor") ?? "#000", shape.get("fillOpacity") ?? .5, name);
      }
      let data = false;
      map.data?.forEach(() => { data = true; });
      if (data) unread.push("the page's data layer");
      return {truncated: false, recolored: faded, clear: [...clear], labels: [], marks: faded ? [] : [...marks.values()], unread: unique(unread), credits: []};
    },
    hideLabels() { /* Its labels are part of the picture. */ },
  };
  function watchShapes() {
    const maps = window.google?.maps;
    if (!maps || google.ready) return;
    google.ready = true;
    const wrap = kind => {
      const {prototype} = kind, own = prototype.setMap;
      prototype.setMap = function (map) { shapes.add(this); return own.call(this, map); };
      wrapped.add(kind);
    };
    for (const name of SHAPES) {
      if (maps[name]) wrap(maps[name]);
      // A page can load its shapes after its map.
      else Object.defineProperty(maps, name, {configurable: true, enumerable: true, set(kind) {
        Object.defineProperty(maps, name, {configurable: true, enumerable: true, writable: true, value: kind});
        if (kind) wrap(kind);
      }});
    }
  }

  watch("_canvasContainer", gl, ["getStyle", "queryRenderedFeatures"]);
  watch("overlayContainerStopEvent_", open, ["getView", "getLayerGroup", "renderSync"], watchText);
  watch("__gm", google, ["getDiv", "getZoom", "setZoom"], watchShapes);

  window.__outside = {
    find() {
      current = found.find(({kind, map}) => { try { return kind.shows(map); } catch { return false; } }) ?? null;
      return current && {library: current.kind.name(current.map), ...current.kind.state(current.map)};
    },
    settled: () => !current || current.kind.settled(current.map),
    look: () => current && JSON.stringify(current.kind.look(current.map)),
    zoom: to => current.kind.zoom(current.map, to),
    read: () => current && current.kind.read(current.map),
    hideLabels: hide => current?.kind.hideLabels(current.map, hide),
  };
}
