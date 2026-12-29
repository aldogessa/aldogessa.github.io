# -*- coding: utf-8 -*-
"""
AGis Catasto Finder – Dock principale
Autore: Aldo Gessa (AGis)

Versione consolidata:
- Logging avanzato
- Commenti tecnici completi
- WFS centralizzata
- Ricerca XML+WFS ottimizzata
- Click su mappa con provider WFS nativo
"""

import os, math, csv, re, time

from PyQt5 import QtWidgets, QtCore, QtGui
from PyQt5.QtCore import QVariant
from PyQt5.QtGui import QCursor, QFont, QColor

from qgis.core import (
    QgsVectorLayer,
    QgsFeature,
    QgsGeometry,
    QgsField,
    QgsProject,
    QgsRectangle,
    QgsFeatureRequest,
    QgsSymbol,
    QgsSimpleFillSymbolLayer,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsDistanceArea,
    QgsTextFormat,
    QgsTextBufferSettings,
    QgsPalLayerSettings,
    QgsVectorLayerSimpleLabeling
)

from qgis.gui import QgsMapTool
from qgis.utils import iface


# ============================================================
# ENDPOINT WFS AGENZIA ENTRATE
# ============================================================
WFS_URL = "https://wfs.cartografia.agenziaentrate.gov.it/inspire/wfs/owfs01.php"


# ============================================================
# MAPPATURA REGIONI → FILE INDICE
# ============================================================
REGION_INDEX_MAP = {
    "ABRUZZO": "indici/abruzzo.csv",
    "BASILICATA": "indici/basilicata.csv",
    "CALABRIA": "indici/calabria.csv",
    "CAMPANIA": "indici/campania.csv",
    "EMILIA ROMAGNA": "indici/emiliaromagna.csv",
    "FRIULI VENEZIA GIULIA": "indici/friuliveneziagiulia.csv",
    "LAZIO": "indici/lazio.csv",
    "LIGURIA": "indici/liguria.csv",
    "LOMBARDIA": "indici/lombardia.csv",
    "MARCHE": "indici/marche.csv",
    "MOLISE": "indici/molise.csv",
    "PIEMONTE": "indici/piemonte.csv",
    "PUGLIA": "indici/puglia.csv",
    "SARDEGNA": "indici/sardegna.csv",
    "SICILIA": "indici/sicilia.csv",
    "TOSCANA": "indici/toscana.csv",
    "UMBRIA": "indici/umbria.csv",
    "VALLE D'AOSTA": "indici/valledaosta.csv",
    "VENETO": "indici/veneto.csv"
}


# ============================================================
# SUDDIVISIONE BBOX (tiling adattivo foglio)
# ============================================================
def stima_area_km2_from_bbox(lat_min, lon_min, lat_max, lon_max):
    delta_lat = lat_max - lat_min
    delta_lon = lon_max - lon_min
    lat_media = (lat_min + lat_max) / 2.0
    km_per_lat = 111.0
    km_per_lon = 111.0 * math.cos(math.radians(lat_media))
    return (delta_lat * km_per_lat) * (delta_lon * km_per_lon)


def subdivide_bbox_adaptive(bbox_str, max_km2, append_log_fn):
    """
    Suddivisione adattiva dei BBOX per:
    - superficie massima;
    - normalizzazione del rapporto larghezza/altezza.

    Il rapporto viene calcolato sulle dimensioni chilometriche
    stimate direttamente dalle coordinate geografiche.

    Soglie iniziali:
        rapporto minimo = 0.65
        rapporto massimo = 1.54

    I BBOX vengono suddivisi ricorsivamente lungo il lato
    fisicamente maggiore, mantenendo una piccola sovrapposizione.
    """

    parts = bbox_str.split(",")

    lat_min = float(parts[0])
    lon_min = float(parts[1])
    lat_max = float(parts[2])
    lon_max = float(parts[3])
    crs = parts[4]

    # ------------------------------------------------------------
    # PARAMETRI
    # ------------------------------------------------------------
    RAPPORTO_MIN = 0.65
    RAPPORTO_MAX = 1.54

    BUFFER = 0.00005
    MAX_DEPTH = 20

    tiles = []

    area_totale = stima_area_km2_from_bbox(
        lat_min, lon_min, lat_max, lon_max
    )

    append_log_fn(
        f"[TILING] Area totale foglio: ~{area_totale:.3f} km²"
    )

    # ------------------------------------------------------------
    # SUDDIVISIONE RICORSIVA
    # ------------------------------------------------------------
    def process_bbox(
        t_lat_min,
        t_lon_min,
        t_lat_max,
        t_lon_max,
        depth=0
    ):

        delta_lat = t_lat_max - t_lat_min
        delta_lon = t_lon_max - t_lon_min

        lat_media = (t_lat_min + t_lat_max) / 2.0

        altezza_km = delta_lat * 111.0

        larghezza_km = (
            delta_lon
            * 111.0
            * math.cos(math.radians(lat_media))
        )

        area_km2 = larghezza_km * altezza_km

        if altezza_km <= 0 or larghezza_km <= 0:
            append_log_fn(
                "[TILING] ⚠️ BBOX non valido: salto suddivisione."
            )
            return

        rapporto = larghezza_km / altezza_km

        # --------------------------------------------------------
        # CONTROLLO CRITERI
        # --------------------------------------------------------
        troppo_stretto = rapporto < RAPPORTO_MIN
        troppo_largo = rapporto > RAPPORTO_MAX
        area_eccessiva = area_km2 > max_km2

        necessita_divisione = (
            troppo_stretto
            or troppo_largo
            or area_eccessiva
        )

        # Limite di sicurezza contro suddivisioni infinite.
        if not necessita_divisione or depth >= MAX_DEPTH:

            tiles.append(
                f"{t_lat_min - BUFFER:.10f},"
                f"{t_lon_min - BUFFER:.9f},"
                f"{t_lat_max + BUFFER:.8f},"
                f"{t_lon_max + BUFFER:.7f},"
                f"{crs}"
            )

            if depth >= MAX_DEPTH and necessita_divisione:
                append_log_fn(
                    "[TILING] ⚠️ Raggiunta profondità massima."
                )

            return

        # --------------------------------------------------------
        # SCELTA DIREZIONE DI DIVISIONE
        # --------------------------------------------------------
        if troppo_stretto:
            # Rettangolo troppo alto:
            # dividiamo Nord-Sud.
            divide_lat = True

        elif troppo_largo:
            # Rettangolo troppo largo:
            # dividiamo Est-Ovest.
            divide_lat = False

        else:
            # Superficie eccessiva:
            # dividiamo lungo il lato fisicamente maggiore.
            divide_lat = altezza_km >= larghezza_km

        # --------------------------------------------------------
        # DIVISIONE A META'
        # --------------------------------------------------------
        if divide_lat:

            lat_mid = (t_lat_min + t_lat_max) / 2.0

            process_bbox(
                t_lat_min,
                t_lon_min,
                lat_mid,
                t_lon_max,
                depth + 1
            )

            process_bbox(
                lat_mid,
                t_lon_min,
                t_lat_max,
                t_lon_max,
                depth + 1
            )

        else:

            lon_mid = (t_lon_min + t_lon_max) / 2.0

            process_bbox(
                t_lat_min,
                t_lon_min,
                t_lat_max,
                lon_mid,
                depth + 1
            )

            process_bbox(
                t_lat_min,
                lon_mid,
                t_lat_max,
                t_lon_max,
                depth + 1
            )

    # ------------------------------------------------------------
    # AVVIO ELABORAZIONE
    # ------------------------------------------------------------
    process_bbox(
        lat_min,
        lon_min,
        lat_max,
        lon_max
    )

    append_log_fn(
        f"[TILING] Tile generati dopo normalizzazione: {len(tiles)}"
    )

    return tiles


# ============================================================
# MOTORE
# ============================================================
class CatastoEngine:
    def __init__(self, fogli, max_km2):
        self.index = fogli
        self.max_km2 = max_km2
        self.dock = None

    def find_rows(self, comune, sez, fg, all_, sv):
        return [
            r for r in self.index
            if r["comune"].upper() == comune
            and r["sez"].upper() == sez
            and r["fg"] == fg
            and r["all"] == all_
            and r["sv"] == sv
        ]

    def subdivide_bbox(self, bbox):
        return subdivide_bbox_adaptive(
            bbox,
            max_km2=self.max_km2,
            append_log_fn=self.dock.append_log
        )


# ============================================================
# MAPTOOL CLICK
# ============================================================
class CatastoClickTool(QgsMapTool):
    def __init__(self, iface, callback):
        super().__init__(iface.mapCanvas())
        self.iface = iface
        self.callback = callback
        self.setCursor(QCursor(QtCore.Qt.CrossCursor))

    def canvasReleaseEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            point = self.toMapCoordinates(event.pos())
            self.callback(point)


