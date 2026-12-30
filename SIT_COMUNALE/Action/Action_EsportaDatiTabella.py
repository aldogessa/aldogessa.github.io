# -*- coding: utf-8 -*-
"""
===============================================================================
AGis – Aldo Gessa
Automazioni GIS e strumenti per la gestione territoriale
===============================================================================

COPYRIGHT © 2026 Aldo Gessa – Tutti i diritti riservati.

Autore: Aldo Gessa
Progetto: AGis
Anno: 2026

VERSIONE STABILE E FUNZIONANTE AL 27.12.2026 QGIS 3.44.15
===============================================================================
ESPORTA DATI TABELLA
(progettato per il layer Pratiche Edilizie, può funzionare su qualsiasi layer)
===============================================================================
"""

import os
import sys
import subprocess

from qgis.core import QgsVectorFileWriter, QgsProject, Qgis
from qgis.PyQt.QtWidgets import (
    QFileDialog,
    QMessageBox,
    QApplication
)
from qgis.utils import iface


# =============================================================================
# INSTALLAZIONE AUTOMATICA DELLA LIBRERIA XlsxWriter
# =============================================================================

def ensure_xlsxwriter():

    try:
        import xlsxwriter
        print(f"XlsxWriter già installato: {xlsxwriter.__version__}")
        return True

    except ImportError:
        pass

    qgis_root = os.path.dirname(os.path.dirname(sys.executable))
    python_version = f"Python{sys.version_info.major}{sys.version_info.minor}"
    python_exe = os.path.join(
        qgis_root,
        "apps",
        python_version,
        "python.exe"
    )

    print("XlsxWriter non trovato.")
    print("Python QGIS:")
    print(python_exe)

    if not os.path.isfile(python_exe):
        QMessageBox.critical(
            None,
            "Dipendenza mancante",
            "Impossibile individuare il Python utilizzato da QGIS."
        )
        return False

    iface.messageBar().pushMessage(
        "Esportazione",
        "Installazione del componente XlsxWriter in corso... Attendere.",
        level=Qgis.Info,
        duration=0
    )

    QApplication.processEvents()

    try:
        result = subprocess.run(
            [python_exe, "-m", "pip", "install", "XlsxWriter"],
            capture_output=True,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )

    except Exception as e:
        iface.messageBar().clearWidgets()

        QMessageBox.critical(
            None,
            "Installazione fallita",
            f"Impossibile avviare l'installazione di XlsxWriter.\n\n{e}"
        )
        return False

    iface.messageBar().clearWidgets()

    print("=== INSTALLAZIONE XLSXWRITER ===")
    print(result.stdout)

    if result.stderr:
        print(result.stderr)

    print("Return code:", result.returncode)

    if result.returncode != 0:
        QMessageBox.critical(
            None,
            "Installazione fallita",
            "L'installazione di XlsxWriter non è riuscita.\n\n"
            "Controlla la console Python di QGIS per i dettagli."
        )
        return False

    try:
        import xlsxwriter

        print("XlsxWriter installato correttamente.")
        print("Versione:", xlsxwriter.__version__)
        print("Percorso:", xlsxwriter.__file__)

        return True

    except ImportError as e:
        QMessageBox.critical(
            None,
            "Errore",
            "XlsxWriter è stato installato ma QGIS non riesce "
            "a importarlo.\n\n"
            "RIAVVIA QGIS PER COMPLETARE L'INSTALLAZIONE.\n\n"
            f"{e}"
        )
        return False


# =============================================================================
# INDIVIDUAZIONE DEL LAYER ASSOCIATO ALL'AZIONE
# =============================================================================

layer_id = "[% @layer_id %]"

project = QgsProject.instance()
layer = project.mapLayer(layer_id)

if layer is None:

    QMessageBox.critical(
        None,
        "Errore",
        "Impossibile individuare il layer associato all'azione."
    )

