export type Glyph =
  | "github"
  | "external"
  | "book"
  | "down"
  | "arrow"
  | "menu"
  | "close"
  | "plus"
  | "minus"
  | "layers"
  | "expand"
  | "copy"
  | "check"
  | "home"
  | "map"
  | "mail"
  | "print"
  | "left"
  | "right"
  | "reset";

const paths: Record<Glyph, string> = {
  github:
    "M12 2.3a9.9 9.9 0 0 0-3.1 19.3c.5.1.7-.2.7-.5v-1.9c-2.8.6-3.4-1.2-3.4-1.2-.5-1.1-1.1-1.4-1.1-1.4-.9-.6.1-.6.1-.6 1 .1 1.5 1 1.5 1 .9 1.6 2.4 1.1 3 .8.1-.6.3-1 .6-1.3-2.2-.3-4.6-1.1-4.6-5a4 4 0 0 1 1-2.7c-.1-.2-.4-1.2.1-2.7 0 0 .9-.2 2.8 1a9.5 9.5 0 0 1 5.1 0c1.9-1.3 2.8-1 2.8-1 .5 1.5.2 2.5.1 2.7.6.7 1 1.6 1 2.7 0 3.9-2.4 4.7-4.6 5 .3.3.7.9.7 1.8v2.8c0 .3.2.6.7.5A9.9 9.9 0 0 0 12 2.3Z",
  external: "M6 18 18 6M7 6h11v11",
  book: "M12 6Q6 3 2 5v14q4-2 10 1 6-3 10-1V5q-4-2-10 1v14",
  down: "M12 4v16m-7-7 7 7 7-7",
  arrow: "M3 12h17m-7-7 7 7-7 7",
  menu: "M3 6h18M3 12h18M3 18h18",
  close: "m5 5 14 14M5 19 19 5",
  plus: "M4 12h16M12 4v16",
  minus: "M4 12h16",
  layers: "m12 2 10 5-10 5L2 7Zm-10 10 10 5 10-5M2 17l10 5 10-5",
  expand: "M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5",
  copy: "M8 8h12v13H8zM4 16V3h12",
  check: "m4 12 5 5L20 6",
  home: "m2 11 10-9 10 9M5 9v12h14V9",
  map: "m2 6 7-3 6 3 7-3v15l-7 3-6-3-7 3Zm7-3v15m6 3V6",
  mail: "M2 5h20v14H2ZM3 6l9 7 9-7",
  print: "M6 8V3h12v5M6 17H2V8h20v9h-4M6 14h12v7H6zM18 11h1",
  left: "M14 5l-7 7 7 7",
  right: "M10 5l7 7-7 7",
  reset: "M4 10a8 8 0 1 1 2 8M4 4v6h6",
};

export function Icon({ name, size = 20 }: { name: Glyph; size?: number }) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill={name === "github" ? "currentColor" : "none"}
      stroke="currentColor"
      strokeWidth={name === "github" ? 0 : 1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={paths[name]} />
    </svg>
  );
}

export function Mark() {
  return (
    <svg
      width="42"
      height="42"
      aria-hidden="true"
      viewBox="0 0 44 44"
      fill="none"
    >
      <g stroke="currentColor" strokeWidth="1.5">
        <circle cx="22" cy="22" r="16.5" />
        <path d="M22 0v8m0 28v8M0 22h8m28 0h8M8 8l5 5m18 18 5 5m0-28-5 5M13 31l-5 5" />
      </g>
      <path fill="currentColor" d="m12 35 5-17 10 8Z" />
      <path fill="#d1542d" d="m32 9-5 17-10-8Z" />
      <circle cx="22" cy="22" r="2.1" fill="#fafaf5" />
    </svg>
  );
}
