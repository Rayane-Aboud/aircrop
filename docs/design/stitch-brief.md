# Aircrop: design brief for Google Stitch

The brief describes a **design system and screen templates** that can take
new features without a redesign. Every screen is built from three modes:

| Mode | Inspired by | Used for |
|---|---|---|
| **Workspace** | AutoCAD / QGIS: canvas, layers, toolbars, inspector, status bar | fields, maps, orthomosaics, flight planning, live drones |
| **Document** | Notion / Google Docs: table of contents, sections, comments, export | analysis reports, flight logs, field records |
| **Analytics** | Power BI: filter pane, KPI tiles, bar and line charts, drill-down, cross-filtering | health trends, comparisons between farms, fields, crops, seasons |

The look is a **professional instrument, not a SaaS template**: dense,
precise and keyboard-first, like QGIS, AutoCAD, Blender or Figma. AI-generated
interfaces give themselves away with big rounded cards, soft shadows, lots of empty
space and generic icons. Prompt 0b forbids these explicitly, because Stitch drifts
back to them by default.

How to use it in Stitch:
1. Choose **Web**. Paste **0a**, **0b** and **0c** in order: the product and shell,
   the visual rules, then the interaction mechanics.
2. Paste the screen prompts one at a time in the same project. Start each with
   "Using the Aircrop design system above".
3. Dark mode: *"Same screen in dark mode, same tokens."* Compact density:
   *"Same screen, compact density."*
4. When a result drifts toward a template look, send: *"Apply the Aircrop
   anti-template rules: exact token hex values only (no slate, no indigo),
   2–4 px radius, hairline borders, no shadows, 28 px controls, denser
   layout, IBM Plex Sans / Mono, tabular numbers."*
5. Export as HTML/Tailwind or Figma and give it to Claude Code to implement.

Why these colours (for you, not Stitch): professional tools build their
chrome from near-neutral greys in small lightness steps. Blender's panels sit
around #303030 and #3D3D3D, QGIS "Night Mapping" around #323232 and #222, Esri
Calcite's dark surfaces at #212121, #2B2B2B, #363636 and #404040, and AutoCAD's
drawing area at RGB 33,40,48. The "AI look", by contrast, is Tailwind's
default slate greys, indigo accent, Inter, and rounded cards with grey shadows.
The palette in 0b therefore uses neutral greys with a faint warm, paper-like
tint, which suits mapping and agriculture. Elevation comes from lightness
instead of shadows, and the selection blue is separate from the brand green.
The data colours are colour-blind safe: about 1 in 12 men has a red-green
deficiency, which is why Bloomberg ships alternative schemes. Every text
colour is at least 4.5:1 on its backgrounds (WCAG AA), except "faint", which
is reserved for non-essential hints.

Which features exist today (for you, not Stitch):

| Exists | Planned (designed now so the UI is ready) |
|---|---|
| roles, farmers, lands with boundaries, photo analysis (YOLO), AI reports + PDF, weather, orthomosaics (WebODM), drone fleet + simulator, monitoring | analytics explorer, health maps per zone, comparing survey dates, comments, field-laptop sync, organisations, alerts, FR/AR languages |

---

## 0a: product and application shell (paste first)

```
Design the application shell for "Aircrop", a professional web platform for
agronomists in Algeria who monitor crop health with drones, satellite imagery
and AI. Desktop-first (1440 px), usable on tablets; farmers also read their
reports on phones.

Data hierarchy (drives navigation): Organisation → Farmers (called Projects)
→ Fields (lands, with a drawn boundary) → Surveys over time (photo analyses,
drone flights, orthomosaics) → findings (healthy / stressed zones,
detections, recommendations).

The product works in three modes that share one shell:
1. WORKSPACE, like AutoCAD or QGIS: a full-bleed map canvas with a layers
   panel, drawing and measuring toolbars, a properties inspector and a
   status bar.
2. DOCUMENT, like Notion or Google Docs: a readable page with a table of
   contents, numbered sections, figures, tables, comments and export to PDF.
3. ANALYTICS, like Microsoft Power BI: a filter pane, KPI tiles, bar,
   stacked-bar and line charts that cross-filter each other, and click to
   drill down (organisation → farmer → field → survey).

Shell:
- Left icon rail with labels on hover, collapsible to 56 px: Home,
  Projects, Fields, Analytics, Reports, Fleet, Orthomosaics, Admin, System.
- Top bar: breadcrumb (Projects / Karim Haddad / North Field / Survey 12 Mar),
  global search and command palette (Ctrl+K), "+ New" menu (field,
  analysis, flight, orthomosaic), notifications bell, sync status chip
  ("Online · synced 2 min ago" or "Offline · 14 changes waiting"), language
  (EN / FR / عربي), user menu.
- Bottom status bar (in workspace mode): cursor coordinates, scale, layer
  count, background jobs ("2 analyses running"), fleet ("3 drones flying").
- Panels are dockable: resize, collapse to a 40 px icon strip, reorder,
  open side by side (split view), and pop out to a second monitor. The
  layout is remembered per user.
- Keyboard-first: every command has a shortcut shown in menus and
  tooltips (e.g. "Measure area  M"); Ctrl+K or Space opens the command palette.
- Right-side inspector shows the properties of whatever is selected
  (a field, a drone, a zone, a report).
Show the shell with an empty Home page.
```

