import {Map, NavigationControl, ScaleControl, setWorkerUrl} from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import "maplibre-gl/dist/maplibre-gl.css";
import "./map.css";
import {formatCoordinates, stopPosition} from "./coordinates";
import type {ChartChandlerMapSpecV01} from "../../../spec/mapspec";

// MapLibre 6 loads its worker from a separate file, so the offline package must carry it.
setWorkerUrl(workerUrl);

const byId = (id: string) => document.getElementById(id)!;
const showError = () => { byId("error").textContent = "Map unavailable. Check the local files and WebGL support."; };

async function resource(file: string) {
  const response = await fetch(new URL(file, document.baseURI));
  if (!response.ok) throw new Error(file);
  return response.json();
}

async function start() {
  const spec: Pick<ChartChandlerMapSpecV01, "title" | "purpose" | "geography" | "style"> = await resource("brief.json");
  const data = await resource("data.geojson");
  const extent = spec.geography.extent;
  if (!extent || spec.geography.crs !== "EPSG:4326") throw new Error("Missing WGS84 extent");
  document.title = spec.title + " · Chart Chandler";
  byId("title").textContent = spec.title;
  byId("purpose").textContent = spec.purpose;
  type Feature = {id:string; geometry:{type:string; coordinates:unknown}};
  const stops: Feature[] = data.features.filter((f:Feature) => f.geometry.type === "Point");
  // Keep unavailable stops in the list but out of MapLibre's projected source.
  data.features = data.features.filter((f:Feature) =>
    f.geometry.type !== "Point" || stopPosition(f.geometry.coordinates) !== null);
  const colors = spec.style.palette;
  const map = new Map({
    container: "map", attributionControl: false, dragRotate: false, pitchWithRotate: false,
    maxPitch: 0, maxZoom: 18, minZoom: 10, renderWorldCopies: false,
    bounds: extent, fitBoundsOptions: {padding: 32},
    style: {
      version: 8, sources: {fixture:{type: "geojson", data}},
      layers: [
        {id: "paper", type: "background", paint: {"background-color": colors.sage}},
        {id: "casing", type: "line", source: "fixture", filter: ["==", "$type", "LineString"],
          paint: {"line-color":"#ffffff", "line-width":10}},
        {id: "route", type: "line", source: "fixture", filter: ["==", "$type", "LineString"],
          paint: {"line-color": colors.forest, "line-width":5}},
        {id: "points", type: "circle", source: "fixture", filter: ["==", "$type", "Point"],
          paint: {"circle-radius":8, "circle-color": "#fff", "circle-stroke-width":4,
                  "circle-stroke-color":colors.forest}}
      ]
    }
  });
  map.addControl(new NavigationControl({showCompass:false}), "top-right");
  map.addControl(new ScaleControl({unit:"metric"}), "bottom-left");
  map.on("error", showError);
  const zoom = () => { byId("zoom").textContent = map.getZoom().toFixed(2); };
  map.on("zoom", zoom);
  zoom();
  const labels: {tag:HTMLButtonElement; position:[number, number]}[] = [];
  for (const stop of stops) {
    const position = stopPosition(stop.geometry.coordinates);
    const name = stop.id === "route-start" ? "Start" : "End";
    const item = document.createElement("li");
    byId("features").append(item);
    const text = name + "   ·   " + formatCoordinates(position?.[0], position?.[1]);
    if (!position) {
      item.textContent = text;
      continue;
    }
    const button = document.createElement("button");
    button.textContent = text;
    button.onclick = () => map.jumpTo({center:position, zoom:16});
    item.append(button);
    const tag = document.createElement("button");
    tag.className = "tag " + name;
    tag.textContent = name;
    tag.setAttribute("aria-label", "Zoom to " + name);
    tag.onclick = button.onclick;
    byId("map").append(tag);
    labels.push({tag, position});
  }
  function positionTags() {
    labels.forEach(({tag, position}) => {
      const p = map.project(position);
      tag.style.transform = 'translate(' + p.x + 'px,' + p.y + 'px) translate(-50%, -50%)';
      tag.hidden = p.x < 0 || p.x > map.getCanvas().clientWidth || p.y < 0 || p.y > map.getCanvas().clientHeight;
    });
  }
  map.on("move", positionTags);
  map.on("resize", positionTags);
  map.on("load", () => {
    Object.defineProperty(window, "chartChandlerFeatures", {
      value: () => map.queryRenderedFeatures({layers:["route","points"]})
                      .map(f => [f.layer.id, f.properties.id])
    });
    positionTags();
    byId("map").dataset.ready = "true";
    const toggle = byId("toggle") as HTMLInputElement;
    toggle.onchange = () => {
      for (const id of ["casing","route"]) map.setLayoutProperty(id, "visibility", toggle.checked ? "visible" : "none");
    };
  });
  byId("reset").onclick = () => map.fitBounds(extent, {padding:32, animate:false});
}
start().catch(showError);
