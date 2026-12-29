# -*- coding: utf-8 -*-

import os

from qgis.PyQt.QtWidgets import (
    QAction,
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QComboBox,
    QListWidget,
    QPushButton,
    QMessageBox,
    QFrame
)

from qgis.PyQt.QtCore import (
    QUrl,
    Qt
)

from qgis.PyQt.QtGui import (
    QIcon,
    QPixmap
)

from qgis.PyQt.QtNetwork import (
    QNetworkAccessManager,
    QNetworkRequest
)

from qgis.core import QgsProject


class CopiaActionDaLayer:

    def __init__(self, iface):

        self.iface = iface

        self.menu_action = None
        self.context_menu_callback = None

    # ============================================================
    # AVVIO PLUGIN
    # ============================================================

    
    def initGui(self):

        # --------------------------------------------------------
        # ICONA PLUGIN
        # --------------------------------------------------------

        icon_path = os.path.join(
            os.path.dirname(__file__),
            "icon.png"
        )

        self.menu_action = QAction(
            QIcon(icon_path),
            "Copia Action da Layer",
            self.iface.mainWindow()
        )

        self.menu_action.triggered.connect(
            self.apri_dialog
        )

        # --------------------------------------------------------
        # REGISTRAZIONE NEL MENU CONTESTUALE QGIS
        # --------------------------------------------------------

        from qgis.core import Qgis

        self.iface.addCustomActionForLayerType(
            self.menu_action,
            "",
            Qgis.LayerType.Vector,
            True
        )
    

    # ============================================================
    # MENU CONTESTUALE TOC
    # ============================================================

    def aggiungi_al_context_menu(self, menu):

        # Il layer attivo sarà il layer DESTINAZIONE
        target_layer = self.iface.activeLayer()

        if target_layer is None:
            return

        # Le Action sono disponibili sui layer vettoriali
        if target_layer.type() != target_layer.VectorLayer:
            return

        menu.addAction(
            self.menu_action
        )

    # ============================================================
    # DIALOG
    # ============================================================

    def apri_dialog(self):

        # --------------------------------------------------------
        # LAYER DESTINAZIONE
        # --------------------------------------------------------

        target_layer = self.iface.activeLayer()

        if target_layer is None:

            QMessageBox.warning(
                self.iface.mainWindow(),
                "Copia Action da Layer",
                "Nessun layer destinazione selezionato."
            )

            return

        # Sicurezza: solo layer vettoriali
        if target_layer.type() != target_layer.VectorLayer:

            QMessageBox.warning(
                self.iface.mainWindow(),
                "Copia Action da Layer",
                "Il layer destinazione non è un layer vettoriale."
            )

            return

        # --------------------------------------------------------
        # CREAZIONE DIALOG
        # --------------------------------------------------------

        dialog = QDialog(
            self.iface.mainWindow()
        )

        dialog.setWindowTitle(
            "Copia Action da Layer"
        )

        dialog.resize(
            500,
            500
        )

        layout = QVBoxLayout(
            dialog
        )

        # ========================================================
        # LOGO AGIS DA GITHUB
        # ========================================================

        logo_url = (
            "https://raw.githubusercontent.com/"
            "aldogessa/aldogessa.github.io/main/"
            "docs/risorse/immagini/LogoAgisModulo.png"
        )

        # ========================================================
        # CONTENITORE LOGO
        # ========================================================

        logo_frame = QFrame()

        logo_frame.setMinimumHeight(
            80
        )

        logo_frame.setStyleSheet(
            "background-color: white;"
        )

        # Layout interno del contenitore
        logo_layout = QHBoxLayout(
            logo_frame
        )

        logo_layout.setContentsMargins(
            0,
            0,
            0,
            0
        )

        logo_layout.setAlignment(
            Qt.AlignLeft | Qt.AlignVCenter
        )

        # ========================================================
        # LOGO
        # ========================================================

        logo_label = QLabel()

        logo_label.setAlignment(
            Qt.AlignLeft | Qt.AlignVCenter
        )

        logo_label.setMinimumHeight(
            80
        )

        logo_layout.addWidget(
            logo_label
        )

        # ========================================================
        # AGGIUNGE IL CONTENITORE ALLA FINESTRA
        # ========================================================

        layout.addWidget(
            logo_frame
        )

        # ========================================================
        # DOWNLOAD ASINCRONO DEL LOGO
        # ========================================================

        network_manager = QNetworkAccessManager(
            dialog
        )

        request = QNetworkRequest(
            QUrl(logo_url)
        )

        reply = network_manager.get(
            request
        )

        def logo_download_finished():

            if reply.error() == reply.NetworkError.NoError:

                pixmap = QPixmap()

                if pixmap.loadFromData(
                    reply.readAll()
                ):

                    logo_label.setPixmap(
                        pixmap.scaled(
                            260,
                            75,
                            Qt.KeepAspectRatio,
                            Qt.SmoothTransformation
                        )
                    )

                else:

                    logo_label.setText(
                        "AGis – Aldo Gessa"
                    )

            else:

                logo_label.setText(
                    "AGis – Aldo Gessa"
                )

            reply.deleteLater()

        reply.finished.connect(
            logo_download_finished
        )

        # ========================================================
        # DESTINAZIONE
        # ========================================================

        layout.addWidget(
            QLabel(
                "<b>Layer destinazione:</b>"
            )
        )

        label_target = QLabel(
            target_layer.name()
        )

        layout.addWidget(
            label_target
        )

        # ========================================================
        # SORGENTE
        # ========================================================

        layout.addWidget(
            QLabel(
                "<b>Copia Action dal layer:</b>"
            )
        )

        combo_source = QComboBox()

        layers = (
            QgsProject.instance()
            .mapLayers()
            .values()
        )

        # Aggiungiamo soltanto layer vettoriali
        for layer in layers:

            # Escludiamo raster e altri tipi
            if layer.type() != layer.VectorLayer:
                continue

            # Il layer destinazione non può essere
            # contemporaneamente il sorgente
            if layer.id() == target_layer.id():
                continue

            combo_source.addItem(
                layer.name(),
                layer.id()
            )

        layout.addWidget(
            combo_source
        )

        # ========================================================
        # LISTA ACTION
        # ========================================================

        layout.addWidget(
            QLabel(
                "<b>Action disponibili:</b>"
            )
        )

        list_actions = QListWidget()

        layout.addWidget(
            list_actions
        )

        # ========================================================
        # AGGIORNA LISTA ACTION
        # ========================================================

        def aggiorna_actions():

            list_actions.clear()

            if combo_source.currentIndex() < 0:
                return

            layer_id = (
                combo_source.currentData()
            )

            source = (
                QgsProject.instance()
                .mapLayer(layer_id)
            )

            if source is None:
                return

            # Sicurezza ulteriore
            if source.type() != source.VectorLayer:
                return

            actions = (
                source.actions()
                .actions()
            )

            for action in actions:

                list_actions.addItem(
                    action.name()
                )

            if not actions:

                list_actions.addItem(
                    "(Nessuna Action)"
                )

        combo_source.currentIndexChanged.connect(
            aggiorna_actions
        )

        # Aggiornamento iniziale
        aggiorna_actions()

        # ========================================================
        # PULSANTI
        # ========================================================

        buttons = QHBoxLayout()

        button_cancel = QPushButton(
            "Annulla"
        )

        button_copy = QPushButton(
            "Copia Action"
        )

        buttons.addStretch()

        buttons.addWidget(
            button_cancel
        )

        buttons.addWidget(
            button_copy
        )

        layout.addLayout(
            buttons
        )

        # ========================================================
        # ANNULLA
        # ========================================================

        button_cancel.clicked.connect(
            dialog.reject
        )

        # ========================================================
        # COPIA ACTION
        # ========================================================

        def esegui_copia():

            if combo_source.currentIndex() < 0:

                QMessageBox.warning(
                    dialog,
                    "Copia Action da Layer",
                    "Seleziona un layer sorgente."
                )

                return

            layer_id = (
                combo_source.currentData()
            )

            source_layer = (
                QgsProject.instance()
                .mapLayer(layer_id)
            )

            if source_layer is None:

                QMessageBox.warning(
                    dialog,
                    "Copia Action da Layer",
                    "Il layer sorgente non è disponibile."
                )

                return

            # ----------------------------------------------------
            # SICUREZZA
            # ----------------------------------------------------

            if source_layer.type() != source_layer.VectorLayer:

                QMessageBox.warning(
                    dialog,
                    "Copia Action da Layer",
                    "Il layer sorgente non è vettoriale."
                )

                return

            # ----------------------------------------------------
            # ACTION DEL SORGENTE
            # ----------------------------------------------------

            actions_source = (
                source_layer.actions()
                .actions()
            )

            if not actions_source:

                QMessageBox.information(
                    dialog,
                    "Copia Action da Layer",
                    "Il layer sorgente non contiene Action."
                )

                return

            # ----------------------------------------------------
            # ACTION ESISTENTI NELLA DESTINAZIONE
            # ----------------------------------------------------

            target_manager = (
                target_layer.actions()
            )

            actions_target = (
                target_manager.actions()
            )

            # ====================================================
            # CASO 1
            # NESSUNA ACTION NELLA DESTINAZIONE
            # ====================================================

            if not actions_target:

                for action in actions_source:

                    target_manager.addAction(
                        action
                    )

                QMessageBox.information(
                    dialog,
                    "Copia Action da Layer",
                    f"Copiate {len(actions_source)} Action "
                    f"da:\n\n"
                    f"{source_layer.name()}\n\n"
                    f"a:\n\n"
                    f"{target_layer.name()}"
                )

                dialog.accept()

                return

            # ====================================================
            # CASO 2
            # ESISTONO GIÀ ACTION
            # ====================================================

            risposta = QMessageBox.question(
                dialog,
                "Action già presenti",
                f"Il layer destinazione contiene già "
                f"{len(actions_target)} Action.\n\n"
                f"Vuoi aggiungere le {len(actions_source)} "
                f"Action del layer sorgente oppure "
                f"sostituire quelle esistenti?",
                QMessageBox.Cancel
                | QMessageBox.No
                | QMessageBox.Yes,
                QMessageBox.Cancel
            )

            # ----------------------------------------------------
            # CANCELLA
            # ----------------------------------------------------

            if risposta == QMessageBox.Cancel:

                return

            # ----------------------------------------------------
            # YES = SOSTITUISCI
            # NO = AGGIUNGI
            # ----------------------------------------------------

            if risposta == QMessageBox.Yes:

                # ----------------------------------------------
                # SOSTITUISCI
                # ----------------------------------------------

                for action in target_manager.actions():

                    target_manager.removeAction(
                        action.id()
                    )

                for action in actions_source:

                    target_manager.addAction(
                        action
                    )

                QMessageBox.information(
                    dialog,
                    "Copia Action da Layer",
                    f"Le Action esistenti sono state sostituite.\n\n"
                    f"Copiate {len(actions_source)} Action "
                    f"da:\n\n"
                    f"{source_layer.name()}\n\n"
                    f"a:\n\n"
                    f"{target_layer.name()}"
                )

            else:

                # ----------------------------------------------
                # AGGIUNGI
                # ----------------------------------------------

                for action in actions_source:

                    target_manager.addAction(
                        action
                    )

                QMessageBox.information(
                    dialog,
                    "Copia Action da Layer",
                    f"Sono state aggiunte "
                    f"{len(actions_source)} Action.\n\n"
                    f"Le {len(actions_target)} Action "
                    f"già presenti nel layer destinazione "
                    f"sono state mantenute."
                )

            dialog.accept()

        button_copy.clicked.connect(
            esegui_copia
        )

        # ========================================================
        # MOSTRA DIALOG
        # ========================================================

        dialog.exec()

    # ============================================================
    # CHIUSURA PLUGIN
    # ============================================================


    def unload(self):

        if self.menu_action is not None:

            self.iface.removeCustomActionForLayerType(
                self.menu_action
            )

            self.menu_action.deleteLater()
            self.menu_action = None

        self.context_menu_callback = None
