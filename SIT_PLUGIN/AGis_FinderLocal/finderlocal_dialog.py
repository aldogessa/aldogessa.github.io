
# -*- coding: utf-8 -*-
"""
===============================================================================
AGis FinderLocal - interfaccia
AGis - Aldo Gessa
Software GIS e strumenti per la gestione territoriale
===============================================================================

COPYRIGHT © 2026 Aldo Gessa - Tutti i diritti riservati.

Il presente software è proprietà intellettuale dell'autore.
È vietata la distribuzione o la modifica non autorizzata.
===============================================================================
Finestra di ricerca e coordinamento delle operazioni del plugin.
"""

import os
import traceback

from qgis.core import (
    QgsApplication, QgsProject, QgsRectangle, QgsCoordinateReferenceSystem,
    QgsCoordinateTransform
)

from qgis.PyQt.QtCore import Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import (
    QDialog, QVBoxLayout, QFormLayout, QComboBox, QLineEdit,
    QPushButton, QLabel, QMessageBox, QProgressDialog,
    QInputDialog, QApplication, QCompleter, QGroupBox
)

from .gml_engine import carica_comuni, cerca_particella
from .parcel_layer import add_parcel_to_layer
from .download_engine import DownloadArchivioThread


class AGisFinderLocalDialog(QDialog):
    """Finestra principale di AGis FinderLocal."""

    def __init__(self, iface, plugin_dir, parent=None):
        super().__init__(parent or iface.mainWindow())

        self.iface = iface
        self.plugin_dir = plugin_dir

        self.download_thread = None
        self.progress_download = None
        self.download_in_corso = False
        self.download_esito = None

        self.setWindowTitle("AGis FinderLocal")
        self.setMinimumWidth(390)

        self._build_ui()
        self._inizializza_percorsi()

    # ========================================================================
    # INTERFACCIA
    # ========================================================================

    def _build_ui(self):

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        # ==============================================================
        # SEZIONE 1 - RICERCA PARTICELLA
        # ==============================================================

        gruppo_ricerca = QGroupBox("Ricerca particella")
        layout_ricerca = QVBoxLayout(gruppo_ricerca)
        form = QFormLayout()

        self.combo_comune = QComboBox()

        self.combo_comune.setEditable(True)
        self.combo_comune.setInsertPolicy(QComboBox.NoInsert)
        self.combo_comune.setMaxVisibleItems(12)

        completer = QCompleter(
            self.combo_comune.model(),
            self
        )

        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        completer.setCompletionMode(QCompleter.PopupCompletion)

        self.combo_comune.setCompleter(completer)

        self.campo_foglio = QLineEdit()
        self.campo_mappale = QLineEdit()

        self.campo_foglio.setPlaceholderText("Es. 101")
        self.campo_mappale.setPlaceholderText("Es. 2700")

        form.addRow("Comune:", self.combo_comune)
        form.addRow("Foglio:", self.campo_foglio)
        form.addRow("Mappale:", self.campo_mappale)

        layout_ricerca.addLayout(form)

        self.etichetta = QLabel(
            "Ricerca locale negli archivi catastali regionali."
        )

        self.etichetta.setWordWrap(True)
        layout_ricerca.addWidget(self.etichetta)

        self.pulsante = QPushButton("Cerca e zoom")
        self.pulsante.clicked.connect(self.esegui_ricerca)

        # Il comando principale rimane ben visibile.
        self.pulsante.setMinimumHeight(32)
        layout_ricerca.addWidget(self.pulsante)

        layout.addWidget(gruppo_ricerca)

        # ==============================================================
        # SEZIONE 2 - ARCHIVIO CATASTALE
        # ==============================================================

        gruppo_archivio = QGroupBox("Archivio catastale Sardegna")
        layout_archivio = QVBoxLayout(gruppo_archivio)
        layout_archivio.setSpacing(6)

        self.etichetta_archivio = QLabel()
        self.etichetta_archivio.setWordWrap(True)
        layout_archivio.addWidget(self.etichetta_archivio)

        # Percorso fisico dell'archivio, selezionabile e copiabile.
        self.etichetta_percorso = QLabel()
        self.etichetta_percorso.setWordWrap(True)
        self.etichetta_percorso.setTextInteractionFlags(
            Qt.TextSelectableByMouse
        )
        layout_archivio.addWidget(self.etichetta_percorso)

        # I comandi archivistici sono separati dalla ricerca.
        riga_pulsanti_archivio = QVBoxLayout()
        riga_pulsanti_archivio.setSpacing(5)

        self.pulsante_aggiorna = QPushButton(
            "Aggiorna archivio Sardegna"
        )
        self.pulsante_aggiorna.clicked.connect(
            self.aggiorna_archivio
        )
        riga_pulsanti_archivio.addWidget(self.pulsante_aggiorna)

        # Apre direttamente la cartella condivisa nel profilo QGIS.
        self.pulsante_apri_cartella = QPushButton(
            "Apri cartella dell'archivio"
        )
        self.pulsante_apri_cartella.clicked.connect(
            self._apri_cartella_archivio
        )
        riga_pulsanti_archivio.addWidget(self.pulsante_apri_cartella)

        layout_archivio.addLayout(riga_pulsanti_archivio)
        layout.addWidget(gruppo_archivio)

    # ========================================================================
    # PERCORSI E CARICAMENTO COMUNI
    # ========================================================================

    def _inizializza_percorsi(self):

        # ============================================================
        # ARCHIVIO CONDIVISO NEL PROFILO QGIS
        # ============================================================

        cartella_profilo = QgsApplication.qgisSettingsDirPath()

        self.cartella_dati = os.path.join(
            cartella_profilo,
            "AGis",
            "FinderLocal"
        )

        self.percorso_zip = os.path.join(
            self.cartella_dati,
            "SARDEGNA.zip"
        )

        # Mostra sempre la posizione prevista dell'archivio.
        # Il percorso è selezionabile e può essere copiato dall'utente.
        self.etichetta_percorso.setText(
            "Cartella archivio:\n{}".format(self.cartella_dati)
        )

        # L'indice CSV è distribuito insieme al plugin.

        self.percorso_csv = os.path.join(
            self.plugin_dir,
            "sardegna.csv"
        )

        if not os.path.isfile(self.percorso_csv):

            raise FileNotFoundError(
                "Indice comuni non trovato nella cartella del plugin:\n"
                + self.percorso_csv
            )

        self.comuni = carica_comuni(
            self.percorso_csv
        )

        for nome, codice in self.comuni:
            self.combo_comune.addItem(nome, codice)

        self._aggiorna_stato_archivio()

    # ========================================================================
    # APERTURA CARTELLA ARCHIVIO
    # ========================================================================

    def _apri_cartella_archivio(self):

        try:
            # La cartella viene creata anche se il primo download
            # non è ancora stato eseguito.
            os.makedirs(self.cartella_dati, exist_ok=True)

            url_cartella = QUrl.fromLocalFile(self.cartella_dati)

            if not QDesktopServices.openUrl(url_cartella):
                QMessageBox.warning(
                    self,
                    "Apertura cartella non riuscita",
                    (
                        "Non è stato possibile aprire la cartella "
                        "dell'archivio:\n\n{}"
                    ).format(self.cartella_dati)
                )

        except Exception as errore:
            QMessageBox.critical(
                self,
                "Errore apertura cartella",
                (
                    "Si è verificato un errore durante "
                    "l'apertura della cartella dell'archivio:\n\n{}"
                ).format(errore)
            )

    # ========================================================================
    # STATO ARCHIVIO
    # ========================================================================

    def _aggiorna_stato_archivio(self):

        archivio_presente = os.path.isfile(
            self.percorso_zip
        )

        self.pulsante.setEnabled(
            archivio_presente and not self.download_in_corso
        )

        if archivio_presente:

            dimensione = os.path.getsize(
                self.percorso_zip
            ) / (1024 * 1024)

            self.etichetta_archivio.setText(
                "Archivio Sardegna disponibile ({:.2f} MB)."
                .format(dimensione)
            )

        else:

            self.etichetta_archivio.setText(
                "Archivio Sardegna non presente. "
                "Utilizzare il pulsante di aggiornamento."
            )

    # ========================================================================
    # AGGIORNAMENTO ARCHIVIO
    # ========================================================================

    def aggiorna_archivio(self):

        if self.download_in_corso:
            return

        archivio_esistente = os.path.isfile(
            self.percorso_zip
        )

        # --------------------------------------------------------------
        # CONFERMA UTENTE
        # --------------------------------------------------------------

        if archivio_esistente:

            risposta = QMessageBox.question(
                self,
                "Aggiornamento archivio Sardegna",
                (
                    "È già presente un archivio SARDEGNA.zip.\n\n"
                    "Vuoi scaricare la versione aggiornata e "
                    "sostituire quella esistente?\n\n"
                    "Il vecchio archivio verrà conservato "
                    "se il download o la verifica non andranno "
                    "a buon fine."
                ),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )

            if risposta != QMessageBox.Yes:
                return

        else:

            risposta = QMessageBox.question(
                self,
                "Download archivio Sardegna",
                (
                    "L'archivio regionale non è presente.\n\n"
                    "Vuoi scaricare SARDEGNA.zip?"
                ),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes
            )

            if risposta != QMessageBox.Yes:
                return

        # --------------------------------------------------------------
        # AVVIO DOWNLOAD
        # --------------------------------------------------------------

        self.download_in_corso = True
        self.download_esito = None

        self.pulsante.setEnabled(False)
        self.pulsante_aggiorna.setEnabled(False)

        self.etichetta.setText(
            "Download archivio regionale in corso..."
        )

        self.progress_download = QProgressDialog(
            "Collegamento al servizio dell'Agenzia delle Entrate...",
            None,
            0,
            100,
            self
        )

        self.progress_download.setWindowTitle(
            "AGis FinderLocal"
        )

        self.progress_download.setWindowModality(
            Qt.NonModal
        )

        self.progress_download.setCancelButton(None)
        self.progress_download.setMinimumDuration(0)
        self.progress_download.setAutoClose(False)
        self.progress_download.setAutoReset(False)
        self.progress_download.setValue(0)

        self.download_thread = DownloadArchivioThread(
            self.cartella_dati,
            self
        )

        self.download_thread.progress.connect(
            self._aggiorna_avanzamento_download
        )

        self.download_thread.completed.connect(
            self._download_completato
        )

        self.download_thread.finished.connect(
            self._download_thread_terminato
        )

        self.download_thread.start()

    # ========================================================================
    # AVANZAMENTO DOWNLOAD
    # ========================================================================

    def _aggiorna_avanzamento_download(self, percentuale):

        if not self.progress_download:
            return

        if percentuale < 0:

            self.progress_download.setRange(0, 0)

            self.progress_download.setLabelText(
                "Download archivio regionale in corso..."
            )

        else:

            self.progress_download.setRange(0, 100)
            self.progress_download.setValue(percentuale)

            self.progress_download.setLabelText(
                "Download archivio regionale: {}%".format(
                    percentuale
                )
            )

    # ========================================================================
    # RISULTATO DOWNLOAD
    # ========================================================================

    def _download_completato(self, successo, messaggio):

        # L'esito viene memorizzato. La gestione definitiva
        # avviene quando il thread termina completamente.

        self.download_esito = (
            successo,
            messaggio
        )

        if self.progress_download:

            self.progress_download.close()
            self.progress_download = None

    def _download_thread_terminato(self):

        thread = self.download_thread
        self.download_thread = None

        if thread:
            thread.deleteLater()

        self.download_in_corso = False

        self.pulsante_aggiorna.setEnabled(True)

        self._aggiorna_stato_archivio()

        if self.download_esito is None:

            successo = False

            messaggio = (
                "Il processo di aggiornamento è terminato "
                "senza restituire un risultato."
            )

        else:

            successo, messaggio = self.download_esito

        if successo:

            self.etichetta.setText(
                "Archivio Sardegna aggiornato correttamente."
            )

            QMessageBox.information(
                self,
                "Aggiornamento completato",
                messaggio
            )

        else:

            self.etichetta.setText(
                "Aggiornamento non completato. "
                "L'eventuale archivio precedente è stato conservato."
            )

            QMessageBox.critical(
                self,
                "Errore aggiornamento archivio",
                (
                    "Non è stato possibile aggiornare l'archivio.\n\n"
                    + messaggio
                    + "\n\nL'eventuale SARDEGNA.zip precedente "
                    "non è stato sostituito."
                )
            )

    # ========================================================================
    # ZOOM SULLA PARTICELLA
    # ========================================================================

    def _zoom_particella(self, estensione):

        xmin, ymin, xmax, ymax = estensione

        rettangolo = QgsRectangle(
            xmin, ymin, xmax, ymax
        )

        progetto = QgsProject.instance()

        trasformazione = QgsCoordinateTransform(
            QgsCoordinateReferenceSystem("EPSG:6706"),
            progetto.crs(),
            progetto
        )

        rettangolo = trasformazione.transformBoundingBox(
            rettangolo
        )

        rettangolo.scale(1.8)

        self.iface.mapCanvas().setExtent(rettangolo)
        self.iface.mapCanvas().refresh()

    # ========================================================================
    # RICERCA PARTICELLA
    # ========================================================================

    def esegui_ricerca(self):

        if self.download_in_corso:
            return

        if not os.path.isfile(self.percorso_zip):

            QMessageBox.warning(
                self,
                "Archivio non disponibile",
                (
                    "L'archivio SARDEGNA.zip non è presente.\n\n"
                    "Utilizzare il pulsante 'Aggiorna archivio Sardegna'."
                )
            )

            return

        comune = self.combo_comune.currentText().strip()

        indice = self.combo_comune.findText(
            comune,
            Qt.MatchFixedString
        )

        if indice < 0:

            QMessageBox.warning(
                self,
                "Comune non valido",
                "Selezionare un comune presente nell'elenco."
            )

            return

        codice = self.combo_comune.itemData(indice)

        foglio_input = self.campo_foglio.text().strip()
        mappale = self.campo_mappale.text().strip()

        if not foglio_input or not mappale:

            QMessageBox.warning(
                self,
                "Dati mancanti",
                "Inserire foglio e mappale."
            )

            return

        if not foglio_input.isdigit():

            QMessageBox.warning(
                self,
                "Foglio non valido",
                "Il foglio deve essere numerico."
            )

            return

        foglio = foglio_input.zfill(4)

        progress = QProgressDialog(
            "Preparazione ricerca...",
            "Annulla",
            0,
            100,
            self
        )

        progress.setWindowTitle("AGis FinderLocal")
        progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumDuration(0)
        progress.setValue(0)

        self.pulsante.setEnabled(False)

        try:

            risultati, conteggio = cerca_particella(
                self.percorso_zip,
                codice,
                foglio,
                mappale,
                progress
            )

            if not risultati:

                QMessageBox.information(
                    self,
                    "Ricerca conclusa",
                    (
                        "Nessuna particella trovata.\n\n"
                        "Comune: {}\n"
                        "Foglio: {}\n"
                        "Mappale: {}\n\n"
                        "Particelle esaminate: {:,}"
                    ).format(
                        comune,
                        foglio_input,
                        mappale,
                        conteggio
                    )
                )

                return

            # --------------------------------------------------------------
            # SELEZIONE IDENTIFICATIVI MULTIPLI
            # --------------------------------------------------------------

            if len(risultati) == 1:

                selezionato = risultati[0]

            else:

                opzioni = [
                    "{} (sezione {}, allegato {}, sviluppo {})".format(
                        r["ncr"],
                        r.get("sezione") or "_",
                        r["allegato"],
                        r["sviluppo"]
                    )
                    for r in risultati
                ]

                scelta, conferma = QInputDialog.getItem(
                    self,
                    "Più particelle individuate",
                    "Selezionare l'identificativo catastale:",
                    opzioni,
                    0,
                    False
                )

                if not conferma:
                    return

                selezionato = risultati[
                    opzioni.index(scelta)
                ]

            # --------------------------------------------------------------
            # ZOOM PRELIMINARE
            # --------------------------------------------------------------

            self._zoom_particella(
                selezionato["estensione"]
            )

            QApplication.processEvents()

            # --------------------------------------------------------------
            # CONFERMA DOWNLOAD GEOMETRIA
            # --------------------------------------------------------------

            messaggio = QMessageBox(self)

            messaggio.setWindowTitle("AGis FinderLocal")
            messaggio.setIcon(QMessageBox.Information)

            messaggio.setText(
                "Particella individuata correttamente!\n\n"
                "Identificativo: {}\n\n"
                "Vuoi scaricare la geometria catastale "
                "e aggiungerla al layer QGIS?"
                .format(selezionato["ncr"])
            )

            si = messaggio.addButton(
                "Sì",
                QMessageBox.AcceptRole
            )

            no = messaggio.addButton(
                "No",
                QMessageBox.RejectRole
            )

            messaggio.setDefaultButton(no)
            messaggio.exec_()

            if messaggio.clickedButton() != si:
                return

            # --------------------------------------------------------------
            # RECUPERO GEOMETRIA E CREAZIONE LAYER
            # --------------------------------------------------------------

            QApplication.processEvents()

            self.etichetta.setText(
                "Recupero geometria e creazione layer temporaneo..."
            )

            QApplication.processEvents()

            inserita = add_parcel_to_layer(
                selezionato,
                self.iface,
                self
            )

            if inserita:

                QMessageBox.information(
                    self,
                    "Download completato",
                    (
                        "Particella aggiunta correttamente "
                        "al layer temporaneo.\n\n"
                        "Identificativo: {}\n"
                        "Particelle esaminate: {:,}"
                    ).format(
                        selezionato["ncr"],
                        conteggio
                    )
                )

        except Exception:

            traceback.print_exc()

            QMessageBox.critical(
                self,
                "Errore FinderLocal",
                traceback.format_exc()
            )

        finally:

            progress.close()

            self.etichetta.setText(
                "Ricerca locale negli archivi catastali regionali."
            )

            self.pulsante.setEnabled(
                os.path.isfile(self.percorso_zip)
                and not self.download_in_corso
            )

    # ========================================================================
    # CHIUSURA FINESTRA
    # ========================================================================

    def closeEvent(self, event):

        if self.download_in_corso:

            QMessageBox.information(
                self,
                "Download in corso",
                (
                    "Attendere il completamento "
                    "dell'aggiornamento dell'archivio "
                    "prima di chiudere FinderLocal."
                )
            )

            event.ignore()
            return

        event.accept()
