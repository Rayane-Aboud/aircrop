# Aircrop: redesign brief for Google Stitch

How to use it:
1. In Stitch, choose **Web**. Paste **Prompt 0** (design system) first.
2. Then paste one screen prompt at a time (1 → 10), in the same project, so
   every screen keeps the same style. After each one, ask Stitch to "keep the
   same design system as the previous screens".
3. Generate the dark version of a screen with: *"Same screen in dark mode,
   same tokens"*.
4. Export as **HTML/Tailwind** (or Figma) and give the export back to Claude
   Code to bring into `frontend/`. The app logic stays; only the presentation changes.

---

## Prompt 0: design system (paste first)

```
Design system for "Aircrop", a web platform for agronomists in Algeria who
monitor crop health with drones and AI. Desktop web app, responsive down to
tablet; a 1440 px wide layout.

Personality: a professional operations tool, calm and precise, data-dense
without clutter, map-first. Think of field-engineering software, not a
consumer app. No illustrations or stock photos; satellite imagery and data
are the visuals.

Layout: fixed left sidebar (256 px) with logo "Aircrop" (leaf/drone mark),
navigation items with icons, and at the bottom the signed-in user (avatar
initial, name, role), a light/dark toggle and "Log out". Main area on a
light grey canvas with white panels (8 px radius, 1 px hairline border, no
heavy shadows). Page header: small uppercase eyebrow label, page title,
one-line description, primary action on the right.

Colour tokens (provide light AND dark values):
- background (canvas), panel, border (hairline), text, muted text, faint text
- primary green #2EA86A (actions, active nav, healthy), green-dim for tinted
  backgrounds
- warning amber (stressed crops, low battery), danger red (errors, offline)
- 8 distinct series colours that stay readable on satellite imagery
  (for drones on maps)
Light: canvas #F4F6F8, panel #FFFFFF, text #1C2226. Dark: canvas #23282D,
panel #2A3036, text #E8EAED.

Typography: Inter (or similar humanist sans), 14 px body, tabular numbers for
measurements; titles 20 px semibold; eyebrows 11 px uppercase with letter
spacing.

Components to define: primary / ghost / danger buttons; text input, select,
range slider with value on the right; status pills (healthy = green,
stressed = amber, no detection = grey, processing = green with pulsing
dot, failed/offline = red); stat tiles (tiny uppercase label + bold
value); data table; tabs with underline; drawer sliding from the right;
progress bar; file drop zone; map panel with zoom controls and layer
switcher; empty states with one line of text and an action.

Content: English labels for now; layouts must tolerate French (about 30 %
longer) and later Arabic (right-to-left). Units: hectares, metres, m/s,
cm/px, °C, %. Sample data uses Algerian places (Blida, Mitidja, Sétif)
and names (Amine Belkacem, Karim Haddad).
```

---

## Prompt 1: sign in

```
Sign-in screen for Aircrop. Centered card on a canvas with a very faint
technical grid pattern. Logo mark and "Aircrop" wordmark, subtitle "Crop
health platform". Fields: Username, Password. Primary button "Sign in"
full width. Inline error state under the fields ("Invalid username or
password"). No sign-up link: accounts are created by an administrator. Small
footer: "Aircrop · Algeria".
```

## Prompt 2: projects (agronomist home)

```
Agronomist home page "Projects". Each project is a farmer the agronomist
manages. Header: eyebrow "Workspace", title "Projects", description "Each
project is a farmer you manage. Open one to see their lands and reports.",
primary button "+ New project". Grid of farmer cards (3 per row): avatar
initial, farmer name (Karim Haddad), username, number of lands (3 lands),
total hectares, date of last analysis, latest verdict pill. Show an inline
"New project" form panel (full name, username, password, "Create" button)
expanded above the grid. Sidebar items: Projects (active), Fleet, Reports.
```

## Prompt 3: project detail (a farmer's lands)

```
Project detail page for farmer "Karim Haddad". Breadcrumb "Projects /
Karim Haddad". Header with farmer name and "+ New land" button. List of
land cards: land name (North Field), crop (Wheat), location (Blida,
Algeria), area (12.8 ha), small satellite thumbnail of the field outline,
number of reports, latest verdict pill (healthy / stressed). A "New land"
form panel: name, crop (placeholder "e.g. Wheat"), place name (placeholder
"e.g. Blida, Algeria"), latitude and longitude (optional), "Create".
```

## Prompt 4: land detail, Analysis tab

```
Land detail page for "North Field" (Wheat · Blida, Algeria). Breadcrumb
"Projects / Karim Haddad / North Field". Under the header, a live weather
strip: current temperature, condition icon, humidity, wind, rain, and a
5-day mini forecast, with a refresh button. Tabs: Analysis (active), Map,
Orthomosaic.
Two columns:
Left panel "New analysis": large drop zone "Drop drone images here, or
click to select", thumbnails of selected images with a remove button,
optional capture date and coordinates (read from photo EXIF when present),
"Try a sample image" link, primary button "Analyse 4 images".
Right panel "Report history": list rows with verdict pill (healthy /
stressed / no detection, or "Processing" with pulsing dot), "4 images ·
12 Mar 2026 10:24", and a "PDF" download button. Clicking a row opens the
report drawer.
```