# ============================================================
# DOCKWIDGET
# ============================================================
class CatastoFinderDock(QtWidgets.QDockWidget):
    def __init__(self, plugin_dir):
        super().__init__("AGis Catasto Finder 6.0")

        self.plugin_dir = plugin_dir
        self.index = []
        self.engine = None
        self.click_tool = None
        self.busy_window = None
        self.pending_gml_files = []

        # ============================================================
        # AVVIO: gestione sessione precedente (layer + gruppo)
        # ============================================================
        layer = self.get_memory_layer()
        group = self.get_group()

        if layer or group:
            msg = QtWidgets.QMessageBox(iface.mainWindow())
            msg.setIcon(QtWidgets.QMessageBox.Warning)
            msg.setWindowTitle("Particelle già presenti")
            msg.setText(
                "Sono presenti particelle scaricate da una precedente sessione.\n\n"
                "Vuoi eliminarle e avviare una nuova sessione,\n"
                "oppure preferisci salvare prima di procedere?"
            )

            msg.setStandardButtons(
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No
            )

            yes_btn = msg.button(QtWidgets.QMessageBox.Yes)
            no_btn = msg.button(QtWidgets.QMessageBox.No)

            yes_btn.setText("Elimina e continua")
            no_btn.setText("Annulla (salvo prima)")

            reply = msg.exec_()

            if reply == QtWidgets.QMessageBox.No:
                self.close()
                self.deleteLater()
                return

            self.deactivate_map_tool()

            if layer:
                QgsProject.instance().removeMapLayer(layer.id())
            if group:
                root = QgsProject.instance().layerTreeRoot()
                root.removeChildNode(group)

        QtCore.QSettings().setValue("AGisCatastoFinder/skip_editing_warning", False)

        existing_layer = self.get_memory_layer()
        if existing_layer:
            if not self.validate_memory_layer_structure(existing_layer):
                QgsProject.instance().removeMapLayer(existing_layer.id())
                existing_layer = None

        self.setAllowedAreas(QtCore.Qt.LeftDockWidgetArea | QtCore.Qt.RightDockWidgetArea)
        self.setMinimumWidth(420)

        main_widget = QtWidgets.QWidget()
        main_layout = QtWidgets.QVBoxLayout(main_widget)

        # ============================================================
        # INTESTAZIONE AGIS
        # ============================================================
        header_widget = QtWidgets.QWidget()
        header_widget.setStyleSheet("""
            QWidget {
                background-color: white;
            }
        """)

        header_layout = QtWidgets.QHBoxLayout(header_widget)
        header_layout.setContentsMargins(8, 4, 8, 4)

        logo_label = QtWidgets.QLabel()
        logo_path = os.path.join(plugin_dir, "LogoAgisModulo.png")

        if os.path.exists(logo_path):
            logo_pix = QtGui.QPixmap(logo_path)
            logo_label.setPixmap(
                logo_pix.scaled(
                    180, 65,
                    QtCore.Qt.KeepAspectRatio,
                    QtCore.Qt.SmoothTransformation
                )
            )

        logo_label.setAlignment(
            QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter
        )

        header_layout.addWidget(logo_label)
        header_layout.addStretch()

        main_layout.addWidget(header_widget)

        # ============================================================
        # PARAMETRI CATASTALI + REGIONE
        # ============================================================
        box_params = QtWidgets.QGroupBox("Parametri catastali")
        form = QtWidgets.QFormLayout(box_params)

        self.cmb_regione = QtWidgets.QComboBox()
        self.cmb_regione.setEditable(True)
        self.cmb_regione.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
        self.cmb_regione.lineEdit().setPlaceholderText("Digita regione...")

        regioni_ordinate = sorted(list(REGION_INDEX_MAP.keys()))
        self.cmb_regione.addItems(regioni_ordinate)

        completer_reg = QtWidgets.QCompleter(regioni_ordinate)
        completer_reg.setCaseSensitivity(QtCore.Qt.CaseInsensitive)
        completer_reg.setFilterMode(QtCore.Qt.MatchContains)
        completer_reg.setCompletionMode(QtWidgets.QCompleter.PopupCompletion)
        self.cmb_regione.setCompleter(completer_reg)

        self.cmb_regione.setCurrentIndex(-1)
        self.cmb_regione.activated[str].connect(self.load_regional_index)

        self.cmb_comune = QtWidgets.QComboBox()
        self.cmb_comune.setEditable(True)
        self.cmb_comune.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
        self.cmb_comune.lineEdit().setPlaceholderText("Digita comune...")

        completer_com = QtWidgets.QCompleter([])
        completer_com.setCaseSensitivity(QtCore.Qt.CaseInsensitive)
        completer_com.setFilterMode(QtCore.Qt.MatchContains)
        completer_com.setCompletionMode(QtWidgets.QCompleter.PopupCompletion)
        self.cmb_comune.setCompleter(completer_com)

        self.cmb_comune.activated[str].connect(self.update_sez)

        self.cmb_sez = self.make_combo([])
        self.cmb_fg = self.make_combo([])
        self.cmb_all = self.make_combo([])
        self.cmb_sv = self.make_combo([])
        self.inp_mappale = QtWidgets.QLineEdit()

        form.addRow("Regione:", self.cmb_regione)
        form.addRow("Comune:", self.cmb_comune)
        form.addRow("Sezione:", self.cmb_sez)
        form.addRow("Foglio:", self.cmb_fg)
        form.addRow("Allegato:", self.cmb_all)
        form.addRow("SV:", self.cmb_sv)

        self.btn_zoom_foglio = QtWidgets.QPushButton("Zoom al foglio")
        self.btn_zoom_foglio.setEnabled(False)
        self.btn_zoom_foglio.clicked.connect(self.zoom_to_foglio)
        form.addRow("", self.btn_zoom_foglio)

        form.addRow("Mappale:", self.inp_mappale)

        self.cmb_comune.currentTextChanged.connect(self.update_sez)
        self.cmb_sez.currentTextChanged.connect(self.update_fg)
        self.cmb_fg.currentTextChanged.connect(self.update_all)
        self.cmb_all.currentTextChanged.connect(self.update_sv)

        self.cmb_fg.currentTextChanged.connect(self.update_zoom_button)
        self.cmb_all.currentTextChanged.connect(self.update_zoom_button)
        self.cmb_sv.currentTextChanged.connect(self.update_zoom_button)

        main_layout.addWidget(box_params)

        # ============================================================
        # PULSANTI PRINCIPALI
        # ============================================================
        btn_layout = QtWidgets.QHBoxLayout()

        self.btn_search = QtWidgets.QPushButton("Ricerca WFS")
        self.btn_search.clicked.connect(self.run_query)

        self.btn_click = QtWidgets.QPushButton("Click su mappa")
        self.btn_click.setCheckable(True)
        self.btn_click.clicked.connect(self.toggle_click_mode)

        btn_layout.addWidget(self.btn_search)
        btn_layout.addWidget(self.btn_click)

        main_layout.addLayout(btn_layout)

        # ============================================================
        # AUTO‑ZOOM
        # ============================================================
        auto_zoom_layout = QtWidgets.QHBoxLayout()

        self.btn_auto_zoom = QtWidgets.QPushButton("Auto‑zoom")
        self.btn_auto_zoom.setCheckable(True)
        self.btn_auto_zoom.setChecked(True)

        auto_zoom_layout.addWidget(self.btn_auto_zoom)
        main_layout.addLayout(auto_zoom_layout)

        # ============================================================
        # RISULTATI + STATO + LOG
        # ============================================================
        splitter = QtWidgets.QSplitter(QtCore.Qt.Vertical)

        self.lst_results = QtWidgets.QListWidget()
        font = QFont("Consolas", 10)
        font.setBold(True)
        self.lst_results.setFont(font)
        self.lst_results.setStyleSheet("QListWidget { color: #009933; }")
        self.lst_results.setMaximumHeight(120)

        results_group = QtWidgets.QGroupBox("Risultati ricerca")
        results_layout = QtWidgets.QVBoxLayout()
        results_layout.addWidget(self.lst_results)
        results_group.setLayout(results_layout)
        splitter.addWidget(results_group)

        status_widget = QtWidgets.QWidget()
        status_layout = QtWidgets.QHBoxLayout(status_widget)
        status_layout.setContentsMargins(4, 2, 4, 2)

        self.status_icon = QtWidgets.QLabel()
        self.status_text = QtWidgets.QLabel("Pronto")

        pix_ready = QtGui.QPixmap(14, 14)
        pix_ready.fill(QtGui.QColor("lightgray"))
        self.status_icon.setPixmap(pix_ready)

        status_layout.addWidget(self.status_icon)
        status_layout.addWidget(self.status_text)
        status_layout.addStretch()
        splitter.addWidget(status_widget)

        self.log_box = QtWidgets.QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumHeight(300)

        log_group = QtWidgets.QGroupBox("Log operazioni")
        log_layout = QtWidgets.QVBoxLayout()
        log_layout.addWidget(self.log_box)
        log_group.setLayout(log_layout)
        splitter.addWidget(log_group)

        splitter.setSizes([150, 40, 300])
        main_layout.addWidget(splitter)

        # ============================================================
        # FOOTER
        # ============================================================
        footer = QtWidgets.QHBoxLayout()

        icon_label = QtWidgets.QLabel()
        icon_path = os.path.join(plugin_dir, "icon.png")
        pix = QtGui.QPixmap(icon_path).scaled(32, 32, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
        icon_label.setPixmap(pix)
        footer.addWidget(icon_label)

        label_firma = QtWidgets.QLabel("Sviluppato da AGis – Aldo Gessa")
        label_firma.setStyleSheet("font-size: 11px;")
        footer.addWidget(label_firma)
        footer.addStretch()

        info_btn = QtWidgets.QPushButton()
        info_btn.setFixedSize(32, 32)
        info_btn.setIconSize(QtCore.QSize(28, 28))

        icon_pix = QtGui.QPixmap(24, 24)
        icon_pix.fill(QtGui.QColor("blue"))
        painter = QtGui.QPainter(icon_pix)
        painter.setPen(QtGui.QPen(QtGui.QColor("white"), 2))
        painter.drawText(icon_pix.rect(), QtCore.Qt.AlignCenter, "i")
        painter.end()

        info_btn.setIcon(QtGui.QIcon(icon_pix))
        info_btn.clicked.connect(lambda: QtGui.QDesktopServices.openUrl(QtCore.QUrl("https://youtu.be/7K_DAVfMphg")))

        footer.addWidget(info_btn)

        main_layout.addLayout(footer)

        self.setWidget(main_widget)

        self.btn_search.setEnabled(False)
        self.btn_click.setEnabled(False)
        self.cmb_comune.setEnabled(False)
        self.cmb_sez.setEnabled(False)
        self.cmb_fg.setEnabled(False)
        self.cmb_all.setEnabled(False)
        self.cmb_sv.setEnabled(False)

    # ============================================================
    # PATCH: DISATTIVAZIONE AUTOMATICA MAPTOOL
    # ============================================================
    def deactivate_map_tool(self):
        """Disattiva il map tool se attivo (sicurezza all’avvio/chiusura)."""
        try:
            if self.click_tool is not None:
                iface.mapCanvas().unsetMapTool(self.click_tool)
                self.click_tool = None
                self.btn_click.setChecked(False)
                self.append_log("🖱️ Modalità click disattivata automaticamente")
        except Exception as e:
            print(f"Errore disattivazione map tool: {e}")

    def closeEvent(self, event):
        """Disattiva MapTool quando il dock viene chiuso."""
        self.deactivate_map_tool()
        super().closeEvent(event)

    # ============================================================
    # UTILITY LOGGING
    # ============================================================
    def make_combo(self, items):
        combo = QtWidgets.QComboBox()
        combo.setEditable(True)
        combo.addItems(items)
        combo.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
        combo.completer().setFilterMode(QtCore.Qt.MatchContains)
        combo.completer().setCompletionMode(QtWidgets.QCompleter.PopupCompletion)
        return combo

    def append_log(self, msg):
        """Log testuale semplice, con auto-scroll."""
        self.log_box.appendPlainText(msg)
        sb = self.log_box.verticalScrollBar()
        sb.setValue(sb.maximum())
        QtWidgets.QApplication.processEvents()

    def append_error(self, msg):
        """Log errori in rosso, evidenziati."""
        self.log_box.appendHtml(f"<span style='color:red; font-weight:bold;'>{msg}</span>")
        sb = self.log_box.verticalScrollBar()
        sb.setValue(sb.maximum())
        QtWidgets.QApplication.processEvents()

    # ============================================================
    # STATO (Pulse)
    # ============================================================
    def set_status(self, mode):
        pix = QtGui.QPixmap(14, 14)

        if mode == "ready":
            pix.fill(QtGui.QColor("lightgray"))
            self.status_icon.setGraphicsEffect(None)
            self.status_icon.setPixmap(pix)
            self.status_text.setText("Pronto")
            self.hide_busy_window()

        elif mode == "running":
            pix.fill(QtGui.QColor("dodgerblue"))
            effect = QtWidgets.QGraphicsColorizeEffect()
            effect.setColor(QtGui.QColor(80, 160, 255))
            self.status_icon.setGraphicsEffect(effect)
            self.status_icon.setPixmap(pix)
            self.status_text.setText("⏳ Elaborazione in corso…")

        elif mode == "done":
            pix.fill(QtGui.QColor("green"))
            self.status_icon.setGraphicsEffect(None)
            self.status_icon.setPixmap(pix)
            self.status_text.setText("✔ Elaborazione terminata")
            self.hide_busy_window()

        elif mode == "cancelled":
            pix.fill(QtGui.QColor("red"))
            self.status_icon.setGraphicsEffect(None)
            self.status_icon.setPixmap(pix)
            self.status_text.setText("⛔ Operazione annullata")
            self.hide_busy_window()

        QtWidgets.QApplication.processEvents()

    # ============================================================
    # ZOOM AL FOGLIO
    # ============================================================
    def update_zoom_button(self):
        self.btn_zoom_foglio.setEnabled(bool(self.cmb_fg.currentText()))

    def zoom_to_foglio(self):
        foglio = self.cmb_fg.currentText()

        if not foglio or not self.cmb_all.currentText() or not self.cmb_sv.currentText():
            self.append_error("❌ Seleziona Foglio, Allegato e SV prima di zoomare.")
            self.show_error_popup("Per zoomare devi selezionare Foglio, Allegato e SV.")
            self.set_status("cancelled")
            return

        comune = self.cmb_comune.currentText().upper()
        sez = self.cmb_sez.currentText().upper()

        rows = [
            r for r in self.index
            if r["comune"].upper() == comune
            and r["sez"].upper() == sez
            and r["fg"] == foglio
            and r["all"] == self.cmb_all.currentText()
            and r["sv"] == self.cmb_sv.currentText()
        ]

        if not rows:
            self.append_error("❌ Foglio non trovato nel CSV.")
            self.show_error_popup("Foglio non presente nell’indice CSV.")
            self.set_status("cancelled")
            return

        bbox = rows[0]["bbox_wfs"]
        parts = bbox.split(",")

        lat_min = float(parts[0])
        lon_min = float(parts[1])
        lat_max = float(parts[2])
        lon_max = float(parts[3])

        dx = lon_max - lon_min
        dy = lat_max - lat_min

        pad_x = dx * 0.05
        pad_y = dy * 0.05

        lon_min -= pad_x
        lon_max += pad_x
        lat_min -= pad_y
        lat_max += pad_y

        rect_6706 = QgsRectangle(lon_min, lat_min, lon_max, lat_max)

        crs_project = QgsProject.instance().crs()
        crs_6706 = QgsCoordinateReferenceSystem("EPSG:6706")
        transform = QgsCoordinateTransform(crs_6706, crs_project, QgsProject.instance())

        p1 = transform.transform(rect_6706.xMinimum(), rect_6706.yMinimum())
        p2 = transform.transform(rect_6706.xMaximum(), rect_6706.yMaximum())

        rect_project = QgsRectangle(p1, p2)

        iface.mapCanvas().setExtent(rect_project)
        iface.mapCanvas().refresh()

        self.append_log(f"🔍 Zoom al foglio {foglio} completato.")
        self.set_status("done")

    # ============================================================
    # FILTRI DINAMICI
    # ============================================================
    def update_sez(self):
        comune = self.cmb_comune.currentText().upper()
        if comune.startswith("--") or not self.index:
            self.cmb_sez.clear()
            self.cmb_fg.clear()
            self.cmb_all.clear()
            self.cmb_sv.clear()
            return

        sezioni = sorted({r["sez"] for r in self.index if r["comune"].upper() == comune})
        self.cmb_sez.blockSignals(True)
        self.cmb_sez.clear()
        self.cmb_sez.addItems(sezioni)
        self.cmb_sez.blockSignals(False)

        if sezioni:
            self.cmb_sez.setCurrentIndex(0)
            self.update_fg()

    def update_fg(self):
        if not self.index:
            self.cmb_fg.clear()
            self.cmb_all.clear()
            self.cmb_sv.clear()
            return

        comune = self.cmb_comune.currentText().upper()
        sez = self.cmb_sez.currentText().upper()
        fogli = sorted({
            r["fg"] for r in self.index
            if r["comune"].upper() == comune and r["sez"].upper() == sez
        })

        self.cmb_fg.blockSignals(True)
        self.cmb_fg.clear()
        self.cmb_fg.addItems(fogli)
        self.cmb_fg.blockSignals(False)

        if fogli:
            self.cmb_fg.setCurrentIndex(0)
            self.update_all()

    def update_all(self):
        if not self.index:
            self.cmb_all.clear()
            self.cmb_sv.clear()
            return

        comune = self.cmb_comune.currentText().upper()
        sez = self.cmb_sez.currentText().upper()
        fg = self.cmb_fg.currentText()
        all_list = sorted({
            r["all"] for r in self.index
            if r["comune"].upper() == comune
            and r["sez"].upper() == sez
            and r["fg"] == fg
        })

        self.cmb_all.blockSignals(True)
        self.cmb_all.clear()
        self.cmb_all.addItems(all_list)
        self.cmb_all.blockSignals(False)

        if all_list:
            self.cmb_all.setCurrentIndex(0)
            self.update_sv()

    def update_sv(self):
        if not self.index:
            self.cmb_sv.clear()
            return

        comune = self.cmb_comune.currentText().upper()
        sez = self.cmb_sez.currentText().upper()
        fg = self.cmb_fg.currentText()
        all_ = self.cmb_all.currentText()
        sv_list = sorted({
            r["sv"] for r in self.index
            if r["comune"].upper() == comune
            and r["sez"].upper() == sez
            and r["fg"] == fg
            and r["all"] == all_
        })

        self.cmb_sv.blockSignals(True)
        self.cmb_sv.clear()
        self.cmb_sv.addItems(sv_list)
        self.cmb_sv.blockSignals(False)

        if sv_list:
            self.cmb_sv.setCurrentIndex(0)

        QtWidgets.QApplication.processEvents()
    # ============================================================
    # CARICAMENTO INDICE REGIONALE
    # ============================================================
    def load_regional_index(self, regione):
        regione = regione.strip()
        if not regione or regione.startswith("--"):
            self.index = []
            self.engine = None
            self.cmb_comune.clear()
            self.cmb_comune.addItem("-- Seleziona il comune --")
            self.cmb_sez.clear()
            self.cmb_fg.clear()
            self.cmb_all.clear()
            self.cmb_sv.clear()
            self.btn_search.setEnabled(False)
            self.btn_click.setEnabled(False)
            self.cmb_comune.setEnabled(False)
            self.cmb_sez.setEnabled(False)
            self.cmb_fg.setEnabled(False)
            self.cmb_all.setEnabled(False)
            self.cmb_sv.setEnabled(False)
            self.append_log("ℹ Nessuna regione selezionata.")
            return

        if regione not in REGION_INDEX_MAP:
            self.append_error(f"❌ Regione '{regione}' non riconosciuta.")
            self.show_error_popup("Regione non riconosciuta nell’indice.")
            return

        rel_path = REGION_INDEX_MAP[regione]
        csv_path = os.path.join(self.plugin_dir, rel_path)

        if not os.path.exists(csv_path):
            self.append_error(f"❌ File indice non trovato: {csv_path}")
            self.show_error_popup("File indice regionale non trovato.")
            return

        self.append_log(f"📂 Caricamento indice regionale: {regione}")
        self.set_status("running")

        fogli = []
        try:
            with open(csv_path, newline='', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    fogli.append(row)
        except Exception as e:
            self.append_error(f"❌ Errore lettura CSV: {e}")
            self.show_error_popup("Errore durante la lettura dell’indice regionale.")
            self.set_status("cancelled")
            return

        lista_comuni = sorted(
            list({r["comune"] for r in fogli}),
            key=lambda x: [int(p) if p.isdigit() else p for p in re.split(r'(\d+)', x)]
        )

        completer_com = QtWidgets.QCompleter(lista_comuni)
        completer_com.setCaseSensitivity(QtCore.Qt.CaseInsensitive)
        completer_com.setFilterMode(QtCore.Qt.MatchContains)
        completer_com.setCompletionMode(QtWidgets.QCompleter.PopupCompletion)
        self.cmb_comune.setCompleter(completer_com)

        self.index = fogli
        self.engine = CatastoEngine(fogli, max_km2=3.0)
        self.engine.dock = self

        self.cmb_comune.blockSignals(True)
        self.cmb_comune.clear()
        self.cmb_comune.addItems(lista_comuni)
        self.cmb_comune.setCurrentIndex(-1)
        self.cmb_comune.blockSignals(False)

        self.cmb_sez.clear()
        self.cmb_fg.clear()
        self.cmb_all.clear()
        self.cmb_sv.clear()

        self.cmb_comune.setEnabled(True)
        self.cmb_sez.setEnabled(True)
        self.cmb_fg.setEnabled(True)
        self.cmb_all.setEnabled(True)
        self.cmb_sv.setEnabled(True)
        self.btn_search.setEnabled(True)
        self.btn_click.setEnabled(True)

        self.append_log(f"✅ Indice regionale '{regione}' caricato ({len(fogli)} righe).")
        self.set_status("ready")


    # ============================================================
    # WFS CENTRALIZZATA - HTTP DIRETTO + GML/OGR
    # AGis Catasto Finder
    # ============================================================


    def wfs_query_bbox(self, rect, ncr_target=None, timeout_seconds=5):
        """
        Interroga direttamente il WFS dell'Agenzia delle Entrate
        tramite HTTP, senza utilizzare il provider WFS di QGIS.

        Il BBOX ricevuto è espresso in EPSG:6706.
        Per WFS 2.0.0 viene trasmesso nell'ordine degli assi
        geografici del CRS: latitudine, longitudine.

        La risposta GML viene letta tramite OGR.
        """

        import requests
        import tempfile

        tmp_path = None
        gml_layer = None
        iterator = None
        feat = None

        try:
            # ----------------------------------------------------
            # BBOX: EPSG:6706, ordine latitudine/longitudine
            # ----------------------------------------------------
            bbox = (
                f"{rect.yMinimum():.10f},"
                f"{rect.xMinimum():.10f},"
                f"{rect.yMaximum():.10f},"
                f"{rect.xMaximum():.10f},"
                "urn:ogc:def:crs:EPSG::6706"
            )

            params = {
                "service": "WFS",
                "version": "2.0.0",
                "request": "GetFeature",
                "typeNames": "CP:CadastralParcel",
                "srsName": "urn:ogc:def:crs:EPSG::6706",
                "bbox": bbox
            }

            self.append_log("🔗 WFS HTTP: invio richiesta diretta...")
            self.append_log(f"📐 WFS BBOX = {bbox}")

            # ----------------------------------------------------
            # RICHIESTA HTTP
            # ----------------------------------------------------
            response = requests.get(
                WFS_URL,
                params=params,
                timeout=timeout_seconds
            )

            self.append_log(
                f"📡 HTTP status: {response.status_code}"
            )

            if response.status_code != 200:
                self.append_error(
                    f"❌ HTTP error: {response.status_code}"
                )
                return "TIMEOUT"

            content = response.content

            if not content:
                self.append_log("⚠️ Risposta WFS vuota.")
                return None

            # ----------------------------------------------------
            # CONTROLLO ERRORI WFS
            # ----------------------------------------------------
            response_start = content[:5000].decode(
                "utf-8", errors="replace"
            )

            if (
                "ExceptionReport" in response_start
                or "ServiceExceptionReport" in response_start
            ):
                self.append_error(
                    "⛔ Errore restituito dal servizio WFS:\n"
                    + response_start[:1000]
                )
                return "TIMEOUT"

            # ----------------------------------------------------
            # SALVATAGGIO GML TEMPORANEO
            # ----------------------------------------------------
            with tempfile.NamedTemporaryFile(
                suffix=".gml",
                delete=False
            ) as tmp:
                tmp.write(content)
                tmp_path = tmp.name

            # ----------------------------------------------------
            # LETTURA GML TRAMITE OGR
            # ----------------------------------------------------
            gml_layer = QgsVectorLayer(
                tmp_path,
                "catasto_http",
                "ogr"
            )

            if not gml_layer.isValid():
                self.append_error(
                    "❌ OGR non è riuscito a leggere il GML ricevuto."
                )
                return "TIMEOUT"

            self.append_log(
                f"📦 Feature GML restituite: {gml_layer.featureCount()}"
            )

            # ----------------------------------------------------
            # RICERCA PARTICELLA
            # ----------------------------------------------------
            iterator = gml_layer.getFeatures()

            for feat in iterator:

                try:
                    ncr = feat["NATIONALCADASTRALREFERENCE"]
                except Exception:
                    ncr = None

                self.append_log(
                    f"🔹 NCR HTTP: {ncr}"
                )

                if ncr_target is None:
                    self.append_log(
                        "✅ WFS HTTP: nessun NCR target, "
                        "uso la prima feature."
                    )
                    return QgsFeature(feat)

                if ncr == ncr_target:
                    self.append_log(
                        f"✅ WFS HTTP: particella {ncr_target} trovata."
                    )
                    return QgsFeature(feat)

            self.append_log(
                f"ℹ️ WFS HTTP: NCR {ncr_target} non presente nel BBOX."
            )
            return None

        except requests.exceptions.Timeout as e:
            self.append_error(
                f"⏱️ Timeout richiesta HTTP WFS: {e}"
            )
            return "TIMEOUT"

        except requests.exceptions.RequestException as e:
            self.append_error(
                f"❌ Errore connessione HTTP WFS: {e}"
            )
            return "TIMEOUT"

        except Exception as e:
            self.append_error(
                f"❌ Errore elaborazione risposta WFS HTTP: {e}"
            )
            return "TIMEOUT"

        finally:
            # Chiusura esplicita dell'iteratore
            if iterator is not None:
                try:
                    iterator.close()
                except Exception:
                    pass

            # Rilascio dei riferimenti alle feature
            feat = None
            iterator = None

            # Rilascio del layer OGR
            gml_layer = None

            # Recupero degli oggetti Python non più utilizzati
            import gc
            gc.collect()

            # Conserva il percorso per la pulizia finale
            if tmp_path and os.path.exists(tmp_path):
                self.pending_gml_files.append(tmp_path)

    def schedule_gml_cleanup(self):
        """Programma la cancellazione dei GML dopo la conclusione della ricerca."""

        QtCore.QTimer.singleShot(0, self.cleanup_gml_files)


    def cleanup_gml_files(self):
        """Elimina i GML temporanei non appena termina l'elaborazione."""

        files = self.pending_gml_files[:]
        self.pending_gml_files.clear()

        for tmp_path in files:
            if not os.path.exists(tmp_path):
                continue

            try:
                os.remove(tmp_path)
                self.append_log(
                    f"🧹 GML temporaneo eliminato: {os.path.basename(tmp_path)}"
                )

            except Exception as e:
                self.append_log(
                    f"⚠️ Impossibile eliminare GML temporaneo: {e}"
                )


    # ============================================================
    # CLICK MODE
    # ============================================================
    def toggle_click_mode(self):
        if self.btn_click.isChecked():
            self.click_tool = CatastoClickTool(iface, self.on_map_click)
            iface.mapCanvas().setMapTool(self.click_tool)
            self.append_log("🖱️ Modalità click attivata")
        else:
            self.deactivate_map_tool()


    # ============================================================
    # CLICK HANDLER
    # ============================================================
    def on_map_click(self, point):
        self.append_log("🖱️ Click su mappa ricevuto")
        self.set_status("running")

        crs_project = QgsProject.instance().crs()
        crs_wfs = QgsCoordinateReferenceSystem("EPSG:6706")
        transform = QgsCoordinateTransform(crs_project, crs_wfs, QgsProject.instance())

        point_wfs = transform.transform(point)
        geom_point = QgsGeometry.fromPointXY(point_wfs)
        rect = geom_point.boundingBox()

        self.append_log("⏳ WFS (click): interrogazione del servizio catastale...")
        self.show_busy_window("⏳ Elaborazione in corso…")

        # Retry WFS fino a 60 secondi complessivi
        timeout_singolo = 15
        tempo_massimo = 60
        pausa_retry = 1

        # BBOX originale per il primo tentativo
        rect_originale = rect

        # BBOX ampliato di 1 cm per lato (EPSG:6706)
        lat = point_wfs.y()
        lon = point_wfs.x()

        delta_lat = 0.01 / 111320.0
        delta_lon = 0.01 / (111320.0 * math.cos(math.radians(lat)))

        rect_ampliato = QgsRectangle(
            lon - delta_lon,
            lat - delta_lat,
            lon + delta_lon,
            lat + delta_lat
        )

        inizio = time.monotonic()
        tentativo = 0
        found_feat = None

        while time.monotonic() - inizio < tempo_massimo:
            tentativo += 1

            bbox_corrente = (
                rect_originale if tentativo == 1
                else rect_ampliato
            )

            if tentativo == 1:
                self.append_log("🔎 Tentativo WFS click: BBOX originale")
            else:
                self.append_log(
                    f"🔎 Tentativo WFS click {tentativo}: BBOX ampliato di 1 cm"
                )

            found_feat = self.wfs_query_bbox(
                bbox_corrente,
                timeout_seconds=timeout_singolo
            )

            if found_feat and found_feat != "TIMEOUT":
                break

            tempo_trascorso = time.monotonic() - inizio
            tempo_residuo = tempo_massimo - tempo_trascorso

            if tempo_residuo <= 0:
                break

            if found_feat == "TIMEOUT":
                self.append_log(
                    "⚠️ Richiesta WFS non riuscita. Nuovo tentativo..."
                )
            else:
                self.append_log(
                    "⚠️ Nessuna feature restituita. Nuovo tentativo..."
                )

            time.sleep(min(pausa_retry, tempo_residuo))

        if found_feat == "TIMEOUT" or not found_feat:
            self.append_error(
                "⛔ Ricerca WFS non riuscita entro il tempo massimo."
            )
            self.show_error_popup(
                "Il servizio catastale non ha restituito la particella "
                "entro 60 secondi.\nRiprova tra qualche secondo."
            )
            self.hide_busy_window()
            self.set_status("cancelled")
            self.schedule_gml_cleanup()
            return

        self.append_log("✅ Particella trovata dal click")
        self.hide_busy_window()
        self.set_status("done")
        self.add_parcel_to_layer(found_feat)
        self.schedule_gml_cleanup()



    # ============================================================
    # LAYER MANAGEMENT
    # ============================================================
    def get_memory_layer(self):
        crs_project = QgsProject.instance().crs().authid()
        layer_name = f"__Particelle_WFS__ [{crs_project}]"
        layers = QgsProject.instance().mapLayersByName(layer_name)
        return layers[0] if layers else None

    def get_group(self):
        root = QgsProject.instance().layerTreeRoot()
        return root.findGroup("Particelle Scaricate")

    def validate_memory_layer_structure(self, layer):
        expected_fields = [
            "LOCAL_ID", "NAMESPACE", "Etichetta", "NCR",
            "COD_COM", "SEZ", "FOGLIOW", "ALL", "SV",
            "MAPPALEW", "AREA"
        ]
        layer_fields = [f.name() for f in layer.fields()]
        for f in expected_fields:
            if f not in layer_fields:
                return False
        return True

    def protect_layer_structure(self, layer):
        layer.setReadOnly(True)
        self.append_log(f"🔒 Protezione struttura attiva sul layer '{layer.name()}'")

    def ensure_memory_layer(self):
        root = QgsProject.instance().layerTreeRoot()
        layer = self.get_memory_layer()

        if layer is not None:
            self.protect_layer_structure(layer)

        if layer is None:
            crs = QgsProject.instance().crs()
            layer_name = f"__Particelle_{crs.authid()}"
            self.append_log(f"📌 Creazione layer temporaneo '{layer_name}' richiesta...")
            QtWidgets.QApplication.processEvents()

            reply = QtWidgets.QMessageBox.question(
                self,
                "Creazione layer",
                (
                    f"Le particelle individuate saranno raccolte nel layer temporaneo '{layer_name}' "
                    "dentro il gruppo 'Particelle Scaricate'. Vuoi procedere?"
                ),
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No
            )

            if reply == QtWidgets.QMessageBox.No:
                self.append_log("⛔ Creazione layer annullata dall’utente")
                self.set_status("cancelled")
                return None

        if layer is None:
            crs_project = QgsProject.instance().crs()
            layer_name = f"__Particelle_WFS__ [{crs_project.authid()}]"
            layer = QgsVectorLayer(f"Polygon?crs={crs_project.authid()}", layer_name, "memory")
            pr = layer.dataProvider()

            pr.addAttributes([
                #============================================================
                # CAMPI ORIGINALI CATasto Finder
                # ============================================================
                QgsField("LOCAL_ID", QVariant.String),
                QgsField("NAMESPACE", QVariant.String),
                QgsField("Etichetta", QVariant.String),
                QgsField("NCR", QVariant.String),
                QgsField("COD_COM", QVariant.String),
                QgsField("SEZ", QVariant.String),
                QgsField("FOGLIOW", QVariant.String),
                QgsField("ALL", QVariant.String),
                QgsField("SV", QVariant.String),
                QgsField("MAPPALEW", QVariant.String),
                QgsField("AREA", QVariant.Double),

               # ============================================================
               # CAMPI COMPATIBILI CON CDU / ACTION
               # ============================================================
               QgsField("FID", QVariant.Int),
               QgsField("FOGLIO", QVariant.Int),
               QgsField("ALLEGATO", QVariant.String),
               QgsField("MAPPALE", QVariant.String),
               QgsField("SUPCALC", QVariant.Double)
            ])

            layer.updateFields()

            QgsProject.instance().addMapLayer(layer, False)

            self.protect_layer_structure(layer)

            symbol = QgsSymbol.defaultSymbol(layer.geometryType())
            layer_style = QgsSimpleFillSymbolLayer()

            fill = QtGui.QColor(255, 0, 0)
            fill.setAlpha(int(255 * 0.30))
            layer_style.setFillColor(fill)

            stroke = QtGui.QColor(255, 0, 0)
            stroke.setAlpha(int(255 * 0.80))
            layer_style.setStrokeColor(stroke)
            layer_style.setStrokeWidth(0.8)

            symbol.changeSymbolLayer(0, layer_style)
            layer.renderer().setSymbol(symbol)

            # --- Etichettatura automatica dei mappali ---
            fmt = QgsTextFormat()

            font = QFont("Open Sans")
            font.setBold(True)
            font.setPointSize(10)
            fmt.setFont(font)

            buffer = QgsTextBufferSettings()
            buffer.setEnabled(True)
            buffer.setSize(1.0)              # 1.2–1.6 è perfetto scelgo però 1.0
            buffer.setColor(QColor("white"))
            fmt.setBuffer(buffer)

            label = QgsPalLayerSettings()
            label.fieldName = "MAPPALE"      # <-- il tuo campo corretto
            label.enabled = True
            label.setFormat(fmt)


            layer.setLabeling(QgsVectorLayerSimpleLabeling(label))
            layer.setLabelsEnabled(True)

            # ============================================================
            # AGIS - CARICAMENTO QML PERSONALIZZATO DEL PROGETTO
            # ============================================================

            project_file = QgsProject.instance().fileName()

            if project_file:
                project_dir = os.path.dirname(project_file)

                qml_path = os.path.join(
                    project_dir,
                    "media",
                    "stili",
                    "__Particelle_WFS__.qml"
                )

                if os.path.isfile(qml_path):
                    try:
                        result = layer.loadNamedStyle(qml_path)

                        if isinstance(result, tuple):
                            style_ok = bool(result[-1])
                            style_message = str(result[0])
                        else:
                            style_ok = True
                            style_message = str(result or "")

                        if style_ok:
                            self.append_log(
                                "🎨 QML del progetto caricato correttamente."
                            )
                            self.append_log(
                                "✅ Azioni e configurazione personalizzata disponibili."
                            )
                        else:
                            self.append_error(
                                f"⚠️ Errore caricamento QML: {style_message}"
                            )

                    except Exception as e:
                        self.append_error(
                            f"⚠️ Impossibile caricare il QML del progetto: {e}"
                        )

                else:
                    self.append_log(
                        "ℹ️ QML personalizzato non trovato: "
                        "mantengo la configurazione predefinita."
                    )

            else:
                self.append_log(
                    "ℹ️ Progetto non ancora salvato: "
                    "mantengo la configurazione predefinita."
                )

            layer.triggerRepaint()


        group = self.get_group()
        if group is None:
            group = root.insertGroup(0, "Particelle Scaricate")

        if not group.findLayer(layer.id()):
            group.insertLayer(0, layer)

        custom_order = root.customLayerOrder()
        if layer in custom_order:
            custom_order.remove(layer)
        custom_order.insert(0, layer)
        root.setCustomLayerOrder(custom_order)

        return layer

    # ============================================================
    # ADD PARCEL
    # ============================================================
    def add_parcel_to_layer(self, found_feat):
        layer = self.ensure_memory_layer()
        if layer is None:
            return

        pr = layer.dataProvider()
        feat_out = QgsFeature(layer.fields())

        crs_wfs = QgsCoordinateReferenceSystem("EPSG:6706")
        crs_project = QgsProject.instance().crs()
        transform = QgsCoordinateTransform(crs_wfs, crs_project, QgsProject.instance())

        geom = QgsGeometry(found_feat.geometry())
        geom.transform(transform)
        feat_out.setGeometry(geom)

        d = QgsDistanceArea()
        d.setEllipsoid(layer.crs().ellipsoidAcronym())
        d.setSourceCrs(layer.crs(), QgsProject.instance().transformContext())
        area_mq = d.measureArea(geom)
        feat_out["AREA"] = area_mq

        ncr_wfs = found_feat["NATIONALCADASTRALREFERENCE"]
        existing = [f for f in layer.getFeatures() if f["NCR"] == ncr_wfs]

        if existing:
            self.append_log(f"⚠️ La particella {ncr_wfs} è già presente nel layer")
            reply = QtWidgets.QMessageBox.question(
                self,
                "Particella già presente",
                f"La particella {ncr_wfs} è già presente nel layer.\nVuoi aggiungerla comunque?",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No
            )
            if reply == QtWidgets.QMessageBox.No:
                self.set_status("cancelled")
                return

        feat_out["LOCAL_ID"] = found_feat["INSPIREID_LOCALID"]
        feat_out["NAMESPACE"] = found_feat["INSPIREID_NAMESPACE"]
        feat_out["Etichetta"] = found_feat["LABEL"]
        feat_out["NCR"] = ncr_wfs

        cod_com = ncr_wfs[:4]
        sez = ncr_wfs[4]
        foglio = ncr_wfs[5:9]
        all_ = ncr_wfs[9]
        sv = ncr_wfs[10]
        mappale = ncr_wfs.split(".")[1]

        feat_out["COD_COM"] = cod_com
        feat_out["SEZ"] = sez
        feat_out["FOGLIOW"] = foglio
        feat_out["ALL"] = all_
        feat_out["SV"] = sv
        feat_out["MAPPALEW"] = mappale

        # ============================================================
        # COMPILAZIONE CAMPI CDU
        # ============================================================

        # FID progressivo indipendente dall'ID interno di QGIS
        existing_fids = [
            f["FID"]
            for f in layer.getFeatures()
            if f["FID"] is not None
        ]

        next_fid = max(existing_fids, default=0) + 1
        feat_out["FID"] = next_fid

        # FOGLIO: conversione da String a Integer
        try:
            feat_out["FOGLIO"] = int(str(foglio).strip())
        except (TypeError, ValueError):
            feat_out["FOGLIO"] = None

        # ALLEGATO: "0" diventa "-"
        feat_out["ALLEGATO"] = "-" if str(all_).strip() == "0" else str(all_).strip()

        # MAPPALE: copia diretta dal dato WFS
        feat_out["MAPPALE"] = str(mappale)

        # SUPCALC: copia dell'area già calcolata
        feat_out["SUPCALC"] = area_mq

        pr.addFeature(feat_out)
        layer.updateExtents()

        ncr_fixed = ncr_wfs.split('.')[0][:4]
        self.lst_results.addItem(
            f"{ncr_fixed} |  Sez {sez}  Fg {foglio}  All {all_}  Sv {sv}  Mapp {mappale}"
        )

        QtWidgets.QApplication.processEvents()
        self.lst_results.scrollToBottom()

        fid = feat_out.id()

        if self.btn_auto_zoom.isChecked():
            iface.mapCanvas().zoomToFeatureIds(layer, [fid])

        layer.triggerRepaint()
        iface.layerTreeView().refreshLayerSymbology(layer.id())
        iface.mapCanvas().refresh()

        try:
            selected = layer.selectedFeatureIds()
            layer.dataProvider().forceReload()
            layer.selectByIds([fid])
            layer.removeSelection()
            if selected:
                layer.selectByIds(selected)
        except Exception as e:
            print(f"Errore refresh tabella attributi: {e}")

        self.append_log("📦 Particella salvata e tematizzata.")
        self.set_status("done")

    # ============================================================
    # QUERY WFS (Foglio/Mappale) ibrida XML+WFS
    # ============================================================
    def run_query(self):
        self.append_log("🔎 Avvio ricerca ibrida XML+WFS Foglio/Mappale (stile click)…")
        self.set_status("running")

        comune = self.cmb_comune.currentText().upper()
        sez = self.cmb_sez.currentText().upper()
        fg = self.cmb_fg.currentText()
        all_ = self.cmb_all.currentText()
        sv = self.cmb_sv.currentText()
        mappale = self.inp_mappale.text().strip()

        if not mappale:
            self.append_error("❌ Devi inserire una particella.")
            self.show_error_popup("Inserisci una particella per procedere.")
            self.set_status("cancelled")
            return

        rows = self.engine.find_rows(comune, sez, fg, all_, sv)
        if not rows:
            self.append_error("❌ Combinazione non trovata nel CSV.")
            self.show_error_popup("La combinazione selezionata non esiste nell’indice CSV.")
            self.set_status("cancelled")
            return

        row = rows[0]
        bbox = row["bbox_wfs"]

        ncr_base = row["ncr"].strip()
        mappale_norm = mappale.strip().upper()
        ncr_target = f"{ncr_base}.{mappale_norm}"

        self.append_log(f"🎯 NCR target: {ncr_target}")
        self.append_log(f"📐 Suddivisione BBOX adattiva (≤ {self.engine.max_km2} km²)...")

        tiles = self.engine.subdivide_bbox(bbox)
        self.append_log(f"📦 Tile generati: {len(tiles)}")

        self.show_busy_window("⏳ Ricerca particella…")

        import requests
        import xml.etree.ElementTree as ET


        envelope_xml = None

        def find_bbox_from_xml(tile_bbox: str):
            """
            Download XML WFS con retry automatico in caso di InvalidFormat.
            Prima prova il BBOX originale; poi varia di una unità
            l'ultima cifra decimale delle longitudini.
            """
            nonlocal envelope_xml

            from decimal import Decimal

            parts = tile_bbox.split(",")
            bbox_coords = parts[:4]

            def make_url(coords):
                bbox_only = ",".join(coords)

                return (
                    f"{WFS_URL}?service=WFS"
                    f"&version=2.0.0"
                    f"&request=GetFeature"
                    f"&typenames=CP:CadastralParcel"
                    f"&bbox={bbox_only}"
                )

            def adjust_last_digit(value, delta):
                """Modifica l'ultima cifra decimale mantenendo la precisione."""
                decimals = len(value.split(".")[1]) if "." in value else 0
                unit = Decimal(1).scaleb(-decimals)
                adjusted = Decimal(value) + (unit * delta)

                if decimals:
                    return f"{adjusted:.{decimals}f}"

                return str(adjusted)

            # Primo tentativo: BBOX originale.
            # Tentativi successivi: modifica minima delle longitudini.
            candidates = [bbox_coords]

            for coord_index in (1, 3):
                for delta in (1, -1):
                    adjusted = bbox_coords.copy()
                    adjusted[coord_index] = adjust_last_digit(
                        bbox_coords[coord_index], delta
                    )

                    if adjusted not in candidates:
                        candidates.append(adjusted)

            ns_cp = "{http://mapserver.gis.umn.edu/mapserver}"
            ns_gml = "{http://www.opengis.net/gml/3.2}"

            import xml.etree.ElementTree as ET

            for attempt, coords in enumerate(candidates, start=1):
                url_xml = make_url(coords)

                self.append_log(
                    f"🔗 XML tentativo {attempt}/{len(candidates)}: "
                    f"{','.join(coords)}"
                )

                try:
                    r = requests.get(url_xml, timeout=40)

                except Exception as e:
                    self.append_log(
                        f"⚠️ Errore download XML: {e}"
                    )
                    return "XML_TIMEOUT"

                if r.status_code != 200:
                    self.append_log(
                        f"⚠️ Errore HTTP {r.status_code}"
                    )
                    return "XML_TIMEOUT"

                # Retry esclusivamente per InvalidFormat.
                if "ServiceExceptionReport" in r.text:
                    if "InvalidFormat" in r.text:
                        self.append_log(
                            "⚠️ WFS InvalidFormat: provo una "
                            "variazione minima del BBOX."
                        )
                        continue

                    self.append_log(
                        f"⛔ ServiceException WFS: {r.text[:1000]}"
                    )
                    return "XML_SERVICE_EXCEPTION"

                try:
                    root = ET.fromstring(r.text)

                except Exception as e:
                    self.append_log(
                        f"⛔ XML non valido: {e}"
                    )
                    return "XML_PARSE_ERROR"

                # Risposta XML valida: cerca la particella richiesta.
                for feat in root.findall(f".//{ns_cp}CadastralParcel"):
                    ncr_el = feat.find(
                        f".//{ns_cp}NATIONALCADASTRALREFERENCE"
                    )

                    if ncr_el is None or ncr_el.text != ncr_target:
                        continue

                    self.append_log(
                        "🎯 Particella trovata nel XML!"
                    )

                    # Envelope della sola particella: nel CRS EPSG:6706
                    # l'XML restituisce latitudine/longitudine; QGIS usa
                    # invece X/Y, quindi longitudine/latitudine.
                    envelope_xml = None
                    envelope_el = feat.find(
                        f"./{ns_gml}boundedBy/{ns_gml}Envelope"
                    )
                    if envelope_el is not None:
                        lower_el = envelope_el.find(f"{ns_gml}lowerCorner")
                        upper_el = envelope_el.find(f"{ns_gml}upperCorner")
                        if (lower_el is not None and lower_el.text and
                                upper_el is not None and upper_el.text):
                            try:
                                min_lat, min_lon = map(float, lower_el.text.split())
                                max_lat, max_lon = map(float, upper_el.text.split())
                                envelope_xml = (
                                    min_lon, min_lat, max_lon, max_lat
                                )
                            except (TypeError, ValueError):
                                self.append_log(
                                    "⚠️ Envelope XML non leggibile: "
                                    "userò l'estensione dei vertici."
                                )

                    poslist_el = feat.find(f".//{ns_gml}posList")

                    if poslist_el is None or not poslist_el.text:
                        self.append_log(
                            "⚠️ XML incompleto: posList mancante."
                        )
                        return "XML_INCOMPLETE"

                    return list(
                        map(float, poslist_el.text.split())
                    )

                # La richiesta è stata accettata, ma il target
                # non è presente: lascia decidere al ciclo dei tile.
                self.append_log(
                    "ℹ️ XML valido, particella non presente in questo tile."
                )
                return None

            self.append_log(
                "⛔ WFS: InvalidFormat anche dopo i tentativi correttivi."
            )
            return "XML_SERVICE_EXCEPTION"

        coords_xml = None

        for idx, tile in enumerate(tiles, start=1):
            self.append_log(f"🔎 Tile {idx}/{len(tiles)} → {tile}")
            coords_xml = find_bbox_from_xml(tile)

            if coords_xml == "XML_TIMEOUT":
                self.hide_busy_window()
                self.append_error("⛔ Timeout XML: il server non ha risposto durante il download dei tile.")
                self.show_error_popup("Timeout XML: il server non ha risposto.\nRiprova tra qualche secondo.")
                self.set_status("cancelled")
                return

            if coords_xml == "XML_INCOMPLETE":
                self.hide_busy_window()
                self.append_error("⛔ XML incompleto: il server ha risposto con dati parziali.")
                self.show_error_popup("XML incompleto: il server ha risposto con dati parziali.\nRiprova tra qualche secondo.")
                self.set_status("cancelled")
                return

            if coords_xml == "XML_PARSE_ERROR":
                self.hide_busy_window()
                self.append_error("⛔ XML non valido: il server ha risposto con dati corrotti o troncati.")
                self.show_error_popup("XML non valido: il server ha risposto con dati corrotti o troncati.\nRiprova tra qualche secondo.")
                self.set_status("cancelled")
                return


            if coords_xml == "XML_SERVICE_EXCEPTION":
                self.hide_busy_window()
                self.append_error("⛔ ServiceException restituita dal server WFS.")
                self.show_error_popup(
                    "Il server catastale ha rifiutato la richiesta.\n"
                    "Verifica i parametri inviati oppure riprova più tardi."
                )
                self.set_status("cancelled")
                return

            if coords_xml is not None:
                break        

        if coords_xml is None:
            self.hide_busy_window()
            self.append_error("❌ Particella non trovata nel XML del foglio.")
            self.show_error_popup("La particella non è stata trovata nel foglio selezionato (XML).")
            self.set_status("cancelled")
            return


        # Zoom preliminare sull'Envelope XML, prima delle interrogazioni
        # WFS vertice per vertice. Non modifica coords_xml né il download.
        if self.btn_auto_zoom.isChecked():
            try:
                if envelope_xml is not None:
                    minx, miny, maxx, maxy = envelope_xml
                else:
                    # Fallback: ricava l'estensione dai vertici XML
                    # (coordinate nell'ordine latitudine/longitudine).
                    latitudes = coords_xml[0::2]
                    longitudes = coords_xml[1::2]
                    minx, maxx = min(longitudes), max(longitudes)
                    miny, maxy = min(latitudes), max(latitudes)

                rect_xml = QgsRectangle(minx, miny, maxx, maxy)
                crs_xml = QgsCoordinateReferenceSystem("EPSG:6706")
                crs_project = QgsProject.instance().crs()
                transform_xml = QgsCoordinateTransform(
                    crs_xml, crs_project, QgsProject.instance()
                )
                rect_xml = transform_xml.transformBoundingBox(rect_xml)
                rect_xml.scale(1.25)

                canvas = iface.mapCanvas()
                canvas.setExtent(rect_xml)
                canvas.refresh()

                self.append_log(
                    "🔎 Zoom preliminare eseguito sull'Envelope XML della particella."
                )

            except Exception as e:
                # Un problema nello zoom preliminare non deve interrompere
                # la normale ricerca e il download della geometria WFS.
                self.append_log(
                    f"⚠️ Zoom preliminare XML non riuscito: {e}"
                )


        # --------------------------------------------------------
        # RICHIESTA CONFERMA DOWNLOAD WFS
        # Attende il rendering del prezoom prima di mostrare il dialogo.
        # --------------------------------------------------------

        coords_wfs = list(coords_xml)
        ncr_wfs = ncr_target

        self.update_busy_window(
            "✅ Particella individuata.\nAttendo aggiornamento mappa..."
        )

        self.append_log(
            "⏳ Attendo il completamento del rendering della mappa..."
        )

        QtCore.QTimer.singleShot(
            1500,
            lambda coords=coords_wfs, ncr=ncr_wfs:
                self._confirm_wfs_download(coords, ncr)
        )

        return


    # ============================================================
    # CONFERMA DOWNLOAD WFS DOPO RICERCA XML
    # ============================================================
    def _confirm_wfs_download(self, coords_xml, ncr_target):

        # Nasconde la finestra busy prima della richiesta.
        self.hide_busy_window()

        msg = QtWidgets.QMessageBox(self)
        msg.setWindowTitle("AGis Catasto Finder")
        msg.setIcon(QtWidgets.QMessageBox.Information)

        msg.setText(
            "Particella individuata correttamente!\n\n"
            "Vuoi scaricare anche la geometria catastale "
            "e aggiungerla al layer QGIS?"
        )

        yes_btn = msg.addButton(
            "Sì",
            QtWidgets.QMessageBox.AcceptRole
        )

        no_btn = msg.addButton(
            "No",
            QtWidgets.QMessageBox.RejectRole
        )

        msg.setDefaultButton(no_btn)
        msg.exec_()

        # --------------------------------------------------------
        # RISPOSTA SÌ: avvio download WFS
        # --------------------------------------------------------
        if msg.clickedButton() == yes_btn:

            self.append_log(
                "📥 Download WFS confermato dall'utente."
            )

            self.show_busy_window(
                "📥 Download geometria catastale..."
            )

            self._download_wfs(coords_xml, ncr_target)

        # --------------------------------------------------------
        # RISPOSTA NO: termina senza interrogare il WFS
        # --------------------------------------------------------
        else:

            self.append_log(
                "ℹ️ Download WFS non richiesto dall'utente."
            )

            self.append_log(
                "✅ Ricerca XML completata: particella individuata."
            )

            self.set_status("done")


    # ============================================================
    # DOWNLOAD WFS DIFFERITO - XML + WFS
    # ============================================================
    def _download_wfs(self, coords_xml, ncr_target):

        found_feat = None
        wfs_timeout = False

        tot_vertici = len(coords_xml) // 2

        # ========================================================
        # PARAMETRI RETRY WFS
        # ========================================================
        WFS_TIMEOUT_TENTATIVO = 15
        WFS_MAX_TENTATIVI = 1
        WFS_PAUSA_RETRY = 1
        WFS_TIMEOUT_GENERALE = 60

        wfs_start = time.monotonic()
        wfs_deadline = wfs_start + WFS_TIMEOUT_GENERALE

        for n_vertice in range(tot_vertici):

            # Controllo limite generale
            remaining = wfs_deadline - time.monotonic()

            if remaining <= 0:
                self.append_log(
                    "⏱️ Raggiunto il limite generale di 60 secondi WFS."
                )
                break

            y0 = coords_xml[n_vertice * 2]
            x0 = coords_xml[n_vertice * 2 + 1]

            self.append_log(
                f"🔎 Tentativo vertice {n_vertice + 1}/{tot_vertici}"
            )

            pad = 0.000045

            minx = round(x0 - pad, 10)
            miny = round(y0 - pad, 9)
            maxx = round(x0 + pad, 8)
            maxy = round(y0 + pad, 7)

            self.append_log(
                f"📐 BBOX minimo per WFS (lat/lon): "
                f"({miny}, {minx}, {maxy}, {maxx})"
            )

            rect = QgsRectangle(minx, miny, maxx, maxy)

            # Mantiene la pausa originale tra vertici
            if n_vertice > 0:
                pausa = min(2, max(0, wfs_deadline - time.monotonic()))
                if pausa > 0:
                    time.sleep(pausa)

            # ====================================================
            # RETRY SULLO STESSO VERTICE
            # ====================================================
            for tentativo in range(1, WFS_MAX_TENTATIVI + 1):

                remaining = wfs_deadline - time.monotonic()

                if remaining <= 0:
                    self.append_log(
                        "⏱️ Tempo generale WFS esaurito."
                    )
                    break

                timeout_effettivo = min(
                    WFS_TIMEOUT_TENTATIVO,
                    remaining
                )

                self.append_log(
                    f"🔁 Vertice {n_vertice + 1}: "
                    f"tentativo {tentativo}/{WFS_MAX_TENTATIVI}"
                )

                result = self.wfs_query_bbox(
                    rect,
                    ncr_target,
                    timeout_seconds=timeout_effettivo
                )

                if result == "TIMEOUT":
                    wfs_timeout = True

                    self.append_log(
                        f"⚠️ Errore WFS al vertice {n_vertice + 1}, "
                        f"tentativo {tentativo}."
                    )

                    if tentativo < WFS_MAX_TENTATIVI:
                        remaining = wfs_deadline - time.monotonic()

                        if remaining > 0:
                            time.sleep(
                                min(WFS_PAUSA_RETRY, remaining)
                            )

                    continue

                if result:
                    found_feat = result

                    self.append_log(
                        f"✅ Particella trovata tramite vertice "
                        f"{n_vertice + 1}/{tot_vertici}"
                    )
                    break

                # Risposta valida senza particella:
                # non serve ripetere la stessa richiesta.
                break

            if found_feat:
                break

            if time.monotonic() >= wfs_deadline:
                self.append_log(
                    "⏱️ Raggiunto il limite generale di 60 secondi WFS."
                )
                break

        # ========================================================
        # GESTIONE RISULTATO WFS
        # ========================================================

        if found_feat is None and wfs_timeout:
            self.hide_busy_window()
            self.append_error(
                "⛔ Timeout WFS: il server non ha risposto."
            )
            self.show_error_popup(
                "Timeout WFS: il server non ha risposto.\n"
                "Riprova tra qualche secondo."
            )
            self.set_status("cancelled")
            self.schedule_gml_cleanup()
            return

        if not found_feat:
            self.hide_busy_window()
            self.append_error(
                "❌ Particella non trovata dopo la scansione completa dei vertici."
            )
            self.show_error_popup(
                "Particella non trovata dopo la scansione completa dei vertici."
            )
            self.set_status("cancelled")
            self.schedule_gml_cleanup()
            return

        self.append_log("✅ Particella trovata (stile click)")
        self.hide_busy_window()
        self.set_status("done")
        self.add_parcel_to_layer(found_feat)
        self.schedule_gml_cleanup()


    # ============================================================
    # FINESTRA FLOTTANTE "BUSY"
    # ============================================================
    def show_busy_window(self, message="⏳ Elaborazione in corso…"):
        if self.busy_window is None:
            dlg = QtWidgets.QDialog(self)
            dlg.setWindowTitle("AGis Catasto Finder")
            dlg.setModal(False)
            dlg.setWindowFlags(
                QtCore.Qt.Window |
                QtCore.Qt.FramelessWindowHint |
                QtCore.Qt.WindowStaysOnTopHint
            )
            dlg.setAttribute(QtCore.Qt.WA_TranslucentBackground)

            layout = QtWidgets.QVBoxLayout(dlg)
            layout.setContentsMargins(20, 20, 20, 20)

            frame = QtWidgets.QFrame()
            frame.setStyleSheet("""
                QFrame {
                    background-color: #ffffff;
                    border-radius: 10px;
                    border: 2px solid #0078d7;
                }
            """)
            inner = QtWidgets.QVBoxLayout(frame)

            label = QtWidgets.QLabel(message)
            label.setAlignment(QtCore.Qt.AlignCenter)
            label.setStyleSheet(
                "font-size: 12pt; font-weight: bold; color: #0078d7;"
            )
            inner.addWidget(label)

            bar = QtWidgets.QProgressBar()
            bar.setRange(0, 0)
            bar.setTextVisible(False)
            inner.addWidget(bar)

            layout.addWidget(frame)

            canvas = iface.mapCanvas()
            center = canvas.mapToGlobal(canvas.rect().center())

            dlg.adjustSize()
            dlg.move(
                center.x() - dlg.width() // 2,
                center.y() - dlg.height() // 2
            )

            self.busy_window = dlg

        # Aggiornamento del messaggio ad OGNI apertura
        label = self.busy_window.findChild(QtWidgets.QLabel)

        if label is not None:
            label.setText(message)

        self.busy_window.adjustSize()
        self.busy_window.show()
        self.busy_window.raise_()

        QtWidgets.QApplication.processEvents()

    def update_busy_window(self, message):
        """Aggiorna il testo della finestra flottante già aperta."""

        if self.busy_window is not None:
            label = self.busy_window.findChild(QtWidgets.QLabel)

            if label is not None:
                label.setText(message)

            self.busy_window.adjustSize()
            self.busy_window.show()
            self.busy_window.raise_()

            QtWidgets.QApplication.processEvents()

    def hide_busy_window(self):
        if self.busy_window is not None:
            self.busy_window.hide()

    def hide_busy_window(self):
        if self.busy_window is not None:
            self.busy_window.hide()

    def show_error_popup(self, msg):
        QtWidgets.QMessageBox.warning(self, "Errore", msg)

    # ============================================================
    # FINE FILE / CHIUSURA CLASSE
    # ============================================================
    # (Non sono necessarie altre funzioni: la classe è completa)

# Fine classe CatastoFinderDock
# ============================================================

# Fine file AGis Catasto Finder




