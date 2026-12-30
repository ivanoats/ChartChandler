import { depths } from "./depths";

export const maps = {
  alpine: {
    title: "Larch Lake",
    type: "Topographic trail map",
    route: "Lake trail",
    color: "#d85025",
    metres: 10,
    desc: "Follow the trail from the lower valley to a lakeside camp. The contour interval is 25 metres.",
    notes:
      "The shaded relief brings out the shape of the valley. Where the brown contours crowd together, the slope gets steeper. Hide the trail to see why it bends around the shoulder of the ridge.",
    points: [
      [
        338,
        583,
        "Valley trailhead",
        "The trail starts in the trees and climbs to the open western shore.",
      ],
      [
        531,
        538,
        "Larch Camp",
        "A sheltered campsite on the south shore, just above the inlet.",
      ],
      [
        782,
        367,
        "East overlook",
        "Here the trail turns north. Look for the steep slope between the path and the lake.",
      ],
      [
        840,
        203,
        "High Pass",
        "The top of the trail crosses a saddle between two peaks.",
      ],
    ],
  },
  sound: {
    title: "Kestrel Sound",
    type: "Coastal chart",
    route: "Passage",
    color: "#8d3d67",
    metres: 20,
    desc: "Trace a passage through the islands. The small figures give fictional depths in metres.",
    notes:
      "The darkest blues mark the shallows. The water gets lighter as the bottom falls away. Follow the violet line and compare the depth figures on either side of the channel.",
    points: [
      [
        451,
        434,
        "West Cove",
        "The enclosed shore makes a small natural harbour.",
      ],
      [
        524,
        318,
        "The Narrows",
        "The strait between the cape and the island is narrow and shallow.",
      ],
      [
        612,
        190,
        "Kestrel Reach",
        "The channel opens to the north. Compare the depths in the middle and along the coast.",
      ],
    ],
  },
  town: {
    title: "Bridgewater",
    type: "Urban transit map",
    route: "Tram line",
    color: "#ad3e32",
    metres: 3,
    desc: "Ride the cross-town tram from Fox Park through the old market to the east bank.",
    notes:
      "Most streets fade into the paper colour. The bridges stay visible so you can follow the street grid across the river. Turn off the tram line and compare the two banks.",
    points: [
      [291, 275, "Fox Park", "The tram starts at the west end of the line."],
      [
        444,
        305,
        "Market Square",
        "The market stop sits at the western approach to the bridge.",
      ],
      [
        686,
        389,
        "Quay Street",
        "The first stop on the east bank connects the tram to the riverside walk.",
      ],
      [899, 332, "Union Station", "The tram terminates at the rail station."],
    ],
  },
} as const;
export type MapName = keyof typeof maps;
export const order: MapName[] = ["alpine", "sound", "town"];

// Lettering, pins and routes keep a steady size on screen while the map
// underneath shrinks or grows. `scale` is screen pixels per map unit.
const steady = (scale: number) => Math.min(0.9, Math.max(0.7, scale)) / scale;
const isCompact = (scale: number) => scale < 0.55;
type Lettering = { k: number; compact: boolean };

// East overlook reads to the right of its pin. On a small map, Market Square
// moves over to clear the Fox Park pin.
function pinShift(name: MapName, i: number, compact: boolean) {
  if (name === "alpine" && i === 2) return 26;
  return name === "town" && i === 1 && compact ? 16 : 0;
}
// Distance from a pin to the baseline of its name.
function pinOffset(name: MapName, i: number) {
  if (name === "alpine") return [-21, 39, 8, -21][i];
  if (name === "sound") return [36, -21, -21][i];
  return i % 2 ? -21 : 36;
}

