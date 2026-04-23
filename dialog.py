import math
import os

from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QProgressBar, QGroupBox, QFormLayout,
    QMessageBox, QCheckBox,
)
from qgis.PyQt.QtCore import QVariant, Qt
from qgis.gui import QgsFileWidget
from qgis.core import (
    QgsVectorLayer, QgsVectorFileWriter, QgsWkbTypes,
    QgsField, QgsFields, QgsFeature, QgsProject,
)


# ── Geometry helpers ──────────────────────────────────────────────────────────

def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _polyline_dist(px, py, pts):
    """Minimum distance from (px,py) to a polyline defined by QgsPointXY list."""
    if len(pts) == 1:
        return math.hypot(px - pts[0].x(), py - pts[0].y())
    if len(pts) == 0:
        return float('inf')
    best = float('inf')
    for i in range(len(pts) - 1):
        d = _seg_dist(px, py, pts[i].x(), pts[i].y(), pts[i + 1].x(), pts[i + 1].y())
        if d < best:
            best = d
    return best


def _project_seg(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    ls = dx * dx + dy * dy
    if ls == 0:
        return 0.0, math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / ls))
    return t, math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _interpolate_ch(px, py, alignment):
    """alignment: sorted list of (x, y, chainage). Returns interpolated chainage."""
    best_dist = float('inf')
    best_ch = alignment[0][2]
    for i in range(len(alignment) - 1):
        ax, ay, cha = alignment[i]
        bx, by, chb = alignment[i + 1]
        t, dist = _project_seg(px, py, ax, ay, bx, by)
        if dist < best_dist:
            best_dist = dist
            best_ch = cha + t * (chb - cha)
    return best_ch


def _parse_ch(s):
    """'97+200' → 97200.0  |  '-2+783' → -2783.0"""
    s = s.strip()
    idx = s.index('+')
    km = int(s[:idx])
    m = int(s[idx + 1:])
    return float(-(abs(km) * 1000 + m)) if km < 0 else float(km * 1000 + m)


def _fmt_ch(meters):
    """97247 → '97+247'  |  -2450 → '-2+450'"""
    m = round(meters)
    if m < 0:
        a = abs(m)
        return f"-{a // 1000}+{a % 1000:03d}"
    return f"{m // 1000}+{m % 1000:03d}"


def _line_points(feature):
    """Return all QgsPointXY from a line feature (handles multi-part)."""
    geom = feature.geometry()
    if QgsWkbTypes.isMultiType(geom.wkbType()):
        pts = []
        for part in geom.asMultiPolyline():
            pts.extend(part)
        return pts
    return list(geom.asPolyline())


# ── Dialog ────────────────────────────────────────────────────────────────────