## 0b: visual rules and components (paste second)

```
Design system for Aircrop. It must look like a professional instrument
(QGIS, AutoCAD, Blender, Figma, Linear), NOT a generic SaaS or
AI-generated template.

ANTI-TEMPLATE RULES (strict):
- Corner radius 2 px on controls, 4 px on panels; never 8 px or more,
  no pill-shaped buttons (only status pills are rounded).
- Flat surfaces separated by 1 px hairline borders; NO drop shadows except
  one subtle shadow on floating menus and popovers; no glassmorphism, no
  gradients, no blur.
- Dense: controls 28 px high (24 px in compact), table rows 32 / 28 px,
  4 px grid, 8–12 px panel padding. Maximise the map / canvas: panels
  take at most 25 % of the width.
- No hero sections, no big empty cards, no decorative illustrations,
  emoji or stock photos. Satellite imagery, maps and charts are the visuals.
- Icons: a custom 16 px line icon set drawn on a pixel grid, 1.5 px stroke,
  square caps, domain-specific (field boundary, split zone, measure
  distance, measure area, vertex edit, layer, orthomosaic, health map,
  detection box, drone, flight lines, photo point, home point, battery,
  GPS fix, sync, compare / swipe). Not a rounded generic set.
- Colour is functional, never decorative: neutral greys for chrome; one
  field green for primary actions and "healthy"; an engineering blue ONLY
  for selection, focus and the active tool; amber for warnings; red for
  errors. No neon, no pure black (#000), no pure white text on dark.
- Do NOT use the default web-template palette: no slate / zinc blue-greys,
  no indigo or violet accents, no blue-purple gradients, no emerald
  "success" green. Use only the hex values below.
- Numbers: tabular numerals everywhere; coordinates, dimensions and
  telemetry in a monospace (JetBrains Mono or IBM Plex Mono), so values
  never jitter while they change. Always a unit (ha, m, m/s, cm/px, %, °C).

TOKENS (use these exact values):
Greys are almost neutral with a faint warm, paper-like tint (cartographic
paper, not blue slate). Elevation is shown by lightness steps, never by
shadows. In dark mode inputs are inset darker than the panel; in light mode
they are white on a warm panel.

LIGHT ("drafting paper")
  canvas (behind panels and map)  #E9E8E3
  panel                           #F6F5F1
  panel-raised / panel header     #EEEDE8
  input / inset                   #FFFFFF
  hover                           #E4E3DD
  border hairline                 #D6D4CC
  border strong                   #BAB8AF
  text                            #1D1E1B
  text muted                      #55554E
  text faint (hints only)         #7E7D75
  field green (primary, healthy)  #3A7533   (white text on it)
  selection blue                  #2C66A8   (selection fill #2C66A81F)
  amber (stressed, low battery)   #8A570A
  red (error, offline)            #B0352C

DARK ("night survey")
  canvas                          #191A18
  panel                           #252623
  panel-raised / panel header     #2E2F2B
  input / inset                   #1D1E1B
  hover                           #33342F
  border hairline                 #3A3B36
  border strong                   #4C4D47
  text                            #DDDCD4
  text muted                      #A6A59B
  text faint (hints only)         #7C7B72
  field green                     #7DB86A   (dark text on it)
  selection blue                  #6AA2E0   (selection fill #6AA2E029)
  amber                           #D9A847
  red                             #E2675D

DATA COLOURS
- Categorical, colour-blind safe (Okabe-Ito), readable on satellite
  imagery, for drones / farmers / crops: #E69F00 #56B4E9 #009E73
  #F0E442 #0072B2 #D55E00 #CC79A7 #F5F5F0.
- Vegetation health (sequential, avoids red-green confusion): brown →
  ochre → straw → green: #7A4A1E #B7883A #E3D28A #8DBF5A #2F7D32.
- Change between two dates (diverging): worse #A6611A, no change #F0EEE6,
  better #018571.
- Status always shows colour + text (+ icon), never colour alone.

TYPE
- IBM Plex Sans for the interface (13 px UI, 12 px dense tables), IBM Plex
  Mono for coordinates, dimensions, telemetry and IDs; tabular numerals.
  11 px uppercase section labels, letter spacing 0.06 em; titles 16–20 px
  semibold; document body 15 px / 1.55.

COMPONENT SHEET:
- Buttons: primary, secondary, ghost, danger, icon-only (28 px square);
  split button; segmented control; toggle buttons in toolbars.
- Inputs: text; numeric with unit suffix and stepper; select; multi-select
  chips; date / date-range; slider paired with a numeric field; toggle;
  colour swatch; file drop zone.
- Trees and lists: layer tree and history tree with indent guides, eye
  (visibility) and lock toggles, drag handles, badges for warnings.
- Property inspector: two-column key / value grid, collapsible groups,
  inline editing.
- Data: KPI tile (label, value, unit, delta ▲ 12 %, sparkline); data
  table with sorting, column chooser, grouping, row selection, sticky
  header, pagination, export.
- Charts: vertical / horizontal bars, stacked and 100 % bars, grouped
  bars, line, area, combo bar+line, histogram, calendar heatmap, small
  multiples; thin gridlines, direct labels, legend, tooltip, units.
- Map chrome: zoom, scale bar, north arrow, coordinates readout, layer
  legend, drawing toolbar, timeline slider, swipe compare handle.
- Feedback: status pills (healthy, stressed, no detection, processing with
  pulsing dot, queued, failed, offline, ready, flying), inline validation,
  toast, notification list, progress bar, skeleton, empty state (one line +
  one action).
```