function Peak({
  x,
  y,
  name,
  alt,
  k,
  compact,
}: Lettering & {
  x: number;
  y: number;
  name: string;
  alt: string;
}) {
  return (
    <g transform={`translate(${x} ${y}) scale(${k})`}>
      <path
        d="M0-8 8 6H-8Z"
        fill="#283e35"
        stroke="#fffbeb"
        strokeWidth="1.5"
      />
      <text className="peak" y="-16">
        {name}
      </text>
      {!compact && (
        <text y="28" className="height">
          {alt}
        </text>
      )}
    </g>
  );
}
function Alpine({ labels, k, compact }: Lettering & { labels: boolean }) {
  return (
    <>
      <g className="streams">
        <path d="M400 416Q362 410 349 398T311 390Q292 393 268 378T230 371T201 363T169 368Q120 380 113 372L90 380Q69 386 60 380L0 396" />
        <path d="M166 119Q174 185 196 203T213 234T218 268T231 308Q238 342 261 377M198 688Q226 669 228 651T247 632L256 602Q263 593 258 573T264 533T284 510T299 487L300 447Q306 431 303 412T312 390" />
        <path d="M1128 0Q1120 39 1131 57L1104 84Q1097 98 1100 110T1086 133L1065 180L1020 212L1017 235Q1002 242 986 239L966 263Q953 267 945 284L925 294Q918 305 903 299T877 293Q866 306 854 305T829 303L811 310L787 305" />
        <path d="M943 211Q948 249 968 260M818 83L809 102L772 124Q766 139 755 142L723 201L720 215Q707 222 706 237T701 252L673 295L676 331M484 507Q464 548 438 563T403 594L397 640L410 664L391 720Q354 736 349 762T324 790L302 820" />
      </g>
      <g className="paths">
        <path d="M-10 599 120 556 143 557 206 581 241 580 268 599 303 588 338 583 344 565 355 554 351 540 376 526 365 508 367 474 382 458 374 442 386 437 392 399 417 387 451 374 480 346 551 347 597 357 602 343 622 339 673 291 696 289 718 238 739 222 744 203 786 217 821 198 840 203" />
        <path d="M782 367 821 364 851 370 865 353 921 360 941 354 936 343 967 322 995 317 1021 284 1091 286 1153 248 1210 253M766 399 780 442 771 463 798 499 797 534 843 593 847 639 869 663 907 736 956 777M531 538 506 593 488 600 485 649 445 692 443 723 458 785" />
      </g>
      {labels && (
        <>
          <Peak
            x={420}
            y={114}
            name="Mount Alder"
            alt="1,765 m"
            k={k}
            compact={compact}
          />
          <Peak
            x={957}
            y={534}
            name="Granite Peak"
            alt="1,638 m"
            k={k}
            compact={compact}
          />
          <g className="water-name">
            <text transform={`translate(588 430) rotate(-22) scale(${k})`}>
              Larch Lake
            </text>
          </g>
          {!compact && (
            <>
              <Peak
                x={931}
                y={128}
                name="Twin Spires"
                alt="1,493 m"
                k={k}
                compact={compact}
              />
              <Peak
                x={151}
                y={600}
                name="Owl Hill"
                alt="1,381 m"
                k={k}
                compact={compact}
              />
              <g className="water-name creeks">
                <text transform={`translate(288 366) rotate(16) scale(${k})`}>
                  Alder Creek
                </text>
                <text transform={`translate(996 213) rotate(-30) scale(${k})`}>
                  Falls Creek
                </text>
              </g>
              <g className="region">
                <text transform={`translate(650 158) rotate(-45) scale(${k})`}>
                  NORTH RIDGE
                </text>
                <text transform={`translate(668 641) rotate(-31) scale(${k})`}>
                  HEMLOCK RIDGE
                </text>
                <text transform={`translate(178 278) rotate(-57) scale(${k})`}>
                  THE PINES
                </text>
              </g>
              <text
                transform={`translate(260 495) scale(${k})`}
                className="spot"
              >
                Elk Meadow
              </text>
              <text
                transform={`translate(475 323) scale(${k})`}
                className="spot"
              >
                West Point
              </text>
              <text
                transform={`translate(850 628) scale(${k})`}
                className="spot"
              >
                The Saddle
              </text>
              <text
                transform={`translate(1107 368) scale(${k})`}
                className="spot"
              >
                Devil’s Stair
              </text>
            </>
          )}
        </>
      )}
    </>
  );
}
// Leave room around names, the compass rose and the course on the chart. The
// figures stay the same size on screen, so show fewer of them on a small map.
const allSoundings = depths.split(" ").map((d) => d.split(",").map(Number));
function soundingsFor(k: number) {
  const wide = Math.max(1, k);
  const names = [
    ...maps.sound.points.map(([x, y, title], i) => [
      x,
      y + (pinOffset("sound", i) - 6) * k,
      title.length * 5.8,
    ]),
    [635, 347, 58],
  ];
  const shown: number[][] = [];
  for (const [x, y, depth] of allSoundings) {
    const dx = x - 729,
      dy = y - 571;
    if (
      Math.abs(dx * 0.62 - dy * 0.79) < 145 * wide &&
      Math.abs(dx * 0.79 + dy * 0.62) < 27 * wide
    )
      continue;
    if (
      x > 410 &&
      x < 690 &&
      y > 157 &&
      y < 493 &&
      Math.abs(x - 612 + (y - 190) * 0.65) < 40 * wide
    )
      continue;
    if (
      names.some(
        ([cx, cy, half]) =>
          Math.abs(x - cx) < (half + 16) * k && Math.abs(y - cy) < 22 * k,
      )
    )
      continue;
    if (
      shown.some(
        ([sx, sy]) => Math.abs(x - sx) < 38 * k && Math.abs(y - sy) < 28 * k,
      )
    )
      continue;
    shown.push([x, y, depth]);
  }
  return shown;
}

