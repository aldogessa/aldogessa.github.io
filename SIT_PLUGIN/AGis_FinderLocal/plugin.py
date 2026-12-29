# -*- coding: utf-8 -*-
"""
===============================================================================
AGis FinderLocal
AGis - Aldo Gessa
Software GIS e strumenti per la gestione territoriale
===============================================================================

COPYRIGHT © 2026 Aldo Gessa - Tutti i diritti riservati.

Il presente software è proprietà intellettuale dell'autore.
È vietata la distribuzione o la modifica non autorizzata.
===============================================================================
Gestione del plugin, della toolbar dedicata e della finestra principale.
"""

import os

from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction, QToolBar
from qgis.core import QgsProject

from .finderlocal_dialog import AGisFinderLocalDialog


class AGisFinderLocal:
    """Classe principale del plugin QGIS AGis FinderLocal."""

    def __init__(self, iface):
        self.iface = iface
        self.plugin_dir = os.path.dirname(__file__)
        self.toolbar = None
        self.action = None
        self.dlg = None

    def initGui(self):
        """Crea una toolbar autonoma e il relativo pulsante."""
        if self.toolbar is not None:
            return

        self.toolbar = self.iface.addToolBar("AGis FinderLocal")
        self.toolbar.setObjectName("AGisFinderLocalToolbar")

        icon_path = os.path.join(self.plugin_dir, "icon.png")
        icon = QIcon(icon_path) if os.path.isfile(icon_path) else QIcon()

        self.action = QAction(icon, "AGis FinderLocal", self.iface.mainWindow())
        self.action.setToolTip("Apri AGis FinderLocal")
        self.action.triggered.connect(self.open_dialog)
        self.toolbar.addAction(self.action)

    def open_dialog(self):
        """Apre o riporta in primo piano la finestra del plugin."""
        if self.dlg is None:
            try:
                self.dlg = AGisFinderLocalDialog(self.iface, self.plugin_dir)
            except Exception as errore:
                from qgis.PyQt.QtWidgets import QMessageBox
                QMessageBox.critical(self.iface.mainWindow(), "AGis FinderLocal", str(errore))
                self.dlg = None
                return

        self.dlg.show()
        self.dlg.raise_()
        self.dlg.activateWindow()

    def unload(self):
        """Rimuove la toolbar solo quando il plugin viene disattivato."""
        if self.dlg is not None:
            self.dlg.close()
            self.dlg = None

        if self.action is not None:
            try:
                self.action.triggered.disconnect(self.open_dialog)
            except (TypeError, RuntimeError):
                pass
            self.action = None

        if self.toolbar is not None:
            self.iface.mainWindow().removeToolBar(self.toolbar)
            self.toolbar.deleteLater()
            self.toolbar = None

    @staticmethod
    def percorso_archivio_regionale():
        """Restituisce il percorso SARDEGNA.zip relativo al progetto QGIS."""
        project_path = QgsProject.instance().fileName()
        if not project_path:
            return None
        project_dir = os.path.dirname(project_path)
        return os.path.join(project_dir, "finderlocal", "SARDEGNA.zip")

    def percorso_indice_comuni(self):
        """Restituisce il percorso dell'indice CSV incluso nel plugin."""
        return os.path.join(self.plugin_dir, "sardegna.csv")
