# Review a map made elsewhere

`map-review` measures a PDF, an image or a web map that ChartChandler did not draw. It runs on your computer, uses no AI model and writes a report only you can see. [ADR-060](adr/060-outside-maps.md) sets what it may read, and [ADR-061](adr/061-measured-map-review.md) records how it measures.

It cannot tell you whether places, names or coordinates are right. That needs the source data. The top of every report says so, and a section below the findings lists everything else it could not check.

## Run it

Install the workspace with the [README steps](../README.md#set-up-the-workspace). A web review also needs the pnpm packages and Chromium.

```sh
# A PDF, with the size you plan to print
services/factory/.venv/bin/chart-chandler map-review ~/maps/trails.pdf \
  --permission "I made it" --size 11x17in \
  --reader "First-time visitors" --task "Find the shortest loop from the parking lot"

# A flat image always needs a size
services/factory/.venv/bin/chart-chandler map-review ~/maps/poster.png --permission "My client sent it for review" --size a2

# A web map, on your computer or public
services/factory/.venv/bin/chart-chandler map-review http://localhost:5173/ --permission "I made it"
```

`--permission` is required and kept in the report. `--size` takes a paper name or a size in inches, millimeters or centimeters. Name the reader and their task together. Without them the report covers legibility only.

The command prints where it saved `report.html`. Each review gets a new folder under `runs/`, which Git ignores. Use `--output runs/my-review` to choose the name.

## What it measures

| Map | Checks |
|---|---|
| PDF | Page size, image resolution, embedded fonts, smallest text, text contrast, thin and faint lines, colors that look alike with reduced red or green sensitivity |
| Flat image | Shape and resolution at the print size, and a rough overall contrast |
| Any web page | Text size and contrast, credit for the data, keyboard access, unnamed controls and console errors |
| MapLibre or Mapbox GL | All of that for the map's own labels, its line, point and area colors, and the credits its sources ask for |

A web review opens the page in a clean browser at desktop and phone sizes. It looks at three zoom levels where it can, and at dark mode when the page responds to that browser setting. It loads what the page itself loads. It follows no links, and holds back form posts and similar requests. An ordinary page load can still carry data in its address, as analytics often do.

Findings are serious, moderate or minor. Each says where it is, what was measured and what would fix it, and links to a picture with the place marked. The limits are starting points for general readers and are saved in `review.json`. A large sign or a handheld map in poor light needs stricter ones.

## What is left for you

- **Judgment.** Hierarchy, symbols, selection and layout are yours. The report ends with a blank [rubric](quality.md#design-rubric) and simulated color-vision pictures to look at.
- **False alarms.** A faint line may be meant as background. Check each finding against the map's purpose.
- **Missing words.** Text inside a picture, or converted to outlines, cannot be measured. The report says when that happens.

"No measured faults" is not approval, and a report is never acceptance evidence for a factory job.
