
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
QGIS 3.44.15 stabile al 29.12.2026

===============================================================================
FILTRA PARTICELLE ASSOCIATE
Azione da installare nel layer Pratiche Edilizie
===============================================================================
"""

from qgis.core import QgsProject, QgsExpression
from qgis.utils import iface
from qgis.PyQt.QtWidgets import QMessageBox


# Recupera il layer
layer = QgsProject.instance().mapLayersByName("Pratiche edilizie")[0]


# Verifica la presenza di una selezione
selected_features = layer.selectedFeatures()

if not selected_features:

    iface.messageBar().pushMessage(
        "Errore",
        "Nessuna pratica selezionata!",
        level=3
    )

else:

    # Estrae i valori distinti del campo raccolta
    # Esclude i valori NULL
    raccolta_values = []

    for feature in selected_features:

        value = feature["raccolta"]

        if value is not None and value not in raccolta_values:
            raccolta_values.append(value)


    # Verifica che esistano raccolte valide
    if not raccolta_values:

        iface.messageBar().pushMessage(
            "Informazione",
            "Le pratiche selezionate non risultano associate ad altre pratiche!",
            level=1
        )

    else:

        # Se sono presenti più raccolte, chiede conferma
        if len(raccolta_values) > 1:

            msg = QMessageBox()
            msg.setIcon(QMessageBox.Question)
            msg.setWindowTitle("Selezione multipla di raccolte")

            msg.setText(
                f"Le pratiche selezionate appartengono a "
                f"{len(raccolta_values)} raccolte differenti."
            )

            msg.setInformativeText(
                "La tabella mostrerà tutte le pratiche associate "
                "a queste raccolte.\n\n"
                "Vuoi continuare?"
            )

            continua = msg.addButton(
                "Continua",
                QMessageBox.AcceptRole
            )

            annulla = msg.addButton(
                "Annulla",
                QMessageBox.RejectRole
            )

            msg.setDefaultButton(annulla)
            msg.setEscapeButton(annulla)

            msg.exec_()

            if msg.clickedButton() != continua:
                raise SystemExit


        # Costruisce l'espressione IN con valori correttamente quotati
        values_expression = ", ".join(
            QgsExpression.quotedValue(value)
            for value in raccolta_values
        )

        expression = f'"raccolta" IN ({values_expression})'


        # Verifica se il filtro restituisce risultati
        iterator = layer.getFeatures(expression)

        try:
            has_matches = next(iterator, None) is not None

        finally:
            iterator.close()


        if not has_matches:

            iface.messageBar().pushMessage(
                "Informazione",
                "Le pratiche selezionate non risultano associate "
                "ad altre pratiche!",
                level=1
            )

        else:

            # Apre una nuova tabella filtrata
            # senza modificare la selezione del layer
            iface.showAttributeTable(layer, expression)

            iface.messageBar().pushMessage(
                "Informazione",
                "Tabella aperta mostrando i record filtrati!",
                level=0
            )
