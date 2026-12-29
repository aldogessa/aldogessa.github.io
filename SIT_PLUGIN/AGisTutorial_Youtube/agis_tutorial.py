
# -*- coding: utf-8 -*-

from qgis.PyQt.QtWidgets import (
    QAction,
    QDialog,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QFrame,
    QSizePolicy
)

from qgis.PyQt.QtGui import QIcon, QPixmap, QDesktopServices
from qgis.PyQt.QtCore import Qt, QUrl
from qgis.core import QgsProject

import os


# ==========================================================================
# FINESTRA TUTORIAL
# ==========================================================================

class FinestraTutorial(QDialog):

    def __init__(self, iface, titolo, descrizione, playlist, logo_path):
        super().__init__(iface.mainWindow())

        self.iface = iface
        self.playlist = playlist
        self._avvio_in_corso = False

        self.setWindowTitle("AGis Tutorial")
        self.setWindowIcon(QIcon(logo_path))
        self.setMinimumWidth(500)
        self.setModal(True)

        self.costruisci_interfaccia(
            titolo,
            descrizione,
            logo_path
        )

    # ----------------------------------------------------------------------
    # INTERFACCIA GRAFICA
    # ----------------------------------------------------------------------

    def costruisci_interfaccia(self, titolo, descrizione, logo_path):

        self.setStyleSheet("""
            QDialog {
                background-color: #f4f7fa;
                color: #263746;
            }

            QLabel#titolo {
                color: #087fc1;
                font-size: 21px;
                font-weight: bold;
            }

            QLabel#descrizione {
                color: #536575;
                font-size: 10pt;
            }

            QFrame#pannelloYouTube {
                background-color: #ffffff;
                border: 1px solid #e0e7ed;
                border-radius: 10px;
            }

            QLabel#youtubeIcon {
                background-color: #e62117;
                color: white;
                border-radius: 9px;
                font-size: 19px;
                font-weight: bold;
            }

            QLabel#youtubeTitolo {
                color: #263746;
                font-size: 10pt;
                font-weight: bold;
            }

            QLabel#youtubeDescrizione {
                color: #687987;
                font-size: 9pt;
            }

            QPushButton {
                min-height: 36px;
                min-width: 105px;
                border-radius: 6px;
                padding: 0 15px;
                font-size: 9pt;
            }

            QPushButton#annulla {
                background-color: #ffffff;
                color: #536575;
                border: 1px solid #cbd5dd;
            }

            QPushButton#annulla:hover {
                background-color: #eaf0f5;
            }

            QPushButton#avvia {
                background-color: #087fc1;
                color: white;
                border: none;
                font-weight: bold;
            }

            QPushButton#avvia:hover {
                background-color: #066da7;
            }

            QPushButton#avvia:disabled {
                background-color: #91b9d0;
            }
        """)

        layout_principale = QVBoxLayout(self)
        layout_principale.setContentsMargins(24, 22, 24, 20)
        layout_principale.setSpacing(18)

        # ------------------------------------------------------------------
        # INTESTAZIONE: LOGO E TITOLO
        # ------------------------------------------------------------------

        layout_header = QHBoxLayout()
        layout_header.setSpacing(16)

        self.logo_label = QLabel()
        self.logo_label.setFixedSize(88, 88)
        self.logo_label.setAlignment(Qt.AlignCenter)

        if os.path.isfile(logo_path):
            pixmap = QPixmap(logo_path)

            if not pixmap.isNull():
                self.logo_label.setPixmap(
                    pixmap.scaled(
                        88,
                        88,
                        Qt.KeepAspectRatio,
                        Qt.SmoothTransformation
                    )
                )

        layout_header.addWidget(self.logo_label)

        layout_testi = QVBoxLayout()
        layout_testi.setSpacing(5)

        etichetta_titolo = QLabel(titolo)
        etichetta_titolo.setObjectName("titolo")
        etichetta_titolo.setWordWrap(True)
        etichetta_titolo.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        # Centra verticalmente il titolo rispetto al logo.
        layout_testi.addStretch()
        layout_testi.addWidget(etichetta_titolo)
        layout_testi.addStretch()

        layout_header.addLayout(layout_testi, 1)

        layout_principale.addLayout(layout_header)

        # ------------------------------------------------------------------
        # DESCRIZIONE
        # ------------------------------------------------------------------

        linea = QFrame()
        linea.setFrameShape(QFrame.HLine)
        linea.setStyleSheet("color: #dce4eb;")

        layout_principale.addWidget(linea)

        etichetta_descrizione = QLabel(descrizione)
        etichetta_descrizione.setObjectName("descrizione")
        etichetta_descrizione.setWordWrap(True)

        layout_principale.addWidget(etichetta_descrizione)

        # ------------------------------------------------------------------
        # RIQUADRO YOUTUBE
        # ------------------------------------------------------------------

        pannello_youtube = QFrame()
        pannello_youtube.setObjectName("pannelloYouTube")

        layout_youtube = QHBoxLayout(pannello_youtube)
        layout_youtube.setContentsMargins(14, 13, 14, 13)
        layout_youtube.setSpacing(13)

        icona_youtube = QLabel("▶")
        icona_youtube.setObjectName("youtubeIcon")
        icona_youtube.setFixedSize(48, 38)
        icona_youtube.setAlignment(Qt.AlignCenter)

        layout_youtube.addWidget(icona_youtube)

        testi_youtube = QVBoxLayout()
        testi_youtube.setSpacing(4)

        titolo_youtube = QLabel("Tutorial su YouTube")
        titolo_youtube.setObjectName("youtubeTitolo")

        descrizione_youtube = QLabel(
            "I video si apriranno nel browser predefinito."
        )
        descrizione_youtube.setObjectName("youtubeDescrizione")
        descrizione_youtube.setWordWrap(True)

        testi_youtube.addWidget(titolo_youtube)
        testi_youtube.addWidget(descrizione_youtube)

        layout_youtube.addLayout(testi_youtube, 1)

        layout_principale.addWidget(pannello_youtube)

        # ------------------------------------------------------------------
        # PULSANTI
        # ------------------------------------------------------------------

        layout_pulsanti = QHBoxLayout()
        layout_pulsanti.setSpacing(10)

        layout_pulsanti.addStretch()

        self.pulsante_annulla = QPushButton("Annulla")
        self.pulsante_annulla.setObjectName("annulla")
        self.pulsante_annulla.clicked.connect(self.reject)

        self.pulsante_avvia = QPushButton("▶  Avvia tutorial")
        self.pulsante_avvia.setObjectName("avvia")
        self.pulsante_avvia.setDefault(True)
        self.pulsante_avvia.clicked.connect(self.avvia_tutorial)

        layout_pulsanti.addWidget(self.pulsante_annulla)
        layout_pulsanti.addWidget(self.pulsante_avvia)

        layout_principale.addLayout(layout_pulsanti)

        self.adjustSize()

    # ----------------------------------------------------------------------
    # AVVIO PLAYLIST
    # ----------------------------------------------------------------------

    def avvia_tutorial(self):

        if self._avvio_in_corso:
            return

        self._avvio_in_corso = True
        self.pulsante_avvia.setEnabled(False)

        url = QUrl(self.playlist)

        # Chiude prima la finestra e poi apre il browser.
        self.accept()

        if not QDesktopServices.openUrl(url):
            self.iface.messageBar().pushWarning(
                "AGis Tutorial",
                "Impossibile aprire la playlist nel browser."
            )