## 0c: interaction mechanics and states (paste third)

```
Interaction sheet for Aircrop (show each as an annotated frame):
1. States matrix for inputs, tree rows and toolbar buttons: default,
   hover, focused (blue ring), active / pressed, selected, disabled,
   read-only, locked, loading, warning (amber), error (red), and "synced
   from another device" (small sync badge).
2. Scrubbable numeric field: drag horizontally on the label to change the
   value (Shift = fine, Ctrl = coarse), mouse wheel while hovering, and
   inline math ("60 * 1.5" → 90 m). Show the cursor and a live value tooltip.
3. Right-click context menu on the map (on a field, a zone, a drone) with
   grouped commands and their shortcuts; and a floating contextual toolbar
   that appears next to the current selection (e.g. a selected zone:
   edit, split, measure, analyse, delete).
4. Command palette (Ctrl+K): fuzzy search over commands, fields, farmers
   and reports, with recent items, categories and shortcut hints.
5. Dockable panels: collapsed to icon strip, resized with a drag handle,
   two panels docked side by side, one popped out.
6. Hover HUD on the map: a small monospace readout near the cursor
   (lat/lon, distance from the last point, area while drawing).
7. Long operations: inline progress in place (not a blocking modal),
   cancellable, with a background-jobs list in the status bar.
```

---

## 1: sign in

```
Sign-in screen. Centred card on a canvas with a faint technical grid. Logo
and "Aircrop", subtitle "Crop health platform". Username, password, "Sign
in"; error state; language switch EN / FR / عربي. Note "Accounts are
created by your administrator." Also show the session-expired variant.
```

## 2: home (analytics overview)

```
Home for an agronomist, ANALYTICS mode. Filter row: season, wilaya, crop,
date range. KPI tiles: fields monitored 42 · hectares 1 260 · surveys this
month 37 · fields with stress 9 (▲ 3) · drone flight hours 18.
Charts: stacked bars "Field health by month" (healthy / stressed / no
detection, 12 months); horizontal bars "Most stressed fields" (top 10 with
% of stressed regions); line "Average health score by crop". Right column:
"Needs attention" list (field, issue, since when, button "Open"), "Recent
activity" timeline (analysis done, flight completed, orthomosaic ready),
and a small map of all fields coloured by latest health.
Clicking a bar drills down to that month's surveys.
```

## 3: projects (farmers) list

```
Projects list (each project is a farmer), table template, compact
density. Toolbar: search, filters (wilaya, crop, health), column chooser,
export CSV, "+ New project". Columns: farmer, phone, fields (count), total
hectares, crops, latest survey date, health mini-bar (healthy vs
stressed share), alerts, agronomist. Row hover shows actions; selecting a row
opens the inspector on the right with the farmer's details, fields list and a
small health trend chart. Toggle to switch between table and card grid.
```