function Sound({ labels, k, compact }: Lettering & { labels: boolean }) {
  return (
    <>
      <g className="rhumb">
        {Array.from({ length: 12 }, (_, i) => (
          <path
            key={i}
            d="M-900 0H900"
            transform={`translate(736 583) rotate(${i * 15})`}
          />
        ))}
        <circle cx="736" cy="583" r="112" />
        <circle cx="736" cy="583" r="118" />
        {Array.from({ length: 72 }, (_, i) => (
          <path
            key={i}
            d={`M0 -112v${i % 3 ? 5 : 12}`}
            transform={`translate(736 583) rotate(${i * 5})`}
          />
        ))}
      </g>
      {labels && (
        <>
          <g className="soundings">
            {soundingsFor(k).map(([x, y, n]) => (
              <text
                key={x + "-" + y}
                transform={`translate(${x} ${y}) scale(${k})`}
              >
                {n}
              </text>
            ))}
          </g>
          <text
            className="sea-title"
            transform={`translate(729 571) rotate(-52) scale(${compact ? k * 0.75 : k})`}
          >
            Kestrel Sound
          </text>
          {!compact && (
            <>
              <text
                className="region"
                transform={`translate(398 617) rotate(-41) scale(${k})`}
              >
                WEST CAPE
              </text>
              <text
                className="region"
                transform={`translate(924 419) rotate(-76) scale(${k})`}
              >
                BIRCH ISLAND
              </text>
              <text
                className="region"
                transform={`translate(265 290) rotate(-39) scale(${k})`}
              >
                SAND POINT
              </text>
              <text
                className="spot"
                transform={`translate(635 347) scale(${k})`}
              >
                Gull Rock
              </text>
            </>
          )}
        </>
      )}
    </>
  );
}

