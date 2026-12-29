
# -*- coding: utf-8 -*-
"""
AGis Catasto Finder – Plugin QGIS
Autore: Aldo Gessa (AGis)
"""

import os

from PyQt5.QtWidgets import QAction
from PyQt5.QtGui import QIcon
from PyQt5.QtCore import Qt

from qgis.utils import iface
from qgis.PyQt import sip


class CatastoFinderPlugin:

    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.plugin_dir = os.path.dirname(__file__)
        self.dock = None
        self.toolbar = None

    # ------------------------------------------------------------
    # PULIZIA TOTALE — EVITA CRASH, DOCK FANTASMA, ACCESS VIOLATION
    # ------------------------------------------------------------
    def reset_plugin_state(self):
        """Pulisce completamente lo stato del plugin."""

        # --- Dock ---
        if self.dock is not None:
            try:
                if not sip.isdeleted(self.dock):
                    self.iface.removeDockWidget(self.dock)
                    self.dock.close()
            except Exception as e:
                print(f"Errore chiusura dock: {e}")

            self.dock = None

    # ------------------------------------------------------------
    # GUI
    # ------------------------------------------------------------
    def initGui(self):

        icon_path = os.path.join(self.plugin_dir, "icon.png")

        self.action = QAction(
            QIcon(icon_path),
            "AGis Catasto Finder",
            self.iface.mainWindow()
        )

        self.action.triggered.connect(self.run)

        # --------------------------------------------------------
        # TOOLBAR PERSONALIZZATA AGIS
        # --------------------------------------------------------
        self.toolbar = self.iface.addToolBar("AGis Catasto Finder")

        # Nome identificativo stabile per QGIS
        self.toolbar.setObjectName("AGisCatastoFinderToolbar")

        # Aggiunge il pulsante alla nuova toolbar
        self.toolbar.addAction(self.action)

        # Mantiene anche la voce nel menu Plugin
        self.iface.addPluginToMenu(
            "AGis Catasto Finder",
            self.action
        )

    def unload(self):

        self.reset_plugin_state()

        # Rimuove la voce dal menu Plugin
        if self.action is not None:
            self.iface.removePluginMenu(
                "AGis Catasto Finder",
                self.action
            )

        # Rimuove e distrugge la toolbar personalizzata
        if self.toolbar is not None:
            try:
                self.iface.mainWindow().removeToolBar(self.toolbar)
                self.toolbar.deleteLater()
            except Exception as e:
                print(f"Errore rimozione toolbar: {e}")

            self.toolbar = None

        # Elimina l'azione
        if self.action is not None:
            self.action.deleteLater()
            self.action = None

    # ------------------------------------------------------------
    # AVVIO PLUGIN — SEMPRE PULITO
    # ------------------------------------------------------------
    def run(self):

        # Pulisce tutto lo stato precedente
        self.reset_plugin_state()

        from .AGisCatastoFinderUI import CatastoFinderDock

        # Se esiste un vecchio dock distrutto → pulisci il riferimento
        if self.dock is not None:
            if sip.isdeleted(self.dock):
                self.dock = None

        # Crea nuovo Dock
        self.dock = CatastoFinderDock(self.plugin_dir)

        # Collegamento sicuro
        if self.dock is not None:
            self.dock.destroyed.connect(
                lambda: setattr(self, "dock", None)
            )

        # Aggancia a QGIS
        if self.dock is not None and not sip.isdeleted(self.dock):
            self.iface.addDockWidget(
                Qt.RightDockWidgetArea,
                self.dock
            )
            self.dock.show()