## 4: project overview (one farmer)

```
Farmer overview "Karim Haddad", combining DOCUMENT and ANALYTICS. Header
with contact details, assigned agronomist, actions "+ New field", "New
analysis", "Share report". Tabs: Overview, Fields, Surveys, Reports, Notes.
Overview: KPI tiles (4 fields, 38.5 ha, 11 surveys, 1 field stressed),
grouped bar chart "Health by field" across the last 6 surveys, map of the
farmer's fields with health colours, and a notes section with dated comments.
```

## 5: field workspace (the AutoCAD-like core)

```
Field workspace for "North Field" (12.8 ha, wheat, Blida), WORKSPACE mode,
full-bleed map.
Left panel "Layers" (grouped, each with eye toggle, opacity, legend):
Base maps (Satellite Esri, Sentinel-2 cloudless 2024), Field (boundary,
zones, annotations), Surveys (orthomosaic 12 Mar, health map 12 Mar,
detections: healthy / stressed boxes), Flights (planned lines, flown
trails, photo points).
Top toolbar: select, pan, draw polygon, edit vertices, measure distance,
measure area, add annotation, split zone, compare (swipe), export map
(PNG / GeoTIFF / KML).
Bottom: survey timeline slider with dated markers (Jan → Jun) to move
through time; a status bar with coordinates, scale and "Area 12.8 ha".
Right inspector for the selected zone "Zone B · 2.1 ha": health score,
stressed share, last detections, crop stage, linked reports, "Create task".
A floating contextual toolbar sits next to the selected zone; a right-click
menu is open on another zone; while measuring, a monospace HUD near the
cursor shows "214.6 m · 1.82 ha". Left, under Layers, a "History" tree
lists every survey and edit of this field in time order (boundary edited,
analysis 12 Mar, flight 28 Mar, orthomosaic ready), each clickable to show
the field as it was.
Tabs above the canvas: Map, Analyses, Orthomosaics, Flights, Weather,
Documents.
```

## 6: new analysis (upload wizard)

```
"New analysis" as a 3-step wizard in a large drawer: 1) Photos: drop zone
"Drop drone or field photos", thumbnails with EXIF date and GPS detected,
remove buttons, "Use sample photos"; 2) Context: field (preselected),
capture date, coordinates override, crop stage, notes; 3) Review and
start. After starting: a progress view with stepper Uploaded → Detecting
(YOLO) → Weather → Writing report → Done, live per-photo status, and "You
can close this, we will notify you".
```

## 7: analysis report (document)

```
Analysis report "North Field · Survey 12 Mar 2026", DOCUMENT mode. Left:
table of contents (Summary, Verdict, Findings by zone, Images, Detections,
Weather, Recommendations, Method, Comments). Right margin: comments thread
with mentions and a "Resolve" action.
Sections: verdict card (pill "Stressed", confidence 68 %, healthy 6 vs
stressed 7 regions); written summary; horizontal bar chart of stress by
zone; image gallery with bounding boxes and per-image verdicts (click to
open a lightbox); detections table (class, confidence, image, zone);
weather at capture with a small 7-day rain and temperature combo chart;
numbered recommendations with priority tags; method note (model version,
date). Top actions: Download PDF, Share with farmer, Compare with previous
survey, Print. Readable 760 px column; figures can expand to full width.
```

## 8: compare surveys

```
Compare two surveys of the same field. Split view: left 12 Mar, right
28 Mar, synced maps with a swipe divider, plus a "change" layer using a
diverging colour scale (worse / better). Below: bar chart of health by
zone for both dates side by side, and a table of zones that changed most
(zone, before, after, Δ). Date pickers at the top to choose the surveys.
```

## 9: analytics explorer (Power BI-like)

```
Analytics explorer, ANALYTICS mode, for deep analysis.
Left filter pane (collapsible): organisation, agronomist, farmer, field,
crop, wilaya, season, date range, verdict, survey type; each filter shows
counts; "Clear all".
Canvas of visuals in a grid that the user can rearrange and resize:
- clustered bar "Stressed share by field" (sortable, top N),
- stacked bar "Surveys by month and verdict",
- line "Health score trend by crop",
- calendar heatmap of survey activity,
- histogram "Detection confidence",
- matrix table with row groups (farmer → field) and conditional colour.
Clicking a bar cross-filters every other visual (highlighted state shown),
right-click shows "Drill down / Drill through to field / See records".
Charts are restrained: thin gridlines, direct value labels, no 3D, no
gradients, no decorative donuts.
Top bar: saved views ("Wheat, spring 2026"), "Add visual", "Export to
Excel / PDF", "Share". Show one visual focused in a full-screen view with
its data table below.
```

