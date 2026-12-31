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
