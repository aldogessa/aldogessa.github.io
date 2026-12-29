
# -*- coding: utf-8 -*-
"""
===============================================================================
AGis FinderLocal - motore aggiornamento archivio catastale
AGis - Aldo Gessa
Software GIS e strumenti per la gestione territoriale
===============================================================================

COPYRIGHT © 2026 Aldo Gessa - Tutti i diritti riservati.

Il presente software è proprietà intellettuale dell'autore.
È vietata la distribuzione o la modifica non autorizzata.
===============================================================================
Download e verifica dell'archivio catastale regionale SARDEGNA.zip.
"""

import os
import zipfile
import urllib.request

from qgis.PyQt.QtCore import QThread, pyqtSignal


URL_ARCHIVIO = (
    "https://wfs.cartografia.agenziaentrate.gov.it/inspire/wfs/"
    "GetDataset.php?dataset=SARDEGNA.zip"
)


class DownloadArchivioThread(QThread):

    progress = pyqtSignal(int)
    completed = pyqtSignal(bool, str)

    def __init__(self, cartella_destinazione, parent=None):
        super().__init__(parent)

        self.cartella_destinazione = cartella_destinazione

        self.percorso_finale = os.path.join(
            cartella_destinazione,
            "SARDEGNA.zip"
        )

        self.percorso_temporaneo = os.path.join(
            cartella_destinazione,
            ".SARDEGNA_download.part"
        )

    def run(self):

        try:

            os.makedirs(
                self.cartella_destinazione,
                exist_ok=True
            )

            # ============================================================
            # DOWNLOAD
            # ============================================================

            richiesta = urllib.request.Request(
                URL_ARCHIVIO,
                headers={
                    "User-Agent": "AGis-FinderLocal/1.0"
                }
            )

            with urllib.request.urlopen(
                richiesta,
                timeout=60
            ) as risposta:

                dimensione_totale = risposta.headers.get(
                    "Content-Length"
                )

                if dimensione_totale:
                    dimensione_totale = int(dimensione_totale)
                else:
                    dimensione_totale = 0

                scaricati = 0

                with open(
                    self.percorso_temporaneo,
                    "wb"
                ) as file:

                    while True:

                        blocco = risposta.read(1024 * 1024)

                        if not blocco:
                            break

                        file.write(blocco)
                        scaricati += len(blocco)

                        if dimensione_totale > 0:

                            percentuale = int(
                                scaricati * 100 / dimensione_totale
                            )

                            self.progress.emit(
                                min(percentuale, 100)
                            )

                        else:

                            self.progress.emit(-1)

                    file.flush()
                    os.fsync(file.fileno())

            # ============================================================
            # VERIFICA DIMENSIONE E FORMATO
            # ============================================================

            if not os.path.isfile(self.percorso_temporaneo):

                raise RuntimeError(
                    "Il file scaricato non è stato creato."
                )

            if os.path.getsize(self.percorso_temporaneo) == 0:

                raise RuntimeError(
                    "Il file scaricato è vuoto."
                )

            if not zipfile.is_zipfile(self.percorso_temporaneo):

                raise RuntimeError(
                    "Il file scaricato non è un archivio ZIP valido."
                )

            # ============================================================
            # VERIFICA STRUTTURA E INTEGRITÀ ZIP
            # ============================================================

            with zipfile.ZipFile(
                self.percorso_temporaneo,
                "r"
            ) as archivio:

                nomi = archivio.namelist()

                archivi_provinciali = [
                    nome for nome in nomi
                    if nome.lower().endswith(".zip")
                ]

                if not archivi_provinciali:

                    raise RuntimeError(
                        "L'archivio non contiene gli ZIP provinciali "
                        "attesi."
                    )

                file_danneggiato = archivio.testzip()

                if file_danneggiato:

                    raise RuntimeError(
                        "Archivio danneggiato. File non valido: "
                        + file_danneggiato
                    )

            # ============================================================
            # SOSTITUZIONE SICURA
            # ============================================================

            # Il vecchio archivio viene sostituito soltanto dopo
            # il completamento del download e delle verifiche.

            dimensione_finale = (
                os.path.getsize(self.percorso_temporaneo)
                / (1024 * 1024)
            )

            numero_province = len(archivi_provinciali)

            os.replace(
                self.percorso_temporaneo,
                self.percorso_finale
            )

            self.progress.emit(100)

            self.completed.emit(
                True,
                (
                    "Archivio regionale aggiornato correttamente.\n\n"
                    "File: SARDEGNA.zip\n"
                    "Dimensione: {:.2f} MB\n"
                    "Archivi provinciali individuati: {}"
                ).format(
                    dimensione_finale,
                    numero_province
                )
            )

        except Exception as errore:

            # Eliminazione del solo file temporaneo.
            # L'archivio precedente rimane intatto.

            try:

                if os.path.exists(self.percorso_temporaneo):
                    os.remove(self.percorso_temporaneo)

            except Exception:
                pass

            self.completed.emit(
                False,
                str(errore)
            )