class DitchesProcessorDialog(QDialog):

    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.setWindowTitle("Ditches Processor")
        self.setMinimumWidth(580)
        self._build_ui()

    # ── UI construction ───────────────────────────────────────────────────────

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setSpacing(12)

        # ── Input group ───────────────────────────────────────────────────
        grp_in = QGroupBox("Input Shapefiles")
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        form.setSpacing(8)

        # 1. Ditch lines
        self.w_lines = self._make_file_widget("Select ditch lines shapefile…", QgsFileWidget.GetFile)
        form.addRow("Ditch Lines (.shp):", self.w_lines)

        # 2. Ditch labels + text field selector
        self.w_labels = self._make_file_widget("Select ditch labels shapefile…", QgsFileWidget.GetFile)
        self.cb_labels_field = QComboBox()
        self.cb_labels_field.setMinimumWidth(130)
        row2 = QHBoxLayout()
        row2.addWidget(self.w_labels, 3)
        row2.addWidget(QLabel("Text field:"))
        row2.addWidget(self.cb_labels_field, 1)
        form.addRow("Ditch Labels (.shp):", row2)

        # 3. Railway stations + chainage field selector
        self.w_stations = self._make_file_widget("Select railway stations shapefile…", QgsFileWidget.GetFile)
        self.cb_sta_field = QComboBox()
        self.cb_sta_field.setMinimumWidth(130)
        row3 = QHBoxLayout()
        row3.addWidget(self.w_stations, 3)
        row3.addWidget(QLabel("Chainage field:"))
        row3.addWidget(self.cb_sta_field, 1)
        form.addRow("Railway Stations (.shp):", row3)

        grp_in.setLayout(form)
        root.addWidget(grp_in)

        # ── Output group ──────────────────────────────────────────────────
        grp_out = QGroupBox("Output")
        form_out = QFormLayout()
        form_out.setLabelAlignment(Qt.AlignRight)

        self.w_output = self._make_file_widget("Save output shapefile…", QgsFileWidget.SaveFile)
        form_out.addRow("Output Shapefile (.shp):", self.w_output)

        self.chk_load = QCheckBox("Add result layer to QGIS canvas")
        self.chk_load.setChecked(True)
        form_out.addRow("", self.chk_load)

        grp_out.setLayout(form_out)
        root.addWidget(grp_out)

        # ── Progress / status ─────────────────────────────────────────────
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        root.addWidget(self.progress)

        self.lbl_status = QLabel("")
        self.lbl_status.setWordWrap(True)
        root.addWidget(self.lbl_status)

        # ── Buttons ───────────────────────────────────────────────────────
        btn_row = QHBoxLayout()
        self.btn_run = QPushButton("Run")
        self.btn_run.setDefault(True)
        self.btn_run.setMinimumWidth(90)
        btn_close = QPushButton("Close")
        btn_close.setMinimumWidth(90)
        btn_row.addStretch()
        btn_row.addWidget(self.btn_run)
        btn_row.addWidget(btn_close)
        root.addLayout(btn_row)

        # ── Signals ───────────────────────────────────────────────────────
        self.w_labels.fileChanged.connect(
            lambda p: self._populate_fields(p, self.cb_labels_field, "TEXTSTRING"))
        self.w_stations.fileChanged.connect(
            lambda p: self._populate_fields(p, self.cb_sta_field, "STRING"))
        self.btn_run.clicked.connect(self._run)
        btn_close.clicked.connect(self.close)

    @staticmethod
    def _make_file_widget(placeholder, mode):
        w = QgsFileWidget()
        w.setFilter("Shapefiles (*.shp)")
        w.setStorageMode(mode)
        try:
            w.setPlaceholderText(placeholder)
        except AttributeError:
            pass
        return w

    def _populate_fields(self, path, combo, preferred):
        """Load field names from a shapefile into combo; auto-select preferred."""
        combo.clear()
        if not path or not os.path.isfile(path):
            return
        lyr = QgsVectorLayer(path, "_tmp_fields", "ogr")
        if not lyr.isValid():
            return
        for field in lyr.fields():
            combo.addItem(field.name())
        idx = combo.findText(preferred, Qt.MatchFixedString)
        if idx >= 0:
            combo.setCurrentIndex(idx)

    # ── Run handler ───────────────────────────────────────────────────────────

    def _run(self):
        lines_path  = self.w_lines.filePath()
        labels_path = self.w_labels.filePath()
        sta_path    = self.w_stations.filePath()
        output_path = self.w_output.filePath()
        lbl_field   = self.cb_labels_field.currentText()
        sta_field   = self.cb_sta_field.currentText()

        errors = []
        if not lines_path:  errors.append("• Ditch Lines shapefile is required.")
        if not labels_path: errors.append("• Ditch Labels shapefile is required.")
        if not sta_path:    errors.append("• Railway Stations shapefile is required.")
        if not output_path: errors.append("• Output path is required.")
        if not lbl_field:   errors.append("• Select a text field for ditch labels.")
        if not sta_field:   errors.append("• Select a chainage field for stations.")
        if errors:
            QMessageBox.warning(self, "Missing inputs", "\n".join(errors))
            return

        if not output_path.lower().endswith(".shp"):
            output_path += ".shp"

        self.btn_run.setEnabled(False)
        self.progress.setValue(0)
        self.progress.setVisible(True)
        self.lbl_status.setText("Loading layers…")

        try:
            n = self._process(lines_path, labels_path, sta_path,
                              lbl_field, sta_field, output_path)
            QMessageBox.information(
                self, "Done",
                f"Processing complete.\n\n"
                f"Output: {output_path}\n"
                f"{n} ditch line(s) processed."
            )
        except Exception as exc:
            QMessageBox.critical(self, "Error", str(exc))
            self.lbl_status.setText(f"Failed: {exc}")
        finally:
            self.btn_run.setEnabled(True)
            self.progress.setVisible(False)

    # ── Core processing ───────────────────────────────────────────────────────

    def _process(self, lines_path, labels_path, sta_path,
                 lbl_field, sta_field, output_path):

        def status(msg, pct):
            self.lbl_status.setText(msg)
            self.progress.setValue(pct)
            # Force UI repaint so progress is visible during processing
            from qgis.PyQt.QtWidgets import QApplication
            QApplication.processEvents()

        # ── Load layers ───────────────────────────────────────────────────
        lyr_lines   = QgsVectorLayer(lines_path,   "lines",    "ogr")
        lyr_labels  = QgsVectorLayer(labels_path,  "labels",   "ogr")
        lyr_sta     = QgsVectorLayer(sta_path,     "stations", "ogr")

        for label, lyr in [("Lines", lyr_lines), ("Labels", lyr_labels), ("Stations", lyr_sta)]:
            if not lyr.isValid():
                raise Exception(f"{label} layer could not be loaded.\n{lyr.error().message()}")

        status("Layers loaded. Reading label points…", 10)

        # ── Read text label points ────────────────────────────────────────
        fi_lbl = lyr_labels.fields().indexOf(lbl_field)
        if fi_lbl < 0:
            raise Exception(f"Field '{lbl_field}' not found in labels shapefile.")

        text_pts = []
        for feat in lyr_labels.getFeatures():
            geom = feat.geometry()
            if geom.isNull():
                continue
            pt = geom.asPoint()
            val = feat.attribute(fi_lbl)
            text_pts.append((pt.x(), pt.y(), str(val or "").strip()))

        if not text_pts:
            raise Exception("No features found in the ditch labels shapefile.")

        status(f"Loaded {len(text_pts)} label point(s). Reading station points…", 22)

        # ── Read station points and build alignment ────────────────────────
        fi_sta = lyr_sta.fields().indexOf(sta_field)
        if fi_sta < 0:
            raise Exception(f"Field '{sta_field}' not found in stations shapefile.")

        raw_sta = []
        skipped = 0
        for feat in lyr_sta.getFeatures():
            geom = feat.geometry()
            if geom.isNull():
                continue
            pt = geom.asPoint()
            val = str(feat.attribute(fi_sta) or "").strip()
            try:
                ch = _parse_ch(val)
                raw_sta.append((pt.x(), pt.y(), ch))
            except Exception:
                skipped += 1

        if len(raw_sta) < 2:
            raise Exception(
                f"At least 2 valid station points are required "
                f"(found {len(raw_sta)}, skipped {skipped} unparseable).\n"
                f"Station values must be in the format  KM+M  e.g. '97+200' or '-2+783'."
            )

        raw_sta.sort(key=lambda r: r[2])
        alignment = raw_sta

        status(
            f"Loaded {len(alignment)} station point(s)  "
            f"({_fmt_ch(alignment[0][2])} → {_fmt_ch(alignment[-1][2])}).  "
            f"Building output…",
            38
        )

        # ── Build output schema ───────────────────────────────────────────
        out_fields = QgsFields()
        for f in lyr_lines.fields():
            out_fields.append(f)
        out_fields.append(QgsField("NAME",      QVariant.String, "String", 254))
        out_fields.append(QgsField("STA_START", QVariant.String, "String",  20))
        out_fields.append(QgsField("STA_END",   QVariant.String, "String",  20))

        writer = QgsVectorFileWriter(
            output_path,
            "UTF-8",
            out_fields,
            QgsWkbTypes.LineString,
            lyr_lines.crs(),
            "ESRI Shapefile",
        )
        if writer.hasError() != QgsVectorFileWriter.NoError:
            raise Exception(f"Cannot create output file:\n{writer.errorMessage()}")

        # ── Process each ditch line ───────────────────────────────────────
        total = lyr_lines.featureCount()
        count = 0

        for feat in lyr_lines.getFeatures():
            pts = _line_points(feat)
            if not pts:
                continue

            # Find closest label
            best_name = ""
            best_dist = float('inf')
            for tx, ty, tname in text_pts:
                d = _polyline_dist(tx, ty, pts)
                if d < best_dist:
                    best_dist = d
                    best_name = tname

            # Interpolate start/end chainages
            ch1 = _interpolate_ch(pts[0].x(),  pts[0].y(),  alignment)
            ch2 = _interpolate_ch(pts[-1].x(), pts[-1].y(), alignment)
            lo, hi = (ch1, ch2) if ch1 <= ch2 else (ch2, ch1)

            out_feat = QgsFeature(out_fields)
            out_feat.setGeometry(feat.geometry())
            for j, f in enumerate(lyr_lines.fields()):
                out_feat.setAttribute(f.name(), feat.attribute(j))
            out_feat.setAttribute("NAME",      best_name)
            out_feat.setAttribute("STA_START", _fmt_ch(lo))
            out_feat.setAttribute("STA_END",   _fmt_ch(hi))
            writer.addFeature(out_feat)

            count += 1
            if total > 0:
                pct = 38 + int(57 * count / total)
                status(f"Processing ditch {count} of {total}…", pct)

        del writer  # flush + close

        status(f"Saved {count} feature(s) to {output_path}", 98)

        # ── Optionally load result ────────────────────────────────────────
        if self.chk_load.isChecked():
            layer_name = os.path.splitext(os.path.basename(output_path))[0]
            out_lyr = QgsVectorLayer(output_path, layer_name, "ogr")
            if out_lyr.isValid():
                QgsProject.instance().addMapLayer(out_lyr)

        self.progress.setValue(100)
        return count
