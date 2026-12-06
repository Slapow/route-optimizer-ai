# Front end

A plain HTML/CSS/JavaScript site with two pages:

- **`index.html`**, the route planner. Click the map to add stops and press
  *Optimize route*. Our route (solid blue) and OSRM's (dashed orange) are drawn
  on top of each other, with a side-by-side comparison of distance, travel
  time, compute time and nodes explored.
- **`benchmarks.html`**, the benchmark results. Summary numbers, four charts
  (distance gap, travel-time gap, compute time, nodes explored) and a full data
  table.

There are no build tools. Leaflet (maps) and Chart.js (charts) load from a CDN.

## Run it

Pages must be served over HTTP, not opened as a file (browsers block
loading JSON and JS modules from `file://`).

**With the backend (real routes):** start OSRM and the API as described in
`BACKEND_SETUP.md`, then open <http://localhost:8000>. The API serves these
pages itself. The badge in the top-right should say *Live · OSRM connected*.

**Front end only (sample data):** use VS Code's *Live Server* extension
(right-click `frontend/index.html`, *Open with Live Server*), or run
`python -m http.server 5500 --directory frontend` from the repo root and open
<http://localhost:5500>. If the API isn't running, the pages fall back to the
JSON in `mock/` and the badge says *Sample data*.

## Live API or sample data

`useMock` in `CONFIG` at the top of `js/common.js` decides:

- `"auto"` (default): ask `GET /api/health`; use the live API if it answers,
  otherwise the sample data.
- `true` / `false`: always sample data / always the live API.

Add `?mock=1` or `?mock=0` to a page's URL to force one for that visit, e.g.
`benchmarks.html?mock=1` to show the sample charts.

Stops can only be placed inside the outlined Toledo study area
(`studyArea` in `CONFIG`, the same box as `src/get_map.py`).

If the backend's JSON doesn't match `docs/API_CONTRACT.md`, the page shows
exactly which field is missing.

## Project layout

```
frontend/
  index.html          route planner page (markup only)
  benchmarks.html     benchmarks page (markup only)
  css/
    style.css         all styles: colors (CSS variables), layout, both pages
  js/
    common.js         shared: CONFIG settings, fetch calls, formatting, theme colors
    planner.js        route planner: Leaflet map, stop list, results table
    benchmarks.js     benchmarks: averages, Chart.js charts, stat tiles, table
  mock/
    optimize.json     sample /api/optimize response
    benchmarks.json   sample benchmark results (synthetic)
```

Each JS file is split into labeled sections (banner comments) so you can
jump to the map code, the charts and so on.

## Notes

- **HTML, CSS and JS stay in separate files.** No `style="..."`, no
  `<style>` blocks, no inline `<script>` or `onclick`.
- **JS never builds HTML strings.** Repeated markup lives in `<template>`
  elements in the HTML; JS clones them and sets `textContent`.
- **Colors live only in `css/style.css`.** Map routes are styled with CSS
  classes, and charts read the CSS variables through `cssVar()` in `common.js`.
  The theme uses the team colors (blue `#003e7e`, gold `#ffd200`, magenta
  `#a2047d`) as `--brand-*` variables at the top of `style.css`. Chart colors
  are adjusted versions so they stay readable for color-blind viewers.
- The one exception is the map attribution in `CONFIG`, which Leaflet
  requires as an HTML string.

## Sample data is fake

`mock/` contains made-up numbers and grid-shaped routes in Toledo that don't
follow real streets. It's only shown when the API isn't running (or with
`?mock=1`). Real results come from `data/benchmarks.json`.

`tests/test_optimizer.py` checks the optimizer's output against the field
names in `mock/`, so keep those files in the same shape.
