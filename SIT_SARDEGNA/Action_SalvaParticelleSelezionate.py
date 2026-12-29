# -*- coding: utf-8 -*-
"""
===============================================================================
AGis – Aldo Gessa
Automazioni e strumenti per la gestione territoriale
===============================================================================

COPYRIGHT © 2026 Aldo Gessa – Tutti i diritti riservati.

Autore: Aldo Gessa
Progetto: AGis
Anno: 2026
===============================================================================
SIT QGIS REGIONE SARDEGNA - ACTION SALVA PARTICELLE SELEZIONATE
(Layer Particelle Finder WFS e Local)
Da salvare nel file di stile Particelle_WFS.qml
29.12.2026
===============================================================================
"""

from qgis.core import QgsProject, QgsFeature
from qgis.PyQt.QtWidgets import QMessageBox


def trasferisci_particelle():

    # 1. Layer temporaneo
    layer_id = "[% @layer_id %]"

    layer_temporaneo = QgsProject.instance().mapLayer(layer_id)

    if layer_temporaneo is None or not layer_temporaneo.isValid():
        QMessageBox.critical(None, "AGis", "Layer temporaneo non valido.")
        return

    # 2. Selezione
    particelle = layer_temporaneo.selectedFeatures()

    if not particelle:
        QMessageBox.warning(
            None, "AGis",
            "Nessuna particella selezionata.\n"
            "Selezionare una o più particelle e riprovare."
        )
        return

    # 3. CRS temporaneo
    if layer_temporaneo.crs().authid() != "EPSG:7791":
        QMessageBox.warning(
            None, "AGis",
            "Il layer temporaneo non è in EPSG:7791.\n\n"
            "Scaricare nuovamente le particelle utilizzando EPSG:7791."
        )
        return

    # 4. Layer archivio
    layers = QgsProject.instance().mapLayersByName("Archivio Particelle")

    if len(layers) != 1:
        QMessageBox.critical(
            None, "AGis",
            "Impossibile individuare univocamente il layer "
            "'Archivio Particelle'."
        )
        return

    archivio = layers[0]

    if not archivio.isValid():
        QMessageBox.critical(None, "AGis", "Layer archivio non valido.")
        return

    if archivio.crs().authid() != "EPSG:7791":
        QMessageBox.critical(
            None, "AGis",
            "Il layer Archivio Particelle non è in EPSG:7791."
        )
        return

    # 5. Controllo campi obbligatori

    campi_obbligatori = {
        "LOCAL_ID",
        "NAMESPACE",
        "Etichetta",
        "NCR",
        "COD_COM",
        "SEZ",
        "FOGLIOW",
        "ALL",
        "SV",
        "MAPPALEW",
        "AREA",
        "FOGLIO",
        "ALLEGATO",
        "MAPPALE",
        "SUPCALC"
    }

    campi_temp = {
        campo.name()
        for campo in layer_temporaneo.fields()
        if campo.name().upper() != "FID"
    }

    campi_archivio = {
        campo.name()
        for campo in archivio.fields()
        if campo.name().lower() != "fid"
    }

    mancanti_temp = campi_obbligatori - campi_temp
    mancanti_archivio = campi_obbligatori - campi_archivio

    if mancanti_temp or mancanti_archivio:

        messaggio = "Struttura dei layer non compatibile.\n\n"

        if mancanti_temp:
            messaggio += (
                "Campi mancanti nel layer temporaneo:\n"
                + ", ".join(sorted(mancanti_temp))
                + "\n\n"
            )

        if mancanti_archivio:
            messaggio += (
                "Campi mancanti nell'archivio:\n"
                + ", ".join(sorted(mancanti_archivio))
            )

        QMessageBox.critical(None, "AGis", messaggio)
        return

        if "NCR" not in campi_archivio:
            QMessageBox.critical(None, "AGis", "Campo NCR non presente.")
            return

    # 6. Controllo selezione e NCR
    selezionate = {}

    for feature in particelle:
        ncr = feature["NCR"]

        if ncr is None or str(ncr).strip() == "":
            QMessageBox.warning(
                None, "AGis",
                "Una particella selezionata non ha un NCR valido."
            )
            return

        ncr = str(ncr).strip()

        if ncr in selezionate:
            QMessageBox.warning(
                None, "AGis",
                "NCR duplicato nella selezione:\n" + ncr
            )
            return

        selezionate[ncr] = feature

    # 7. Indice archivio
    archivio_ncr = {}

    for feature in archivio.getFeatures():
        ncr = feature["NCR"]

        if ncr is None or str(ncr).strip() == "":
            continue

        ncr = str(ncr).strip()

        if ncr in archivio_ncr:
            QMessageBox.critical(
                None, "AGis",
                "NCR duplicato nell'archivio:\n" + ncr
            )
            return

        archivio_ncr[ncr] = feature.id()

    # 8. Nuove e duplicate
    nuove = []
    duplicati = []

    for ncr, feature in selezionate.items():
        if ncr in archivio_ncr:
            duplicati.append((ncr, feature))
        else:
            nuove.append(feature)

    # 9. Scelta duplicati
    aggiorna = False

    if duplicati:

        finestra = QMessageBox()
        finestra.setWindowTitle("AGis - Archivio Particelle")
        finestra.setIcon(QMessageBox.Question)
        finestra.setText(
            "Particelle selezionate: {}\n"
            "Nuove: {}\n"
            "Già presenti: {}\n\n"
            "Come vuoi gestire i duplicati?".format(
                len(selezionate), len(nuove), len(duplicati)
            )
        )

        btn_aggiorna = finestra.addButton(
            "Aggiorna duplicati", QMessageBox.AcceptRole
        )
        btn_ignora = finestra.addButton(
            "Ignora duplicati", QMessageBox.DestructiveRole
        )
        btn_annulla = finestra.addButton(
            "Annulla", QMessageBox.RejectRole
        )

        finestra.setDefaultButton(btn_aggiorna)
        finestra.exec_()

        scelta = finestra.clickedButton()

        if scelta == btn_annulla or scelta is None:
            return

        if scelta == btn_aggiorna:
            aggiorna = True

    da_aggiornare = duplicati if aggiorna else []

    if not nuove and not da_aggiornare:
        QMessageBox.information(
            None, "AGis",
            "Nessuna nuova particella da trasferire.\n"
            "I duplicati sono stati ignorati."
        )
        return

    # 10. Avvio modifica
    sessione_esistente = archivio.isEditable()

    if not sessione_esistente and not archivio.startEditing():
        QMessageBox.critical(
            None, "AGis",
            "Impossibile avviare la modifica dell'archivio."
        )
        return

    archivio.beginEditCommand("Trasferimento particelle AGis")

    try:

        # Aggiornamento duplicati mediante sostituzione integrale

        for ncr, feature_temp in da_aggiornare:

            fid = archivio_ncr[ncr]

            # Eliminazione feature esistente
            if not archivio.deleteFeature(fid):
                raise Exception(
                    "Errore eliminazione duplicato NCR " + ncr
                )

            # Creazione nuova feature
            nuova = QgsFeature(archivio.fields())

            # Trasferimento attributi per nome
            for indice_dest, campo_dest in enumerate(archivio.fields()):

                nome = campo_dest.name()

                # Ignora identificativo GeoPackage
                if nome.lower() == "fid":
                    continue

                # Ignora FID del layer temporaneo
                if nome.upper() == "FID":
                    continue

                indice_temp = layer_temporaneo.fields().indexFromName(nome)

                if indice_temp >= 0:
                    nuova.setAttribute(
                        indice_dest,
                        feature_temp[indice_temp]
                    )

            # Copia geometria
            nuova.setGeometry(feature_temp.geometry())

            # Inserimento nuova feature
            if not archivio.addFeature(nuova):
                raise Exception(
                    "Errore reinserimento duplicato NCR " + ncr
                )
                
        # Inserimento nuove particelle

        for feature_temp in nuove:

            nuova = QgsFeature(archivio.fields())

            # Trasferimento attributi per nome
            for indice_dest, campo_dest in enumerate(archivio.fields()):

                nome = campo_dest.name()

                # Ignora identificativo GeoPackage
                if nome.lower() == "fid":
                    continue

                # Ignora FID temporaneo
                if nome.upper() == "FID":
                    continue

                indice_temp = layer_temporaneo.fields().indexFromName(nome)

                if indice_temp >= 0:
                    nuova.setAttribute(
                        indice_dest,
                        feature_temp[indice_temp]
                    )

            # Copia geometria
            nuova.setGeometry(feature_temp.geometry())

            # Inserimento
            if not archivio.addFeature(nuova):
                raise Exception(
                    "Errore inserimento nuova particella NCR "
                    + str(feature_temp["NCR"])
                )

        archivio.endEditCommand()

        # Salvataggio autonomo se la sessione è stata aperta dallo script
        if not sessione_esistente:

            if not archivio.commitChanges():
                errori = "\n".join(archivio.commitErrors())
                archivio.rollBack()
                raise Exception("Errore salvataggio:\n" + errori)

    except Exception as errore:

        archivio.destroyEditCommand()

        if not sessione_esistente:
            archivio.rollBack()

        QMessageBox.critical(
            None, "AGis - Errore",
            str(errore)
        )
        return

    # 11. Aggiornamento visualizzazione
    archivio.updateExtents()
    archivio.triggerRepaint()

    # 12. Resoconto
    QMessageBox.information(
        None,
        "AGis - Archivio Particelle",
        "Trasferimento completato.\n\n"
        "Selezionate: {}\n"
        "Inserite: {}\n"
        "Aggiornate: {}\n"
        "Ignorate: {}".format(
            len(selezionate),
            len(nuove),
            len(da_aggiornare),
            len(duplicati) if not aggiorna else 0
        )
    )


trasferisci_particelle()
