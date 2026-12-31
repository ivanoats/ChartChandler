# San Juan interisland ferries · sources and rights

The reader's task is to locate the four island landings and see where the crossings lie among the central San Juan Islands. This is an orientation map. It cannot establish a sailing order, a current connection, a safe course or the position of a particular slip.

## Why this geography

[Salish Sea Ferry Map](https://salishseaferrymap.com/) makes it easy to see how different operators connect communities across the region. Its geographic map and [route diagram](https://salishseaferrymap.com/schematic) make a useful comparison for two reader questions. Where is the landing relative to the shore? Which islands connect? For the first ChartChandler map, four closely spaced landings test both shoreline legibility and label association on a single page.

The site's [source notes](https://salishseaferrymap.com/about#sources), checked 2026-12-31, date the hand-curated network to September 2026. They describe operator research, schedule checks, OpenStreetMap routes and coastline-derived paths, plus separate basemaps and live vessel feeds. [OpenStreetMap data](https://www.openstreetmap.org/copyright) carry attribution and Open Database License obligations. The site does not establish a single reuse grant for all those inputs. The pilot uses the site as a design reference only. It imports none of its routes, terminal coordinates, tiles, artwork, feeds or code.

## Geographic inputs

The U.S. Census Bureau, U.S. Department of Commerce, supplies both layers from its 2025 TIGER/Line® Shapefiles for San Juan County, Washington, county code 53055. An independent read of each publisher archive on 2026-12-31 UTC matched the original local download byte for byte by SHA-256. Hash the ZIP bytes before extraction. Keep source acquisition out of the worker.

| Publisher archive | Bytes | SHA-256 |
| --- | ---: | --- |
| [All Lines · EDGES](https://www2.census.gov/geo/tiger/TIGER2025/EDGES/tl_2025_53055_edges.zip) | 1,707,806 | `515d152f549013c41da4896098a41381aecfa2021023fd68c5ce9ec7d1cf0fea` |
| [Area Hydrography · AREAWATER](https://www2.census.gov/geo/tiger/TIGER2025/AREAWATER/tl_2025_53055_areawater.zip) | 839,003 | `324ca5ce27b295066aaf9b922b0eb597b1ddaf10b5d039fd2f2e32d29908a09a` |

Each archive contains a projection file and an ISO metadata record ending in `.shp.iso.xml`. Both specify NAD83 geographic coordinates (EPSG:4269), with longitude then latitude in the shapefiles. Each metadata record is dated 2025-09-18 and gives October 2025 as the dataset's creation and last update month. Both download servers reported a file modification date of 2025-09-22 UTC. These dates describe the data release and packaging. They say nothing about service on a particular day.

## Rights and visible credit

In both ISO records, the access constraints state that there are none. The use constraints say the shapefiles have no copyright, permit use in products and publications, and require acknowledgment of the U.S. Census Bureau. The [2025 technical documentation, sections 1.1–1.2](https://www2.census.gov/geo/pdfs/maps-data/data/tiger/tgrshp2025/TGRSHP2025_TechDoc.pdf#page=12) explains the U.S. public-domain basis under 17 USC §105 and the separate trademark conditions. Reserve TIGER/Line® for identifying the data. Keep it out of the product name. The Census Bureau makes no accuracy warranty. These files are unsuitable for survey, legal boundary or navigation work.

Display both lines prominently in print and on the offline page.

> Source · U.S. Census Bureau, 2025 TIGER/Line® · San Juan County, WA
>
> TIGER/Line® is a registered trademark of the U.S. Census Bureau.

## Check the landing names

The [Census feature class table](https://www2.census.gov/geo/pdfs/maps-data/data/tiger/tgrshp2025/TGRSHP2025_TechDoc.pdf#page=120) identifies `L4165` as a ferry crossing. In the full county All Lines file, 50 such edges share the name `San Juan Islands Ferry Crossing`. Counting the two ends of each edge by coordinate gives six locations that occur once. Four terminate at the island landings below. The other two lead out of the study area. Neither an edge split nor a crossing of the map frame establishes a terminal.

Washington State Ferries' [route overview](https://wsdot.wa.gov/sites/default/files/2021-04/WashingtonStateFerries-RouteMap.pdf) shows these islands and lists the four terminal names on page 2. The operator's individual terminal pages corroborate the names. The positions below come from the Census line ends, independently of the operator illustrations. Coordinates identify exact source vertices for checking label placement. The number of digits overstates real-world accuracy.

| Map label | Operator name | NAD83 longitude | NAD83 latitude |
| --- | --- | ---: | ---: |
| Friday Harbor | [Friday Harbor](https://wsdot.com/ferries/vesselWatch/TerminalDetail.aspx?terminalid=10) | −123.014296 | 48.536102 |
| Orcas | [Orcas Island](https://wsdot.com/ferries/vesselWatch/TerminalDetail.aspx?terminalid=15) | −122.943784 | 48.597588 |
| Shaw | [Shaw Island](https://wsdot.com/ferries/vesselWatch/TerminalDetail.aspx?terminalid=18) | −122.929813 | 48.584425 |
| Lopez | [Lopez Island](https://wsdot.com/ferries/vesselWatch/TerminalDetail.aspx?terminalid=13) | −122.882907 | 48.571179 |

Checked against the operator on 2026-12-31. For actual travel consult [Washington State Ferries](https://wsdot.wa.gov/travel/washington-state-ferries). The geographic lines alone cannot tell a reader which stops a vessel serves on any trip.

## The westbound departure

The Census crossing layer has a single southeast spur from Orcas. The first proof reproduced that spur faithfully, but the reviewer pointed out that a direct ferry to Friday Harbor heads west. The [Washington State Department of Transportation ferry layer](https://data.wsdot.wa.gov/arcgis/rest/services/Shared/FerryRoutes/MapServer/1) shows both branches in [San Juan Islands feature 16](https://data.wsdot.wa.gov/arcgis/rest/services/Shared/FerryRoutes/MapServer/1/query?objectIds=16&outFields=Display%2COwner&outSR=4326&f=pjson). The [operator's route listing](https://wsdot.com/ferries/schedule/ScheduleDetail.aspx?arrivingterm=10&departingterm=15) distinguishes trips via other islands.

The blue arrow is an editorial direction cue for the direct trip. It points from the Census terminal toward the western crossing corridor. The arrow represents neither a surveyed track nor a scheduled service. The WSDOT layer carries a copyright notice. It corroborates direction only. No vertices, tiles or artwork from it or the comparison site enter the design. The orange network, its original pins and the independent reference controls stay unchanged.

## Rebuild and review the map

The owner approved this specific derived subset and the terms above on 2026-12-31. [ADR-044](adr/044-san-juan-proof.md) records the scope. Follow the [workspace setup](../README.md#set-up-the-workspace), including Chromium. Run this from the checkout with a new directory.

```sh
services/factory/.venv/bin/chart-chandler salish-proof --output runs/san-juan
```

Open `atlas.pdf` at actual size, or use `page-01.png` as a 300 dpi preview. The sheet trims to US Letter landscape and has an extra ⅛ inch on each side. Print at 100% on larger stock to preserve 1:75,000. The bar should measure 26.67 mm. The area labels identify islands, and bold labels identify terminal dots. The darker lines show the shape of crossings. No line encodes a timetable.

Open `index.html` directly. Use the terminal buttons to locate an island landing. Focus the map and use +, −, the arrow keys and Home. The scale bar changes with zoom. This viewer embeds its data, fonts and licenses and needs no tile server. Both formats share the same projected design. The web view hides secondary island names at phone fit and enlarges terminal names.

Review both versions against the [rubric](quality.md#design-rubric). Can a first-time visitor locate all four terminals and trace the interisland links? Can they tell which marks indicate landings and which are line junctions? Check the source year, limitations and credit in each medium. Compare the reports in `review.json` with the [independent controls](../fixtures/oracles/salish.md). Each QA report leaves VIS-01 and RUN-01 unverified. The paired build checks identical repeats. Separate process-death tests exercise recovery.

A reviewer who has inspected both files can record a decision locally. Use the review SHA-256 printed by the original command. Set the variables below from the review, choosing `approve`, `revise` or `reject`. The command checks the files and refuses a second receipt. A new edition needs a fresh folder and decision.

```sh
services/factory/.venv/bin/chart-chandler salish-decision runs/san-juan \
  --sha256 "$REVIEW_SHA256" --reviewer "$REVIEWER" --decision "$DECISION" \
  --notes "$NOTES" --confirm-owner-review
```

## Reproduce the subset

Rendering uses the checked-in subset. To audit the import separately, save the two publisher ZIPs above locally and set EDGES and AREAWATER to their paths. Use the locked Python environment and GDAL with ogr2ogr on PATH. The first import used GDAL 3.13.4.

```sh
mkdir -p runs
services/factory/.venv/bin/python scripts/import_salish.py "$EDGES" "$AREAWATER" runs/census-check
cmp fixtures/public/san-juan.geojson runs/census-check/san-juan.geojson
cmp fixtures/public/san-juan.provenance.json runs/census-check/san-juan.provenance.json
```

The importer joins edges at degree-two nodes, keeps complete branches inside a 19.05 × 11.43 km frame and subtracts dissolved salt water to represent land. Inland lakes are omitted. EPSG:1188 maps NAD83 into WGS 84 with zero angular offset here. The design uses NAD83 / UTM zone 10N. The 10 m specification tolerance concerns transformation and drawing fidelity. It conveys no claim about the real location of a dock. New scripts or label repertoires need a typography review. The importer and worker refuse unregistered text.

## Independent checks and limitations

A separate evaluator prepared the [reference measurements](../fixtures/oracles/salish.md) from the two publisher ZIPs before seeing either render. It used the original edge IDs and endpoints and dissolved the geographic water polygons before projecting the result. The importer instead projects each water polygon before union. The evaluator uses the frozen projected center and compares the actual PDF paths, decoded pixels and Chromium output with the frozen controls. It also checks that the directional annotation starts at Orcas, heads west through water and meets the reference corridor. The arrow tolerance concerns an editorial mark.

Both implementations use PROJ and assume the documented zero-offset datum operation. The controls can catch changes in placement, scale, feature selection and ink. They do not independently validate PROJ, the publisher's positional accuracy or current operations.

Keep the original jobs directory beside the exported files until review. The decision command rebuilds the review from those checkpoints and checks both reports and repeats. Treat a changed worker, dependency version or missing ledger as grounds to regenerate and review the new pair. The operator records an explicit human decision only. No automated check supplies it.