function Town({ labels, k, compact }: Lettering & { labels: boolean }) {
  return (
    labels &&
    !compact && (
      <>
        <text
          className="region"
          transform={`translate(355 202) rotate(19) scale(${k})`}
        >
          WEST END
        </text>
        <text
          className="region"
          transform={`translate(324 556) rotate(19) scale(${k})`}
        >
          OLD TOWN
        </text>
        <text
          className="region"
          transform={`translate(768 498) rotate(-14) scale(${k})`}
        >
          EAST BANK
        </text>
        <text
          className="region"
          transform={`translate(838 187) rotate(-14) scale(${k})`}
        >
          NORTH HILL
        </text>
        <text
          className="water-name"
          transform={`translate(565 261) rotate(-55) scale(${k})`}
        >
          River Moss
        </text>
        <text
          className="spot"
          transform={`translate(531 433) rotate(-14) scale(${k})`}
        >
          West Bridge
        </text>
        <text
          className="spot"
          transform={`translate(662 556) rotate(8) scale(${k})`}
        >
          Lower Bridge
        </text>
        <text
          className="spot"
          transform={`translate(763 292) rotate(-14) scale(${k})`}
        >
          Hill Street
        </text>
        <text
          className="spot"
          transform={`translate(395 392) rotate(19) scale(${k})`}
        >
          Market Street
        </text>
        <text
          className="spot"
          transform={`translate(304 673) rotate(19) scale(${k})`}
        >
          South Avenue
        </text>
      </>
    )
  );
}
const routes = {
  alpine:
    "M338 583 356 582 371 591 407 582 426 589 439 572 452 566 471 562 484 546 501 550 519 540 531 538 547 541 554 531 583 529 596 516 609 515 621 496 640 494 645 478 659 475 673 454 686 453 701 418 713 414 734 418 729 404 747 404 743 390 770 386 782 367 805 346 804 330 821 318 830 306 819 288 831 268 828 251 847 242 835 236 852 228 844 220 850 213 840 203",
  sound: "M451 434Q436 397 494 355L524 318 545 264 561 223 612 190",
  town: "M291 275 302 255 444 305 686 389 899 332",
};

const dashes: Partial<Record<MapName, number[]>> = {
  alpine: [10, 7],
  sound: [22, 7, 3, 7],
};

export function Plate({
  name,
  labels = true,
  route = true,
  points = true,
  scale = 0.8,
}: {
  name: MapName;
  labels?: boolean;
  route?: boolean;
  points?: boolean;
  scale?: number;
}) {
  const data = maps[name];
  const k = steady(scale);
  const lettering = { labels, k, compact: isCompact(scale) };
  return (
    <svg
      aria-hidden="true"
      className="sheet"
      viewBox="0 0 1200 820"
      preserveAspectRatio="xMidYMid slice"
    >
      <image href={`/maps/${name}.webp`} width={1200} height={820} />
      {name === "alpine" ? (
        <Alpine {...lettering} />
      ) : name === "sound" ? (
        <Sound {...lettering} />
      ) : (
        <Town {...lettering} />
      )}
      {route && (
        <g strokeLinecap="round" strokeLinejoin="round" fill="none">
          <path
            stroke="#fff9ea"
            strokeWidth={(name === "town" ? 14 : 8) * k}
            d={routes[name]}
          />
          <path
            stroke={data.color}
            strokeWidth={(name === "town" ? 9 : 5) * k}
            strokeDasharray={dashes[name]?.map((n) => n * k).join(" ")}
            d={routes[name]}
          />
        </g>
      )}
      {points &&
        data.points.map(([x, y, title], i) => (
          <g key={title} transform={`translate(${x} ${y}) scale(${k})`}>
            <circle r={10} stroke="white" strokeWidth="3" fill={data.color} />
            <circle r="4" fill="white" />
            {labels && (
              <text
                className="pinname"
                x={pinShift(name, i, lettering.compact)}
                textAnchor={name === "alpine" && i === 2 ? "start" : "middle"}
                y={pinOffset(name, i)}
              >
                {title}
              </text>
            )}
          </g>
        ))}
    </svg>
  );
}
