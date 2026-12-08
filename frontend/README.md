# Front end

An HTML/CSS/JS website with two pages:

- **`index.html`**, the route planner. Click the map to add stops and press
  *Optimize route*. Our route and OSRM's are drawn
  on top of each other, with a side-by-side comparison of distance, travel
  time, compute time and nodes explored.
- **`benchmarks.html`**, the benchmark results. Summary numbers, four charts
  (distance gap, travel-time gap, compute time, nodes explored) and a full data
  table.

There are no build tools. Leaflet (maps) and Chart.js (charts) load from a CDN.

## Running it

Pages must be served over HTTP, not opened as a file (browsers block
loading JSON and JS modules from `file://`).

**With the backend (real routes):** start OSRM and the API as described in
`BACKEND_SETUP.md`, then open <http://localhost:8000>. The API serves these
pages itself. The badge in the top right should be green and say *Live · OSRM connected*.

**Front end only (sample data):** run
`python -m http.server 5500 --directory frontend` from the repo root and open
<http://localhost:5500>. If the API isn't running, the pages fall back to the
JSON in `mock/` and the badge says *Sample data*.

## Live API or sample data

`useMock` in `CONFIG` at the top of `js/common.js` decides:

- `"auto"` default: ask `GET /api/health`; use the live API if it answers,
  otherwise the sample data.
- `true` / `false`: always sample data / always the live API.

Add `?mock=1` or `?mock=0` to a page's URL to force one for that visit, e.g.
`benchmarks.html?mock=1` to show the sample charts.

Stops can only be placed inside the outlined Toledo study area.

If the backend's JSON doesn't match `docs/API_CONTRACT.md`, the page shows
which field is missing.

## Files

```
frontend/
  index.html         route planner page
  benchmarks.html    benchmarks page
  css/style.css      all styles and colors
  js/common.js       settings (CONFIG), API calls, number formatting
  js/planner.js      map, stops and results table
  js/benchmarks.js   charts, summary tiles and data table
```

## Notes

- HTML, CSS and JS are kept in separate files, with no inline styles or scripts.
- The sample data in `mock/` is made up, so is only used for testing.
