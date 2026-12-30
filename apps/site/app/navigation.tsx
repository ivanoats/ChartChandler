"use client";

import { useState } from "react";
import { usePathname } from "next/navigation";
import { Icon, Mark } from "./icons";

const github = "https://github.com/ivanoats/ChartChandler";
const links = [
  ["Examples", "/#examples"],
  ["Documentation", "/docs/"],
  ["Services", "/services/"],
];

export function Brand() {
  return (
    <a href="/" className="brand" aria-label="ChartChandler home">
      <Mark />
      ChartChandler
    </a>
  );
}

export function Header() {
  const [open, setOpen] = useState(false);
  const path = usePathname();
  return (
    <header
      onKeyDown={(event) => {
        if (event.key === "Escape") setOpen(false);
      }}
    >
      <a className="skip" href="#main">
        Skip to content
      </a>
      <div className="wrap navrow">
        <Brand />
        <button
          aria-label={open ? "Close navigation" : "Open navigation"}
          className="hamburger"
          aria-controls="nav"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
        >
          <Icon name={open ? "close" : "menu"} size={25} />
        </button>
        <nav
          id="nav"
          data-open={open}
          aria-label="Main"
          onClick={() => setOpen(false)}
        >
          {links.map(([label, url]) => (
            <a
              key={label}
              href={url}
              aria-current={path === url ? "page" : undefined}
            >
              {label}
            </a>
          ))}
          <a className="gitlink" href={github}>
            <Icon name="github" size={22} />
            GitHub
            <Icon name="external" size={16} />
          </a>
        </nav>
      </div>
    </header>
  );
}
export function Footer() {
  return (
    <footer>
      <div className="wrap">
        <div className="footrow">
          <Brand />
          <nav aria-label="Footer">
            {links.map(([label, url]) => (
              <a key={label} href={url}>
                {label}
              </a>
            ))}
            <a href={github}>
              GitHub <Icon name="external" size={15} />
            </a>
          </nav>
        </div>
        <div className="colophon">
          <span>© 2026 ChartChandler contributors</span>
          <span>
            <a href={github + "/blob/main/LICENSE"}>Apache 2.0 core</a> ·{" "}
            <a href={github + "/tree/main/adapters/qgis"}>GPLv3 adapter</a> ·{" "}
            <a href="/licenses.txt">Site credits</a>
          </span>
        </div>
      </div>
    </footer>
  );
}