else:

    # Verifica e installazione della libreria necessaria
    if not ensure_xlsxwriter():
        pass

    else:

        import xlsxwriter

        selected_features = layer.selectedFeatureCount()

        # =====================================================================
        # SCELTA DEGLI ELEMENTI DA ESPORTARE
        # =====================================================================

        only_selected = None

        if selected_features > 0:

            msg = QMessageBox()
            msg.setIcon(QMessageBox.Question)
            msg.setWindowTitle("Esportazione dati")
            msg.setText(
                f"Sono presenti {selected_features} elementi selezionati."
            )
            msg.setInformativeText(
                "Come desideri procedere?\n\n"
                "Puoi esportare esclusivamente gli elementi selezionati "
                "oppure l'intera tabella."
            )

            solo_selezionati = msg.addButton(
                "Solo selezionati",
                QMessageBox.AcceptRole
            )

            intera_tabella = msg.addButton(
                "Intera tabella",
                QMessageBox.DestructiveRole
            )

            annulla = msg.addButton(
                "Annulla",
                QMessageBox.RejectRole
            )

            msg.setDefaultButton(solo_selezionati)
            msg.setEscapeButton(annulla)
            msg.exec_()

            scelta = msg.clickedButton()

            if scelta == solo_selezionati:
                only_selected = True

            elif scelta == intera_tabella:
                only_selected = False

        else:

            msg = QMessageBox()
            msg.setIcon(QMessageBox.Warning)
            msg.setWindowTitle("Nessuna selezione")
            msg.setText("Non hai selezionato nessun elemento.")
            msg.setInformativeText(
                "Continuando, verrà esportata l'intera tabella, "
                "comprensiva di tutti i suoi elementi.\n\n"
                "Vuoi procedere?"
            )

            continua = msg.addButton(
                "Continua",
                QMessageBox.YesRole
            )

            annulla = msg.addButton(
                "Annulla",
                QMessageBox.RejectRole
            )

            msg.setDefaultButton(annulla)
            msg.setEscapeButton(annulla)
            msg.exec_()

            if msg.clickedButton() == continua:
                only_selected = False

        # =====================================================================
        # ESPORTAZIONE
        # =====================================================================

        if only_selected is None:

            iface.messageBar().pushMessage(
                "Informazione",
                "Esportazione annullata dall'utente.",
                level=1
            )

        else:

            save_path, selected_filter = QFileDialog.getSaveFileName(
                None,
                "Esporta dati",
                "",
                "Excel (*.xlsx);;Shapefile (*.shp);;GeoJSON (*.geojson);;CSV (*.csv);;Tutti i file (*.*)"
            )

            if save_path:

                if selected_filter == "Excel (*.xlsx)":

                    try:
                        workbook = xlsxwriter.Workbook(save_path)
                        worksheet = workbook.add_worksheet(layer.name())

                        fields = layer.fields()
                        headers = [field.name() for field in fields]

                        # Scrivi intestazioni
                        for col, header in enumerate(headers):
                            worksheet.write(0, col, header)

                        # Scrivi dati
                        features = (
                            layer.selectedFeatures()
                            if only_selected
                            else layer.getFeatures()
                        )

                        for row_idx, feature in enumerate(features, start=1):
                            for col_idx, attr in enumerate(headers):
                                value = feature[attr]

                                if value is None:
                                    worksheet.write(row_idx, col_idx, "")

                                elif isinstance(value, (int, float, str)):
                                    worksheet.write(row_idx, col_idx, value)

                                else:
                                    worksheet.write(
                                        row_idx,
                                        col_idx,
                                        str(value)
                                    )

                        workbook.close()

                        iface.messageBar().pushMessage(
                            "Informazione",
                            f"Dati esportati in {save_path} con successo!",
                            level=0
                        )

                    except Exception as e:

                        iface.messageBar().pushMessage(
                            "Errore",
                            f"Errore durante l'esportazione in Excel: {str(e)}",
                            level=3
                        )

                elif selected_filter == "Shapefile (*.shp)":

                    directory = os.path.dirname(save_path)
                    base_name = os.path.splitext(
                        os.path.basename(save_path)
                    )[0]

                    shapefile_path = os.path.join(
                        directory,
                        base_name + ".shp"
                    )

                    options = QgsVectorFileWriter.SaveVectorOptions()
                    options.driverName = "ESRI Shapefile"
                    options.fileEncoding = "utf-8"
                    options.onlySelectedFeatures = only_selected

                    context = project.transformContext()

                    error = QgsVectorFileWriter.writeAsVectorFormatV3(
                        layer,
                        shapefile_path,
                        context,
                        options
                    )

                    if error[0] == QgsVectorFileWriter.NoError:

                        iface.messageBar().pushMessage(
                            "Informazione",
                            f"Dati esportati in Shapefile nella directory "
                            f"{directory} con successo!",
                            level=0
                        )

                    else:

                        iface.messageBar().pushMessage(
                            "Errore",
                            f"Errore durante l'esportazione in Shapefile: "
                            f"Codice errore {error[0]}.",
                            level=3
                        )

                else:

                    options = QgsVectorFileWriter.SaveVectorOptions()

                    options.driverName = (
                        "CSV"
                        if selected_filter == "CSV (*.csv)"
                        else "GeoJSON"
                    )

                    options.fileEncoding = "utf-8"
                    options.onlySelectedFeatures = only_selected

                    context = project.transformContext()

                    error = QgsVectorFileWriter.writeAsVectorFormatV3(
                        layer,
                        save_path,
                        context,
                        options
                    )

                    if error[0] == QgsVectorFileWriter.NoError:

                        iface.messageBar().pushMessage(
                            "Informazione",
                            f"Dati esportati con successo in {save_path}!",
                            level=0
                        )

                    else:

                        iface.messageBar().pushMessage(
                            "Errore",
                            f"Errore durante l'esportazione "
                            f"({options.driverName}): "
                            f"Codice errore {error[0]}.",
                            level=3
                        )

            else:

                iface.messageBar().pushMessage(
                    "Informazione",
                    "Esportazione annullata dall'utente.",
                    level=1
                )
