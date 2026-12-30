"use client";

import { useEffect, useRef, useState } from "react";
import { Icon } from "./icons";
import { maps, order, Plate, type MapName } from "./plates";

function North() {
  return (
    <svg className="north" aria-hidden="true" viewBox="0 0 80 102">
      <text
        x="40"
        y="16"
        textAnchor="middle"
        fontSize="18"
        fontFamily="Georgia"
        fontWeight="bold"
        fill="currentColor"
      >
        N
      </text>
      <g
        transform="translate(40 59)"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.1"
      >
        <circle r="25" />
        <circle r="22" />
        {Array.from({ length: 32 }, (_, i) => (
          <path d="M0 -21v3" transform={`rotate(${i * 11.25})`} key={i} />
        ))}
        {Array.from({ length: 8 }, (_, i) => (
          <g key={i} transform={`rotate(${i * 45}) scale(${i % 2 ? 0.6 : 1})`}>
            <path d="M0-36 6 0H0Z" fill="#fffdf2" />
            <path d="M0-36-6 0H0Z" fill="currentColor" />
          </g>
        ))}
        <circle r="4" fill="#fffdf2" />
      </g>
    </svg>
  );
}

type View = { z: number; x: number; y: number };
const initial = { z: 1, x: 0, y: 0 };
function MapFrame({
  name,
  expand,
  point = null,
}: {
  name: MapName;
  expand?: (point?: number) => void;
  point?: number | null;
}) {
  const data = maps[name];
  const ref = useRef<HTMLDivElement>(null);
  const [view, setView] = useState(initial);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [layers, setLayers] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);
  const [labels, setLabels] = useState(true);
  const [route, setRoute] = useState(true);
  const [active, setActive] = useState<number | null>(null);
  const dragging = useRef<{
    id: number;
    px: number;
    py: number;
    view: View;
  } | null>(null);
  const { z, x, y } = view;
  const unit = Math.max(size.w / 1200, size.h / 820);
  const width = unit * 1200,
    height = unit * 820;
  const clip = (v: number, bound: number) =>
    Math.min(Math.max(v, -Math.max(0, bound)), Math.max(0, bound));
  const limit = ({ z, x, y }: View) => ({
    z,
    x: clip(x, (width * z - size.w) / 2),
    y: clip(y, (height * z - size.h) / 2),
  });
  const apply = (next: View) => {
    setView(limit(next));
    setActive(null);
  };
  function zoom(direction: number) {
    const next = Math.max(1, Math.min(4, z * direction));
    apply(
      next === 1 ? initial : { z: next, x: (x * next) / z, y: (y * next) / z },
    );
  }
  function choose(i: number) {
    const [a, b] = data.points[i];
    const scale = Math.max(2, z);
    setActive(i);
    setLayers(false);
    setView(
      limit({
        z: scale,
        x: (600 - a) * unit * scale,
        y: (410 - b) * unit * scale,
      }),
    );
  }
  useEffect(() => {
    const element = ref.current!;
    const observer = new ResizeObserver(([entry]) => {
      const { width: w, height: h } = entry.contentRect;
      if (w > 0 && h > 0) {
        setSize({ w, h });
      }
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    if (point === null) {
      setView(initial);
      setActive(null);
      return;
    }
    const [a, b] = data.points[point];
    setActive(point);
    setView({
      z: 2,
      x: clip((600 - a) * unit * 2, width - size.w / 2),
      y: clip((410 - b) * unit * 2, height - size.h / 2),
    });
  }, [point, data, width, height, size, unit]);
  const bar =
    [5000, 2000, 1000, 500, 200, 100, 50].find(
      (v) => (v * unit * z) / data.metres < 116,
    ) ?? 50;
  return (
    <>
      <div
        className={expand ? "mapframe intro-map" : "mapframe detail-map"}
        ref={ref}
        onKeyDown={(e) => {
          if (layers && e.key === "Escape") {
            e.preventDefault();
            setLayers(false);
            toggle.current?.focus();
          }
        }}
      >
        <div
          className="surface"
          role="group"
          tabIndex={0}
          aria-label={
            data.title +
            " interactive map. Use plus and minus to zoom, arrow keys to pan and Home to reset."
          }
          style={{
            touchAction: z > 1 ? "none" : "pan-y",
            cursor: z > 1 ? "grab" : undefined,
          }}
          onKeyDown={(e) => {
            if (e.target !== e.currentTarget) return;
            switch (e.key) {
              case "+":
              case "=":
                zoom(1.4);
                break;
              case "-":
                zoom(1 / 1.4);
                break;
              case "Home":
                apply(initial);
                break;
              case "ArrowLeft":
                apply({ ...view, x: x + 50 });
                break;
              case "ArrowRight":
                apply({ ...view, x: x - 50 });
                break;
              case "ArrowUp":
                apply({ ...view, y: y + 50 });
                break;
              case "ArrowDown":
                apply({ ...view, y: y - 50 });
                break;
              default:
                return;
            }
            e.preventDefault();
          }}
          onPointerDown={(e) => {
            setLayers(false);
            if (
              e.button !== 0 ||
              z === 1 ||
              (e.target as HTMLElement).closest("button")
            )
              return;
            dragging.current = {
              id: e.pointerId,
              px: e.clientX,
              py: e.clientY,
              view,
            };
            e.currentTarget.setPointerCapture(e.pointerId);
          }}
          onPointerMove={(e) => {
            const d = dragging.current;
            if (d?.id === e.pointerId)
              apply({
                ...d.view,
                x: d.view.x + e.clientX - d.px,
                y: d.view.y + e.clientY - d.py,
              });
          }}
          onLostPointerCapture={() => {
            dragging.current = null;
          }}
        >
          <div
            className="paper"
            style={{
              width: unit ? width * z : "100%",
              height: unit ? height * z : "100%",
              transform: `translate(calc(-50% + ${x}px),calc(-50% + ${y}px))`,
            }}
          >
            <Plate name={name} labels={labels} route={route} points={route} />
            {route &&
              data.points.map(([a, b, t], i) => (
                <button
                  key={t}
                  aria-label={t}
                  title={t}
                  className="target"
                  tabIndex={-1}
                  data-active={i === active}
                  style={{ left: a / 12 + "%", top: b / 8.2 + "%" }}
                  onClick={() => {
                    if (expand) expand(i);
                    else choose(i);
                  }}
                />
              ))}
          </div>
        </div>
        <North />
        <div className="scale" aria-hidden="true">
          <span>{bar >= 1000 ? bar / 1000 + " km" : bar + " m"}</span>
          <i style={{ width: (bar * unit * z) / data.metres }} />
        </div>
        <div
          className="maptools"
          onBlur={(e) => {
            if (!e.currentTarget.contains(e.relatedTarget)) setLayers(false);
          }}
        >
          {layers && (
            <div className="layerbox">
              <strong>Map layers</strong>
              <label>
                <input
                  autoFocus
                  type="checkbox"
                  checked={route}
                  onChange={() => {
                    setRoute(!route);
                    setActive(null);
                  }}
                />
                {data.route}
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={labels}
                  onChange={() => setLabels(!labels)}
                />
                Place names
              </label>
            </div>
          )}
          <div className="toolgroup">
            <button
              ref={toggle}
              title="Map layers"
              aria-label="Map layers"
              aria-expanded={layers}
              onClick={() => setLayers(!layers)}
            >
              <Icon name="layers" />
            </button>
            <button
              title="Zoom out"
              aria-label="Zoom out"
              disabled={z <= 1}
              onClick={() => zoom(1 / 1.4)}
            >
              <Icon name="minus" />
            </button>
            <button
              title="Zoom in"
              aria-label="Zoom in"
              disabled={z >= 4}
              onClick={() => zoom(1.4)}
            >
              <Icon name="plus" />
            </button>
            {expand ? (
              <button
                title="Expand map"
                aria-label="Expand map"
                onClick={() => expand()}
              >
                <Icon name="expand" />
              </button>
            ) : (
              <button
                title="Reset map"
                aria-label="Reset map"
                onClick={() => apply(initial)}
              >
                <Icon name="reset" />
              </button>
            )}
          </div>
        </div>
      </div>
      {!expand && (
        <div className="details">
          <div>
            <h3>
              {active === null ? "Reading the map" : data.points[active][2]}
            </h3>
            <p aria-live="polite">
              {active === null ? data.notes : data.points[active][3]}
            </p>
          </div>
          <div className="stoplist">
            {data.points.map(([, , title], i) => (
              <button
                key={title}
                aria-pressed={active === i}
                onClick={() => {
                  setRoute(true);
                  choose(i);
                }}
              >
                <i style={{ background: data.color }} />
                {title}
              </button>
            ))}
          </div>
          <small>
            Fictional geography for illustration only. Unsuitable for
            navigation.
          </small>
        </div>
      )}
    </>
  );
}

export function Showcase() {
  const dialog = useRef<HTMLDialogElement>(null);
  const [map, setMap] = useState<MapName | null>(null);
  const [point, setPoint] = useState<number | null>(null);
  function open(name: MapName, stop?: number) {
    setMap(name);
    setPoint(stop ?? null);
  }
  useEffect(() => {
    if (map && !dialog.current?.open) dialog.current?.showModal();
  }, [map]);
  return (
    <>
      <section className="hero">
        <MapFrame name="alpine" expand={(i) => open("alpine", i)} />
        <div className="wrap hero-inner">
          <div className="copy">
            <h1>
              Maps for print
              <br />
              and screen.
            </h1>
            <p>
              ChartChandler is an open-source toolkit for making detailed print
              maps and interactive web maps from the same geography.
            </p>
            <div className="actions">
              <a href="#examples" className="btn primary">
                Explore examples <Icon name="down" size={18} />
              </a>
              <a href="/docs/" className="btn">
                <Icon name="book" size={19} />
                Read the docs
              </a>
            </div>
          </div>
        </div>
      </section>
      <section id="examples" className="wrap examples">
        <div className="section-title">
          <h2>Interactive examples</h2>
        </div>
        <div className="cards">
          {order.map((id) => {
            return (
              <button
                key={id}
                className={"sample " + id}
                onClick={() => open(id)}
              >
                <div className="thumb">
                  <Plate name={id} />
                  <span>
                    <Icon name="expand" size={17} />
                  </span>
                </div>
                <h3>{maps[id].title}</h3>
                <p>{maps[id].type}</p>
              </button>
            );
          })}
        </div>
        <p className="note">
          These maps use invented places to illustrate cartographic choices.
          Please don’t use them for navigation.
        </p>
      </section>
      <dialog
        ref={dialog}
        aria-labelledby="viewer-title"
        onClose={() => setMap(null)}
        onClick={(e) => {
          if (e.target === dialog.current) dialog.current?.close();
        }}
      >
        {map && (
          <article className="viewer">
            <div className="viewer-heading">
              <div>
                <h2 id="viewer-title">{maps[map].title}</h2>
                <p>{maps[map].desc}</p>
              </div>
              <div className="arrows">
                {([-1, 1] as const).map((d) => (
                  <button
                    key={d}
                    aria-label={d === 1 ? "Next example" : "Previous example"}
                    onClick={() =>
                      open(
                        order[
                          (order.indexOf(map) + d + order.length) % order.length
                        ],
                      )
                    }
                  >
                    <Icon name={d === 1 ? "right" : "left"} />
                  </button>
                ))}
                <button
                  aria-label="Close map"
                  autoFocus
                  onClick={() => dialog.current?.close()}
                >
                  <Icon name="close" size={25} />
                </button>
              </div>
            </div>
            <MapFrame key={map} name={map} point={point} />
          </article>
        )}
      </dialog>
    </>
  );
}
