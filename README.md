# Ditches Processor — QGIS Plugin

A QGIS 3.x plugin that combines three shapefiles — **ditch lines**, **ditch text labels**, and **railway alignment stations** — into a single output shapefile where every ditch line is enriched with its name and start/end chainage.

---

## Table of Contents

- [Overview](#overview)
- [Requirements](#requirements)
- [Installation](#installation)
  - [Option A — Install from ZIP (recommended)](#option-a--install-from-zip-recommended)
  - [Option B — Manual install](#option-b--manual-install)
- [Input Shapefiles](#input-shapefiles)
- [Using the Plugin](#using-the-plugin)
- [Output Shapefile](#output-shapefile)
- [Chainage Format](#chainage-format)
- [How the Algorithm Works](#how-the-algorithm-works)
- [Troubleshooting](#troubleshooting)
- [File Structure](#file-structure)
- [License](#license)

---

## Overview

Railway and civil engineering projects often export CAD drawings as separate shapefiles — one for the geometry (lines), one for text labels, and one for alignment stationing. This plugin automates the task of joining all three together.

**What it does:**

1. Reads every ditch polyline from the **lines shapefile**.
2. For each ditch, finds the **nearest text label** (ditch name) from the labels shapefile using point-to-polyline distance.
3. Projects the **start and end points** of each ditch onto the railway alignment (defined by the station points) and interpolates the exact chainage values.
4. Writes a new shapefile that contains the original ditch geometry plus three new attribute fields: `NAME`, `STA_START`, and `STA_END`.

---

## Requirements

| Requirement | Minimum version |
|---|---|
| QGIS | 3.0 |
| Operating System | Windows / macOS / Linux |
| Python | 3.6+ (bundled with QGIS) |

No external Python packages are needed — the plugin uses only the QGIS Python API (`qgis.core`, `qgis.gui`, `qgis.PyQt`).

---

## Installation

### Option A — Install from ZIP (recommended)

1. Download or clone this repository and **compress the `DitchesProcessor` folder into a ZIP file** named `DitchesProcessor.zip`.
   - The ZIP must contain the folder itself, so the internal structure is:
     ```
     DitchesProcessor.zip
     └── DitchesProcessor/
         ├── __init__.py
         ├── metadata.txt
         ├── ditch_processor.py
         └── dialog.py
     ```

2. Open QGIS.

3. Go to **Plugins → Manage and Install Plugins…**

4. Click the **Install from ZIP** tab.

5. Browse to `DitchesProcessor.zip` and click **Install Plugin**.

6. Switch to the **Installed** tab and make sure **Ditches Processor** is checked (enabled).

---

### Option B — Manual install

1. Copy the `DitchesProcessor` folder (the entire folder, not just its contents) to your QGIS user plugins directory:

   | OS | Plugins directory |
   |---|---|
   | **Windows** | `C:\Users\<YourUsername>\AppData\Roaming\QGIS\QGIS3\profiles\default\python\plugins\` |
   | **macOS** | `~/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins/` |
   | **Linux** | `~/.local/share/QGIS/QGIS3/profiles/default/python/plugins/` |

   The final path should look like:
   ```
   .../plugins/DitchesProcessor/__init__.py
   .../plugins/DitchesProcessor/metadata.txt
   .../plugins/DitchesProcessor/ditch_processor.py
   .../plugins/DitchesProcessor/dialog.py
   ```

2. Open QGIS (or restart it if it was already open).

3. Go to **Plugins → Manage and Install Plugins…**

4. Click the **Installed** tab.

5. Find **Ditches Processor** in the list and check its checkbox to enable it.

> **Tip:** If the plugin does not appear in the list, click the **Settings** tab in the Plugin Manager and make sure "Show also experimental plugins" is checked. Then refresh and search again.

---

## Input Shapefiles

The plugin requires exactly three input shapefiles.

### 1. Ditch Lines

| Property | Expected value |
|---|---|
| Geometry type | `LineString` or `MultiLineString` |
| Attributes | Any (all are preserved in the output) |

This is the main geometry layer — one feature per ditch.

---

### 2. Ditch Labels (Text Points)

| Property | Expected value |
|---|---|
| Geometry type | `Point` |
| Key attribute | A string field containing the ditch name (e.g. `TEXTSTRING`) |

Each point represents where a ditch label sits in the drawing. The plugin finds the ditch line closest to each label point and assigns that label as the ditch name.

> The plugin auto-detects a field named `TEXTSTRING`. You can change this in the **Text field** dropdown inside the dialog.

---

### 3. Railway Stations (Alignment Points)

| Property | Expected value |
|---|---|
| Geometry type | `Point` |
| Key attribute | A string field containing the chainage value (e.g. `STRING`) |

Each point is a known station along the railway alignment with a chainage label in the format `KM+M` (see [Chainage Format](#chainage-format) below).

> The plugin auto-detects a field named `STRING`. You can change this in the **Chainage field** dropdown.

---

## Using the Plugin

After installation, the plugin is available from the QGIS menu:

**Plugins → Ditches Tools → Ditches Processor**

A dialog window will open:

![Dialog layout](docs/dialog_preview.png)

> *(Screenshot will appear here once you add one to the `docs/` folder.)*

### Step-by-step

**Step 1 — Ditch Lines**
Click the browse button next to **Ditch Lines (.shp)** and navigate to your ditch lines shapefile.

**Step 2 — Ditch Labels**
Click the browse button next to **Ditch Labels (.shp)** and select your text/label shapefile.
The **Text field** dropdown will auto-populate with all fields from that file. The plugin automatically selects `TEXTSTRING` if it exists. Change it if your field has a different name.

**Step 3 — Railway Stations**
Click the browse button next to **Railway Stations (.shp)** and select your station points shapefile.
The **Chainage field** dropdown will auto-populate. The plugin automatically selects `STRING` if it exists. Change it if your field has a different name.

**Step 4 — Output Shapefile**
Click the browse button next to **Output Shapefile (.shp)** and choose where to save the result. Type a new filename — the `.shp` extension is added automatically if omitted.

**Step 5 — Run**
Optionally check **"Add result layer to QGIS canvas"** to have the output loaded automatically when processing finishes.

Click **Run**. A progress bar will track each stage:
- Loading layers
- Reading label points
- Reading and sorting station points
- Processing each ditch line
- Writing and saving the output

A confirmation message appears when complete.

---

## Output Shapefile

The output is a copy of the ditch lines layer with **three new attribute columns** appended:

| Field name | Type | Length | Description |
|---|---|---|---|
| `NAME` | String | 254 | Ditch name assigned from the nearest text label |
| `STA_START` | String | 20 | Chainage at the start vertex of the ditch line |
| `STA_END` | String | 20 | Chainage at the end vertex of the ditch line |

All original fields from the ditch lines shapefile are preserved unchanged.

**Example attribute table:**

| FID | \<original fields…\> | NAME | STA_START | STA_END |
|---|---|---|---|---|
| 1 | … | D-01 | 97+200 | 97+450 |
| 2 | … | D-02 | 98+010 | 98+180 |
| 3 | … | D-03 | 99+320 | 99+500 |

The coordinate reference system (CRS) of the output matches the CRS of the input ditch lines shapefile.

---

## Chainage Format

Station values must be in the standard railway chainage format:

```
KM+M
```

| Example | Meaning |
|---|---|
| `97+200` | 97 km + 200 m = chainage 97,200 m |
| `0+006` | 0 km + 6 m = chainage 6 m |
| `-2+783` | negative chainage (before the start of the alignment) |

The plugin will silently skip any station point whose label cannot be parsed in this format and will warn you if fewer than 2 valid stations are found.

---

## How the Algorithm Works

### Name assignment (ditch label → ditch line)

For each ditch line, the plugin iterates over every label point and computes the **perpendicular distance from the point to the polyline** (segment by segment). The label with the smallest distance is assigned to that ditch line.

This means the label does not need to sit exactly on the line — it just needs to be the closest label to its corresponding ditch.

### Chainage interpolation (start and end stations)

The station points define the geometry of the railway alignment. The plugin:

1. Parses and sorts all station points by their chainage value to form an ordered alignment polyline.
2. For the **first vertex** of each ditch line, finds the closest segment on the alignment and interpolates the exact chainage using linear interpolation along that segment.
3. Repeats for the **last vertex** of the ditch line.
4. Assigns the lower value as `STA_START` and the higher value as `STA_END`.

---

## Troubleshooting

**Plugin does not appear in the Plugin Manager**
- Make sure the folder is named exactly `DitchesProcessor` (case-sensitive on Linux/macOS).
- Confirm that `metadata.txt` and `__init__.py` are inside the folder, not in a subfolder.
- Restart QGIS after copying the files.

**"Layer could not be loaded" error**
- Make sure all sidecar files (`.dbf`, `.shx`, `.prj`) are present alongside the `.shp` file.
- Check that the file path does not contain unsupported special characters.

**"At least 2 valid station points are required" error**
- The chainage field contains values that are not in the `KM+M` format.
- Open the stations shapefile attribute table in QGIS and verify the field values look like `97+200`.
- Use the **Chainage field** dropdown to select the correct field.

**Ditch names look wrong (wrong label assigned)**
- The label points may be very far from the ditch lines, or multiple labels are equidistant.
- Check in QGIS that the label points and the ditch lines are in the same CRS.

**Output file cannot be created**
- Make sure the output folder exists and you have write permissions.
- Close any other application that may have the shapefile open (e.g., another QGIS instance).

---

## File Structure

```
DitchesProcessor/
├── __init__.py            # QGIS plugin entry point
├── metadata.txt           # Plugin metadata (name, version, description)
├── ditch_processor.py     # Plugin class — registers the menu action
├── dialog.py              # Dialog UI and processing logic
└── README.md              # This file
```

---

## License

This plugin is provided as-is for internal use on the AAJ-AAN railway project.
You are free to modify and redistribute it with attribution.

---

*Developed for the AAJ-AAN GIS team.*
