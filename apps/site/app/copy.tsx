"use client";
import { useState, useEffect } from "react";
import { Icon } from "./icons";

export function Copy({
  text,
  label = "Copy",
}: {
  text: string;
  label?: string;
}) {
  const [message, setMessage] = useState("");
  useEffect(() => {
    if (!message) return;
    const id = setTimeout(() => setMessage(""), 3000);
    return () => clearTimeout(id);
  }, [message]);
  return (
    <button
      className="copy-btn"
      aria-live="polite"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          setMessage("Copied");
        } catch {
          setMessage("Select and copy manually");
        }
      }}
    >
      <Icon name={message === "Copied" ? "check" : "copy"} size={17} />
      {message || label}
    </button>
  );
}
