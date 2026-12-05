# Station limit, beats and fixed points

`TAN_EAST_dummy.geojson` is a **dummy** file that shows the structure (the real boundary is NOT in this repository).
To load the real boundary of a station:

1. Open the official station map (PDF) and trace it on Google My Maps / QGIS: one polygon for the station limit (`kind: limit`),
   one polygon per beat (`kind: beat`, `beat: 1..4`, `name`), and one point per fixed place (`kind: point`, `name`, `beat`).
2. Export as GeoJSON with top-level `"station": "<station key>"` (keys are in `kaaval/config.py`).
3. Put it in a **private** location and call `kaaval.geo.load_geojson_override(path)` at start-up (add to `app.py`), or ask for the DB-table version.

GeoJSON order is `[longitude, latitude]`. Do not commit the real boundary to a public repository.