## 10: reports archive

```
Reports archive, table template. Saved filters on the left (All, This
month, Stressed, Shared with farmers, Drafts). Table: report, field,
farmer, survey date, verdict pill, author, status (draft, final, shared),
PDF action. Bulk actions on selected rows: download ZIP, share, archive.
Farmers see a simplified version titled "My reports" with cards and a
large "Download PDF".
```

## 11: orthomosaics

```
Orthomosaics, WORKSPACE + list. Left: runs list with status (uploading
120 / 340 photos, queued, processing 45 % with stage name, completed,
failed with reason), photo count, quality preset (Fast / Full), duration.
Centre: selected completed orthomosaic on the map canvas with layer controls
(orthophoto, surface model, contours), opacity, and the field boundary.
Right inspector: resolution (cm/px), area, capture date, processing time,
downloads (GeoTIFF, report PDF, 3D model, point cloud). "New
orthomosaic" opens an upload drawer that accepts photo batches.
```

## 12: fleet operations (live)

```
Fleet operations, WORKSPACE mode with live data. Map canvas centred on a
field: each drone has its own colour, planned flight lines (dashed), flown
trail (solid) with photo points, and markers with a heading arrow and
label. Left panel "Mission": field, then altitude, side and front overlap
and speed as scrubbable numeric fields paired with sliders;
stat tiles (area, resolution cm/px, photos, lines, drones, duration);
warning when a route exceeds one battery with "Use at least 2 drones";
drone chips to select; "Launch survey". A "Simulation" section (spawn N
simulated drones, speed 1× / 2× / 5×, clear).
Bottom dock: drone cards in a horizontal strip (name, SIM / REAL tag,
phase pill: ready, taking off, surveying, returning, landing, pre-arm
failed, offline; altitude, speed, satellites, photos, battery bar,
mission progress bar, last autopilot message, "Return home", "Land now").
Right inspector for the selected drone with a battery-over-time line chart
and an event log.
```

## 13: flight log (document)

```
Flight log for a completed mission, DOCUMENT mode: summary (field, date,
drones, duration, distance, photos taken vs planned 820 / 793, coverage
%), map with each drone's trail, a replay timeline with play / pause,
battery and altitude line charts per drone, events table (takeoff, mission
start, warnings, landing), and a link "Build orthomosaic from these
photos".
```

## 14: administration

```
Administration, table + inspector. Tabs: Users, Organisations, Roles,
Devices (field laptops and drones). Users table: name, role (super admin,
agronomist, farmer), organisation, managed by, status, last login.
"Invite user" drawer. Devices tab: field laptops with sync status (last
sync, pending changes, storage) and registered drones (model, connection
type: radio / 4G / simulated, firmware, flight hours).
```

## 15: system status

```
System status for operators, ANALYTICS mode: service health tiles
(API, workers, ML, database, queue, fleet, WebODM) with up / degraded /
down; bar chart of analyses per hour; queue length line chart; failed jobs
table with retry; field-laptop sync table (site, online, last sync, pending
changes, conflicts); link "Open Grafana" for details.
```

## 16: settings and farmer mobile view

```
Two screens. (a) Settings: profile, language (EN / FR / عربي with
right-to-left preview), units, theme (light / dark / system), density
(comfortable / compact), notification preferences. (b) Farmer phone view
(390 px): list of their fields with the latest verdict, one report opened as
a simple document (verdict, three recommendations, photos, "Download PDF"),
large touch targets, works offline.
```

---

## Constraints for bringing the result into the code
- Stack stays React 19 + Tailwind 4 + react-leaflet; charts can use one
  library (e.g. Recharts or ECharts); maps keep Leaflet.
- Colours stay CSS variables with light and dark values, toggled by
  `data-theme` on `<html>`; density as a second attribute. The token names in
  0b map onto the existing variables (`--bg`, `--panel`, `--border`, `--text`,
  `--muted`, `--faint`, `--green`, `--warn`, `--danger`) plus new ones
  (`--panel-raised`, `--inset`, `--hover`, `--border-strong`, `--select`).
- Build the shell and components first (0a, 0b). Then the three mode templates
  (workspace, document, analytics). Screens then mostly compose those templates.