# ==========================================================================
# PLUGIN AGIS TUTORIAL
# ==========================================================================

class AgisTutorial:

    def __init__(self, iface):

        self.iface = iface
        self.toolbar = None
        self.action = None

    # ----------------------------------------------------------------------
    # INIZIALIZZAZIONE PLUGIN
    # ----------------------------------------------------------------------

    def initGui(self):

        self.toolbar = self.iface.addToolBar("AGis Tutorial")
        self.toolbar.setObjectName("AGisTutorialToolbar")

        cartella_plugin = os.path.dirname(__file__)

        icon_path = os.path.join(
            cartella_plugin,
            "icon.svg"
        )

        self.action = QAction(
            QIcon(icon_path),
            "Tutorial QGIS AGis",
            self.toolbar
        )

        self.action.setToolTip(
            "Apri i tutorial del progetto corrente"
        )

        self.action.setStatusTip(
            "Visualizza la playlist dei tutorial del progetto"
        )

        self.action.triggered.connect(self.apri_playlist)

        self.toolbar.addAction(self.action)

    # ----------------------------------------------------------------------
    # LETTURA CONFIGURAZIONE
    # ----------------------------------------------------------------------

    def leggi_configurazione(self, percorso):

        titolo = "Tutorial del progetto"
        descrizione = "Guide e video per utilizzare gli strumenti del progetto."
        playlist = ""

        try:

            with open(percorso, "r", encoding="utf-8-sig") as file:

                for riga in file:

                    riga = riga.strip()

                    if not riga or riga.startswith("#"):
                        continue

                    if "=" not in riga:

                        # È ammesso anche il solo URL su una riga.
                        if not playlist:
                            playlist = riga

                        continue

                    chiave, valore = riga.split("=", 1)

                    chiave = chiave.strip().upper()
                    valore = valore.strip()

                    if chiave == "TITOLO":
                        titolo = valore

                    elif chiave == "DESCRIZIONE":
                        descrizione = valore

                    elif chiave == "PLAYLIST":
                        playlist = valore

        except Exception as e:

            return None, str(e)

        # Verifica URL.
        url = QUrl(playlist)

        if (
            not url.isValid()
            or url.scheme().lower() not in ("http", "https")
            or not url.host()
        ):

            return None, "URL della playlist mancante o non valido."

        return {
            "titolo": titolo,
            "descrizione": descrizione,
            "playlist": playlist
        }, None

    # ----------------------------------------------------------------------
    # APERTURA FINESTRA
    # ----------------------------------------------------------------------

    def apri_playlist(self):

        home = QgsProject.instance().homePath()

        cartella_tutorial = os.path.join(
            home,
            "media",
            "tutorial"
        )

        percorso_configurazione = os.path.join(
            cartella_tutorial,
            "playlist.txt"
        )

        cartella_plugin = os.path.dirname(__file__)

        logo_path = os.path.join(
            cartella_plugin,
            "logo.png"
        )

        # Verifica cartella tutorial.
        if not os.path.isdir(cartella_tutorial):

            self.iface.messageBar().pushWarning(
                "AGis Tutorial",
                "Cartella dei tutorial non trovata:\n" +
                cartella_tutorial
            )

            return

        # Verifica file configurazione.
        if not os.path.isfile(percorso_configurazione):

            self.iface.messageBar().pushWarning(
                "AGis Tutorial",
                "File playlist.txt non trovato:\n" +
                percorso_configurazione
            )

            return

        configurazione, errore = self.leggi_configurazione(
            percorso_configurazione
        )

        if errore:

            self.iface.messageBar().pushWarning(
                "AGis Tutorial",
                "Errore nella configurazione dei tutorial:\n" +
                errore
            )

            return

        # Se il logo non è presente, usa l'icona del plugin.
        if not os.path.isfile(logo_path):

            logo_path = os.path.join(
                cartella_plugin,
                "icon.svg"
            )

        finestra = FinestraTutorial(
            self.iface,
            configurazione["titolo"],
            configurazione["descrizione"],
            configurazione["playlist"],
            logo_path
        )

        finestra.exec_()

    # ----------------------------------------------------------------------
    # RIMOZIONE PLUGIN
    # ----------------------------------------------------------------------

    def unload(self):

        if self.toolbar is not None:

            self.iface.mainWindow().removeToolBar(
                self.toolbar
            )

            self.toolbar.deleteLater()
            self.toolbar = None

        self.action = None