## Prompt 5: land detail, Map tab

```
Same land page, "Map" tab active. A large satellite map panel (Esri imagery)
showing the field boundary as a polygon being edited (vertex handles).
Toolbar above the map: "Draw boundary", "Edit", "Clear", "Save boundary"
(primary). Live readout chips: "Area 12.8 ha", "Boundary: 5 points,
unsaved". Layer switcher: Satellite (Esri) / Sentinel-2 cloudless 2024, and
overlay toggles for finished orthomosaics.
```

## Prompt 6: land detail, Orthomosaic tab

```
Same land page, "Orthomosaic" tab active. An orthomosaic is a single map
stitched from hundreds of drone photos (processed by WebODM).
Left: "New orthomosaic" panel: run name, quality preset segmented control
(Fast / Full), drop zone for flight photos, upload progress for batches
("Uploading 120 / 340 photos"), button "Start processing".
Right: "Runs" list: name, status pill (uploading, queued, running 45 %,
completed, failed), photo count, duration, created date.
Below: the selected completed run on a map ("Orthophoto" layer over the
satellite base, opacity slider) and download buttons: GeoTIFF, report PDF,
3D model.
```

## Prompt 7: analysis report drawer

```
A right-side drawer (560 px) over the land page showing one crop analysis
("Drone survey · 4 images"). Top: a progress stepper Uploaded → Detecting
→ Writing report → Done. Then the verdict card: big status pill "Stressed",
confidence 68 %, healthy regions 6 vs stressed regions 7, issues detected.
Weather at capture time (temperature, humidity, rain over the last days).
Agronomic summary paragraph and a numbered list of recommendations. "Per-image
breakdown": grid of annotated images with bounding boxes and per-image
verdict pills. Footer: "Download PDF report" primary button and a close
button.
```

## Prompt 8: reports archive

```
"Reports" page (eyebrow "Archive"). Filter bar: land select, verdict
filter, date range, search. Table columns: Land, Farmer, Report (images
count), Verdict (pill), Generated (date and time), and a PDF download
action. Show 10 rows with mixed verdicts, a "processing" row with a pulsing
dot, and pagination. Farmers see the same page titled "My reports" with
only their lands.
```

## Prompt 9: agronomists (super admin)

```
Super-admin page "Agronomists" (eyebrow "Administration"). Panel "Add an
agronomist": full name, username, email, phone, password, "Create". Table
"All agronomists": name, username, number of farmers, number of lands,
status (active / deactivated pill), date joined, row actions (deactivate).
Sidebar items for this role: Agronomists (active), Fleet, All reports.
```

## Prompt 10: fleet (drone operations)

```
"Fleet" page (eyebrow "Operations"): plan a survey flight over a field and
fly it with several drones in parallel; drones can be real or simulated.
Two columns.
Left column (360 px), stacked panels:
1) "Field" select: "North Field · Karim Haddad · 12.8 ha".
2) "Simulated drones": count input, sim speed select (Real time / 2× / 5×),
   buttons "Spawn at this field" (primary) and "Clear", status text
   "6/8 slots · 1 airfield".
3) "Survey mission": sliders Altitude 60 m, Side overlap 70 %, Front
   overlap 80 %, Speed 8 m/s; six stat tiles: Area 12.8 ha, Resolution
   1.6 cm/px, Photos 555, Lines 15 × 27 m, Drones 3, Duration 7 min; an
   amber warning line when a route exceeds one battery ("Use at least 2
   drones"); "Drones to fly" chips, each with its colour dot, plus
   "all ready (6)" link; full-width primary button "Launch survey with 3
   drones".
Right column: a large satellite map with the field outline (white dashed),
each drone's flight lines in its own colour, the flown trail as a solid
line with small dots where photos were taken, and drone markers (coloured
circles with a heading arrow and a label). Under the map, a grid of drone
cards: name, "SIM" or "REAL" tag, phase pill (ready, taking off,
surveying, returning, landing, pre-arm failed, offline), altitude, speed,
satellites, photos, a battery bar with %, a mission progress bar in the
drone's colour, the last autopilot message, and buttons "Return home" and
"Land now" while flying.
```

---

## Constraints for bringing the result into the code
- Stack stays React 19 + Tailwind 4 + react-leaflet; maps keep Leaflet.
- Colours stay CSS variables (`--bg`, `--panel`, `--border`, `--text`,
  `--muted`, `--faint`, `--green`, `--green-hi`, `--green-dim`, `--warn`,
  `--danger`) with light and dark values, toggled by `data-theme` on `<html>`.
- Shared classes to restyle first: `panel`, `eyebrow`, `btn-primary`, `btn-ghost`,
  `input`, `field-label`, `pill` (+ `pill-green`, `pill-warn`, `pill-danger`),
  `card-select`, drawer and stepper. Most screens use only these.
