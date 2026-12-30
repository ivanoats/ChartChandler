"use client";
import { useState } from "react";

export function Comparison() {
  const [budget, setBudget] = useState(2);
  return (
    <div className="brief">
      <div role="group" aria-label="Page budget">
        {[1, 2].map((n) => (
          <button
            key={n}
            aria-pressed={budget === n}
            onClick={() => setBudget(n)}
          >
            {n === 1 ? "One sheet" : "Two sheets"}
          </button>
        ))}
      </div>
      <img
        width="520"
        height="260"
        src={"/maps/juniper-" + budget + ".svg"}
        alt={
          budget === 1
            ? "The whole trail fits on one landscape sheet."
            : "Two portrait sheets overlap along the middle of the trail."
        }
      />
      <p aria-live="polite">
        {budget === 1 ? "1:40,000 · 400 m per cm" : "1:30,000 · 300 m per cm"}
      </p>
    </div>
  );
}
