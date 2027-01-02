// Load one named web map in a clean browser and record what it shows. Judges nothing.
// Usage: node capture.mjs <url> <folder>. Writes screenshots and capture.json.
import {writeFileSync} from "node:fs";
import {join} from "node:path";
import {createHash} from "node:crypto";
import {chromium} from "playwright";
import {watchLibraries} from "./libraries.mjs";

const [, , address, folder] = process.argv;
const SIZES = {
  desktop: {viewport: {width: 1280, height: 800}},
  phone: {viewport: {width: 390, height: 844}, isMobile: true, hasTouch: true},
};
const strip = text => String(text).replace(/(https?:\/\/[^\s?#"']+)[?#][^\s"')]*/g, "$1").slice(0, 300);
const out = {address, views: [], errors: [], hosts: [], blocked: 0, notes: []};

// Functions below run inside the page.
function readPage() {
  const v = window.visualViewport, scale = v.scale;
  const place = r => [(r.left - v.offsetLeft) * scale, (r.top - v.offsetTop) * scale,
    (r.right - v.offsetLeft) * scale, (r.bottom - v.offsetTop) * scale].map(n => Math.round(n * 10) / 10);
  const shown = r => r.width >= 2 && r.height >= 2 && r.right > 0 && r.bottom > 0
    && r.left < innerWidth && r.top < innerHeight;
  const sheet = new CSSStyleSheet();
  sheet.replaceSync("*{pointer-events:auto!important}");
  document.adoptedStyleSheets.push(sheet);
  const describe = e => e.tagName.toLowerCase() + (e.id ? "#" + e.id : "")
    + [...e.classList].slice(0, 2).map(c => "." + c).join("");
  const visible = e => e.checkVisibility({opacityProperty: true, visibilityProperty: true});
  const texts = [];
  let truncated = false;
  // Google lays clear panes and pictures over the labels of its markers to catch clicks. Look through those.
  const pane = e => e.closest(".gm-style") && (e.tagName === "IMG" ? /\/transparent\.png$/.test(e.src)
    : e.tagName === "DIV" && /^transparent$|, 0\)$/.test(getComputedStyle(e).backgroundColor)
      && ![...e.childNodes].some(n => n.nodeType === Node.TEXT_NODE && n.data.trim()));
  const topmost = (x, y, element) => element.closest(".gm-style")
    ? document.elementsFromPoint(x, y).find(e => element.contains(e) || !pane(e)) ?? null : document.elementFromPoint(x, y);
  const keep = (text, element, style, rects, fade = 1) => {
    // Leave out any part that is covered, clipped or meant for screen readers only.
    const boxes = rects.filter(rect => shown(rect) && element.contains(
      topmost((rect.left + rect.right) / 2, (rect.top + rect.bottom) / 2, element)));
    if (!boxes.length) return;
    if (texts.length + boxes.length > 1500) { truncated = true; return; }
    const svg = element instanceof SVGElement;
    // A transform changes the painted size but not the font size the browser reports.
    let opacity = 1, matrix = new DOMMatrix(), painted = false, grouped = false, cutout = Number.parseFloat(style.webkitTextStrokeWidth) > 0;
    for (let e = element; e; e = e.parentElement) {
      const {opacity: own, transform, scale: resize, display, backgroundColor, backgroundImage, backgroundClip, filter, mixBlendMode} = getComputedStyle(e);
      opacity *= Number(own);
      cutout ||= backgroundClip.includes("text"); // the letters show a background or an outline, not their own color
      // See-through text fades together with anything painted behind it in the same element.
      painted ||= backgroundImage !== "none" || !/^transparent$|[,/] ?0\)$/.test(backgroundColor);
      grouped ||= Number(own) < 1 && (painted || !!e.querySelector("img,svg,canvas,video"))
        || filter !== "none" || mixBlendMode !== "normal";
      if (svg || display === "inline") continue;
      if (transform !== "none") matrix = new DOMMatrix(transform).multiply(matrix);
      if (resize !== "none") matrix = new DOMMatrix().scale(...resize.split(" ").map(Number)).multiply(matrix);
    }
    const drawn = svg ? element.getScreenCTM?.() ?? matrix : matrix;
    const unit = Math.hypot(drawn.c, drawn.d) * (svg ? 1 : element.currentCSSZoom ?? 1);
    const entry = {
      text: text.slice(0, 80), at: describe(element), opacity, grouped, cutout,
      size: Number.parseFloat(style.fontSize) * unit * scale, weight: Number(style.fontWeight),
      color: svg ? style.fill : style.webkitTextFillColor || style.color,
      shadow: style.textShadow !== "none",
      // SVG labels draw their halo as a stroke, half of it outside the letter.
      halo: svg && style.stroke !== "none" ? style.stroke : null, haloWidth: svg ? Number.parseFloat(style.strokeWidth) * unit * scale / 2 : 0,
      inkOpacity: svg ? Number(style.fillOpacity) : fade, haloOpacity: svg ? Number(style.strokeOpacity) : 1,
      // Google's own buttons and credit, which a page may not restyle.
      fixed: !!element.closest(".gm-style-cc,.gmnoprint,.gm-control-active,.gm-style-mtc"),
      disabled: !!element.closest(":disabled,[aria-disabled=true]"),
    };
    texts.push(...boxes.map(rect => ({...entry, box: place(rect)})));
  };
  const readable = (text, element) => /[\p{L}\p{N}]/u.test(text) && visible(element);
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let node; !truncated && (node = walker.nextNode());) {
    const text = node.textContent.replace(/\s+/g, " ").trim(), element = node.parentElement;
    if (!readable(text, element)) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    keep(text, element, getComputedStyle(element), [...range.getClientRects()]); // one box for each line of wrapped text
  }
  // Words that a style adds have no text node to measure. Count them so the report can say so.
  let generated = 0;
  for (const e of document.body.querySelectorAll("*")) {
    for (const part of ["::before", "::after"]) {
      const {content, display, visibility, opacity} = getComputedStyle(e, part);
      if (content === "none" || content === "normal" || display === "none" || visibility !== "visible" || opacity === "0") continue;
      // Only quoted words, counters and attributes are text. What follows a slash is read aloud, not drawn.
      const drawn = content.split(" / ")[0].replaceAll(/url\("[^"]*"\)/g, "");
      const words = (drawn.match(/"[^"]*"/g) ?? []).join("") + (/(counters?|attr)\(/.test(drawn) ? "1" : "");
      if (readable(words, e) && shown(e.getBoundingClientRect())) generated++;
    }
  }
  // The words shown inside a field are not in the document's text.
  const wordless = ["checkbox", "radio", "range", "color", "file", "image", "hidden"];
  for (const field of document.querySelectorAll("input,select,textarea")) {
    const filled = field.tagName === "SELECT" ? field.selectedOptions[0]?.label : field.value;
    const text = (filled || field.placeholder || "").replace(/\s+/g, " ").trim();
    if (truncated || wordless.includes(field.type) || !readable(text, field)) continue;
    const r = field.getBoundingClientRect(), edge = getComputedStyle(field);
    const inset = side => Number.parseFloat(edge[`padding${side}`]) + Number.parseFloat(edge[`border${side}Width`]);
    keep(field.type === "password" ? "Password" : text, field, filled ? edge : getComputedStyle(field, "::placeholder"),
      [new DOMRect(r.left + inset("Left"), r.top + inset("Top"), r.width - inset("Left") - inset("Right"), r.height - inset("Top") - inset("Bottom"))],
      filled ? 1 : Number(getComputedStyle(field, "::placeholder").opacity));
  }
  const controls = [...document.querySelectorAll("button,a[href],input:not([type=hidden]),select,textarea,[role=button]")]
    .filter(e => visible(e) && shown(e.getBoundingClientRect()));
  window.__outsideControls = controls;
  const markers = [...document.querySelectorAll(".maplibregl-marker,.mapboxgl-marker,.leaflet-marker-icon,.ol-overlay-container > *,gmp-advanced-marker")]
    .filter(e => visible(e) && shown(e.getBoundingClientRect()));
  document.adoptedStyleSheets = document.adoptedStyleSheets.filter(s => s !== sheet);
  const stuck = markers.filter(e => getComputedStyle(e).cursor === "pointer" && e.tabIndex < 0
    && !e.querySelector("button,a[href],[tabindex]:not([tabindex^='-'])"))
    .map(e => ({at: describe(e), box: place(e.getBoundingClientRect())}));
  const credit = [...document.querySelectorAll(
    ".maplibregl-ctrl-attrib,.mapboxgl-ctrl-attrib,.leaflet-control-attribution,.ol-attribution,.gm-style-cc")]
    .filter(visible).map(e => e.textContent.trim()).join(" ");
  const body = document.body.innerText;
  const line = body.split("\n").find(t => /©|\(c\)\s|copyright|attribution|openstreetmap|(data|map|tiles|imagery)\s*(from|by|source|:)|\bsources?\s*[:·–—-]/i.test(t));
  return {
    texts, truncated, generated, controls: controls.map(e => ({at: describe(e), box: place(e.getBoundingClientRect())})), markers: stuck, credit: credit || line?.trim().slice(0, 200) || "", body: body.slice(0, 200000),
    frames: document.querySelectorAll("iframe").length, lang: document.documentElement.lang, title: document.title,
  };
}

// Hide every word, page and map alike, to see the ground that lies under it.
function hideText(hide) {
  if (hide) {
    // `color` stays, because a background or border can use it.
    const sheet = window.__outsideSheet = new CSSStyleSheet();
    sheet.replaceSync("*,*::before,*::after,*::placeholder{transition:none!important;"
      + "-webkit-text-fill-color:transparent!important;text-decoration-color:transparent!important;text-shadow:none!important;caret-color:transparent!important}"
      + "svg text,svg tspan{fill:transparent!important;stroke:transparent!important}");
    document.adoptedStyleSheets.push(sheet);
  } else {
    document.adoptedStyleSheets = document.adoptedStyleSheets.filter(s => s !== window.__outsideSheet);
  }
  window.__outside.hideLabels(hide);
}

// Other map libraries do not say when they are ready, so wait until no picture or data is on its way.
// Something still unfinished after 10 seconds, such as a live feed, is noted once and then ignored.
const waiting = new WeakMap();

async function quiet(page) {
  const requests = waiting.get(page);
  for (let calm = 0; calm < 4; calm = requests.size ? 0 : calm + 1) {
    await page.waitForTimeout(100);
    for (const [request, started] of requests) {
      if (Date.now() - started < 10000) continue;
      requests.delete(request);
      out.notes.push("Pictures or data that took longer than 10 seconds to load");
    }
  }
}

async function settle(page) {
  await page.waitForFunction(() => window.__outside.settled(), null, {timeout: 15000}).catch(() => out.notes.push("The map was still loading after 15 seconds"));
  await quiet(page);
  await page.waitForTimeout(600); // label fades and CSS transitions
}

// Ask the browser for the name a screen reader gets, which can come from a label, a picture or an attribute.
async function unnamedControls(page, controls) {
  const browser = await page.context().newCDPSession(page), unnamed = [];
  try {
    for (const [i, control] of controls.entries()) {
      const {result} = await browser.send("Runtime.evaluate", {expression: `window.__outsideControls[${i}]`});
      const {nodes: [node]} = await browser.send("Accessibility.getPartialAXTree", {objectId: result.objectId, fetchRelatives: false})
        .catch(() => { out.notes.push("The names of some controls, which the page replaced while it was read"); return {nodes: []}; });
      if (node && !node.ignored && !node.name?.value?.trim()) unnamed.push(control);
    }
  } finally {
    await browser.detach();
  }
  return unnamed;
}

async function record(page, size, name, zoom, dark) {
  await settle(page);
  const image = `${name}.png`;
  await page.screenshot({path: join(folder, image)});
  const {controls, ...read} = await page.evaluate(readPage), unnamed = await unnamedControls(page, controls), map = await page.evaluate(() => window.__outside.read());
  await page.evaluate(hideText, true);
  await settle(page);
  await page.screenshot({path: join(folder, `${name}-ground.png`)});
  await page.evaluate(hideText, false);
  out.views.push({name, size, zoom, dark, image, ground: `${name}-ground.png`, ...read, unnamed, map});
}

async function visitKeyboard(page) {
  const result = {stops: [], map: false, zoom: false, changed: false, finished: false};
  await page.evaluate(() => {
    // Tab continues from the last thing clicked, so start again from the top of the page.
    const top = document.createElement("span");
    top.tabIndex = -1;
    document.body.prepend(top);
    top.focus();
    top.remove();
    window.scrollTo(0, 0);
  });
  const surfaces = [];
  const look = async () => await page.evaluate(() => window.__outside.look())
    ?? (await page.screenshot()).toString("base64");
  const moves = async key => {
    const before = await look();
    await page.evaluate(() => {
      window.__outsideScroll = [];
      for (let e = document.activeElement; e; e = e.parentElement) window.__outsideScroll.push([e, e.scrollLeft, e.scrollTop]);
    });
    await page.keyboard.press(key);
    await page.waitForTimeout(700);
    // A key the map ignores can scroll the page, which is not the map moving.
    await page.evaluate(() => window.__outsideScroll.forEach(([e, left, top]) => e.scrollTo({left, top, behavior: "instant"})));
    return await look() !== before;
  };
  for (let i = 0; i < 300; i++) {
    await page.keyboard.press("Tab");
    const stop = await page.evaluate(() => {
      const e = document.activeElement;
      if (!e || e === document.body) return null;
      // A frame or a web component keeps the focus here while Tab moves through what is inside it.
      if (e.__outsideSeen) return e === window.__outsideLast && (e.tagName === "IFRAME" || e.tagName.includes("-")) ? {inside: true} : null;
      e.__outsideSeen = true;
      window.__outsideLast = e;
      const box = e.closest(".maplibregl-map,.mapboxgl-map,.leaflet-container,.ol-viewport,.gm-style,[aria-roledescription=map]");
      const label = (e.getAttribute("aria-label") || e.title || e.innerText || e.tagName).trim().slice(0, 60);
      return {label, known: !!box, map: !!box || e.tagName === "CANVAS",
        surface: e.tagName === "CANVAS" || e === box || !!e.querySelector("canvas,.leaflet-pane"),
        zoom: /zoom (in|out)|^[+−-]$/i.test(label)};
    });
    if (!stop) { result.finished = true; break; }
    if (stop.inside) continue;
    result.stops.push(stop.label);
    result.map ||= stop.map;
    if (stop.zoom && !result.zoom) result.zoom = await moves("Enter");
    if (stop.surface) surfaces.push({known: stop.known, element: await page.evaluateHandle(() => document.activeElement)});
  }
  // A chart can have a canvas too, so a canvas outside any known map counts only when there is no other.
  const known = surfaces.filter(s => s.known);
  for (const {element} of (known.length ? known : surfaces).slice(0, 3)) {
    if (result.changed) break;
    await element.evaluate(e => e.focus());
    for (const key of ["+", "ArrowRight", "-"]) {
      if (await moves(key)) { result.changed = true; break; }
    }
  }
  return result;
}

async function zoomTo(page, step) {
  // Other libraries have no common interface, so use their own zoom buttons.
  const button = page.locator(step > 0
    ? ".leaflet-control-zoom-in,.ol-zoom-in,[aria-label='Zoom in' i],[title='Zoom in' i]"
    : ".leaflet-control-zoom-out,.ol-zoom-out,[aria-label='Zoom out' i],[title='Zoom out' i]").first();
  if (!await button.isVisible().catch(() => false)) return false;
  for (let i = 0; i < Math.abs(step); i++) {
    await button.click({timeout: 3000}).catch(() => {});
    await page.waitForTimeout(500);
  }
  return true;
}

// Google's map asks which pictures cover the view with a POST. Without the answer it draws nothing but gray.
const asksGoogleForMap = (method, url) => method === "POST" && url.protocol === "https:" && url.host === "maps.googleapis.com"
  && url.pathname === "/$rpc/google.internal.maps.mapsjs.v1.MapsJsInternalService/GetViewportInfo";

async function open(browser, size, scheme) {
  const context = await browser.newContext({
    ...SIZES[size], deviceScaleFactor: 2, colorScheme: scheme, reducedMotion: "reduce",
    serviceWorkers: "block", acceptDownloads: false,
  });
  await context.addInitScript(watchLibraries);
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  const requests = new Map();
  waiting.set(page, requests);
  page.on("request", r => { if (["image", "fetch", "xhr"].includes(r.resourceType())) requests.set(r, Date.now()); });
  page.on("requestfinished", r => requests.delete(r));
  page.on("requestfailed", r => requests.delete(r));
  let loaded = false;
  context.on("page", extra => { if (extra !== page) extra.close().catch(() => {}); });
  page.on("dialog", dialog => dialog.dismiss().catch(() => {}));
  const problem = (kind, text, url = "") => {
    if (!/favicon\.ico/.test(url)) out.errors.push({kind, text: strip(text), url: strip(url), size});
  };
  page.on("console", m => { if (m.type() === "error") problem("console", m.text(), m.location().url); });
  page.on("pageerror", e => problem("exception", e.message));
  await context.route("**/*", route => {
    const request = route.request(), url = new URL(request.url());
    if (!/^https?:$/.test(url.protocol)) return route.continue();
    if (!out.hosts.includes(url.host)) out.hosts.push(url.host);
    if (loaded && request.isNavigationRequest() && request.frame() === page.mainFrame()) return route.abort();
    if (!["GET", "HEAD", "OPTIONS"].includes(request.method()) && !asksGoogleForMap(request.method(), url)) {
      out.blocked++; // Reading a map should send nothing, such as analytics or a form
      return route.fulfill({status: 204, headers: {"access-control-allow-origin": "*"}});
    }
    return route.continue();
  });
  const response = await page.goto(address, {waitUntil: "load", timeout: 45000});
  if (!response?.ok()) throw new Error(`The page answered ${response?.status() ?? "nothing"}`);
  if (!out.sha256) out.sha256 = createHash("sha256").update(await response.body()).digest("hex");
  loaded = true;
  out.final = page.url();
  await page.waitForLoadState("networkidle", {timeout: 10000}).catch(() => {});
  const state = await page.evaluate(() => window.__outside.find());
  await settle(page);
  return {context, page, state};
}

let browser;
try {
  browser = await chromium.launch({
    executablePath: process.env.CHART_CHROMIUM,
    args: ["--enable-unsafe-swiftshader", "--disable-background-networking"], timeout: 15000,
  });
  out.browser = browser.version();
  await Promise.all(Object.keys(SIZES).map(async size => {
    const {context, page, state} = await open(browser, size, "light");
    if (size === "desktop") {
      out.map = state && {...state, style: undefined,
        styleSha256: state.style && createHash("sha256").update(state.style).digest("hex")};
      out.library = state?.library ?? await page.evaluate(() => document.querySelector(".leaflet-container") ? "Leaflet"
        : document.querySelector(".ol-viewport") ? "OpenLayers" : document.querySelector(".gm-style") ? "Google Maps"
          : document.querySelector("canvas,svg,img,iframe") ? "unknown" : "none");
    }
    await record(page, size, `${size}-start`, state?.zoom ?? null, false);
    if (typeof state?.zoom === "number") {
      const zooms = [state.zoom - 2, state.zoom + 2].map(z => Math.min(state.max, Math.max(state.min, z)));
      for (const [i, zoom] of zooms.entries()) {
        // A view can hold the map to whole levels or to an area, so record the level it reached.
        const reached = await page.evaluate(z => window.__outside.zoom(z), zoom);
        if (Math.abs(reached - state.zoom) >= .5) await record(page, size, `${size}-${i ? "in" : "out"}`, reached, false);
      }
      await page.evaluate(z => window.__outside.zoom(z), state.zoom);
      await settle(page);
    } else {
      if (await zoomTo(page, -2)) await record(page, size, `${size}-out`, null, false);
      if (await zoomTo(page, 4)) await record(page, size, `${size}-in`, null, false);
      else out.fixed = true;
    }
    if (size === "desktop") out.keyboard = await visitKeyboard(page);
    await context.close();
    const dark = await open(browser, size, "dark");
    await record(dark.page, size, `${size}-dark`, dark.state?.zoom ?? null, true);
    await dark.context.close();
  }));
  const order = Object.keys(SIZES);
  out.views.sort((a, b) => order.indexOf(a.size) - order.indexOf(b.size)); // stable, so zoom order stays
} catch (error) {
  out.failure = strip(error.message.split("\n")[0]);
} finally {
  await browser?.close();
}
writeFileSync(join(folder, "capture.json"), JSON.stringify(out));
