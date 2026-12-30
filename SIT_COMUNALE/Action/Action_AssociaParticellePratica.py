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
QGIS 3.44.15
VERSIONE STABILE AL 29.12.2026
===============================================================================
ASSOCIA PARTICELLE SELEZIONATE ALLA PRATICA
Azione da installare sul layer pratiche edilizie, gestisce la copia della
geometria catastale nel layer delle pratiche edilizie.
Richiede trigger nel database e la tabella di supporto Particelle_Pratica
===============================================================================
"""

from qgis.PyQt.QtWidgets import QMessageBox
from qgis.core import QgsProject, QgsFeature, Qgis
from qgis.utils import iface


# =============================================================================
# FUNZIONE MESSAGGI
# =============================================================================

def mostra_messaggio(testo, livello=Qgis.Info):

    if livello == Qgis.Critical:
        iface.messageBar().pushMessage(
            "Errore", testo, level=Qgis.Critical
        )
        QMessageBox.critical(None, "Errore", testo, QMessageBox.Ok)

    elif livello == Qgis.Warning:
        iface.messageBar().pushMessage(
            "Attenzione", testo, level=Qgis.Warning
        )
        QMessageBox.warning(None, "Attenzione", testo, QMessageBox.Ok)

    else:
        iface.messageBar().pushMessage(
            "Informazione", testo, level=Qgis.Info
        )
        QMessageBox.information(None, "Informazione", testo, QMessageBox.Ok)


# =============================================================================
# FUNZIONE PRINCIPALE
# =============================================================================

def esegui_script():

    progetto = QgsProject.instance()

    # -------------------------------------------------------------------------
    # 1. INDIVIDUAZIONE LAYER
    # -------------------------------------------------------------------------

    layers_pratiche = progetto.mapLayersByName("Pratiche edilizie")
    layers_particelle = progetto.mapLayersByName("Particelle")
    layers_associazioni = progetto.mapLayersByName("Particelle associate")

    if not layers_pratiche or not layers_particelle or not layers_associazioni:
        mostra_messaggio(
            "Impossibile individuare uno o più layer richiesti!",
            Qgis.Critical
        )
        return

    layer_pratiche = layers_pratiche[0]
    layer_particelle = layers_particelle[0]
    layer_associazioni = layers_associazioni[0]

    # -------------------------------------------------------------------------
    # 2. CONTROLLO STATO LAYER
    # -------------------------------------------------------------------------

    if not layer_pratiche.isValid() or not layer_particelle.isValid() or not layer_associazioni.isValid():
        mostra_messaggio(
            "Uno o più layer non sono validi o non sono accessibili!",
            Qgis.Critical
        )
        return

    if not layer_associazioni.isEditable():
        pass
    else:
        mostra_messaggio(
            "Il layer 'Particelle associate' è già in modalità modifica. "
            "Salva o annulla le modifiche in corso prima di procedere.",
            Qgis.Warning
        )
        return

    if not layer_associazioni.isValid() or not layer_associazioni.dataProvider().isValid():
        mostra_messaggio(
            "Il provider del layer 'Particelle associate' non è disponibile!",
            Qgis.Critical
        )
        return

    if not layer_associazioni.dataProvider().capabilities() & layer_associazioni.dataProvider().AddFeatures:
        mostra_messaggio(
            "Il provider non consente l'inserimento di nuove entità!",
            Qgis.Critical
        )
        return

    # -------------------------------------------------------------------------
    # 3. CONTROLLO SELEZIONI
    # -------------------------------------------------------------------------

    particelle_selezionate = layer_particelle.selectedFeatures()
    pratica_selezionata = layer_pratiche.selectedFeatures()

    if not particelle_selezionate:
        mostra_messaggio(
            "Devi selezionare almeno un elemento dal layer Particelle!",
            Qgis.Critical
        )
        return

    if len(pratica_selezionata) == 0:
        mostra_messaggio(
            "Devi selezionare un elemento dal layer Pratiche edilizie!",
            Qgis.Critical
        )
        return

    if len(pratica_selezionata) > 1:
        mostra_messaggio(
            "Hai selezionato più elementi dal layer Pratiche edilizie, "
            "puoi selezionarne solo uno!",
            Qgis.Critical
        )
        return

    # -------------------------------------------------------------------------
    # 4. CONTROLLO CAMPI
    # -------------------------------------------------------------------------

    campi_pratiche = layer_pratiche.fields()
    campi_particelle = layer_particelle.fields()
    campi_associazioni = layer_associazioni.fields()

    if campi_pratiche.indexFromName("id") < 0:
        mostra_messaggio(
            "Il campo 'id' non è presente nel layer Pratiche edilizie!",
            Qgis.Critical
        )
        return

    if campi_pratiche.indexFromName("num_prat") < 0 or campi_pratiche.indexFromName("anno_prat") < 0:
        mostra_messaggio(
            "Mancano i campi 'num_prat' o 'anno_prat' nel layer Pratiche edilizie!",
            Qgis.Critical
        )
        return

    indice_id_pratiche = campi_associazioni.indexFromName("id_pratiche")

    if indice_id_pratiche < 0:
        mostra_messaggio(
            "Il campo 'id_pratiche' non è presente nel layer Particelle associate!",
            Qgis.Critical
        )
        return

    # Verifica che il campo di destinazione non sia un campo generato
    campo_id_pratiche = campi_associazioni[indice_id_pratiche]

    if campo_id_pratiche.isReadOnly():
        mostra_messaggio(
            "Il campo 'id_pratiche' non è modificabile!",
            Qgis.Critical
        )
        return

    # -------------------------------------------------------------------------
    # 5. RECUPERO DATI PRATICA
    # -------------------------------------------------------------------------

    pratica = pratica_selezionata[0]

    prat_num = pratica["num_prat"]
    prat_anno = pratica["anno_prat"]
    id_pratica = pratica["id"]

    if id_pratica is None:
        mostra_messaggio(
            "L'identificativo della pratica selezionata è nullo!",
            Qgis.Critical
        )
        return

    # -------------------------------------------------------------------------
    # 6. PREPARAZIONE MAPPATURA CAMPI
    # -------------------------------------------------------------------------

    mappa_associazioni = {
        campo.name().lower(): campo.name()
        for campo in campi_associazioni
    }

    campi_comuni = []

    for campo in campi_particelle:

        nome_sorgente = campo.name()
        nome_lower = nome_sorgente.lower()

        if nome_lower in mappa_associazioni:

            nome_dest = mappa_associazioni[nome_lower]

            if nome_dest.lower() != "id_pratiche":
                campi_comuni.append(
                    (nome_sorgente, nome_dest)
                )

    if not campi_comuni:
        mostra_messaggio(
            "Non sono stati individuati campi comuni tra i due layer!",
            Qgis.Critical
        )
        return

    # -------------------------------------------------------------------------
    # 7. CONTROLLO GEOMETRIE
    # -------------------------------------------------------------------------

    tipo_geom_sorgente = layer_particelle.geometryType()
    tipo_geom_destinazione = layer_associazioni.geometryType()

    if tipo_geom_sorgente != tipo_geom_destinazione:
        mostra_messaggio(
            "I layer Particelle e Particelle associate hanno tipi "
            "di geometria differenti!",
            Qgis.Critical
        )
        return

    # -------------------------------------------------------------------------
    # 8. CONFERMA UTENTE
    # -------------------------------------------------------------------------

    risposta_finale = QMessageBox.question(
        None,
        "Conferma finale",
        f"Stai per copiare {len(particelle_selezionate)} record "
        f"dal layer 'Particelle' al layer 'Particelle associate', "
        f"associandoli alla pratica con N. {prat_num}/{prat_anno}.\n\n"
        f"Vuoi procedere?",
        QMessageBox.Yes | QMessageBox.No
    )

    if risposta_finale != QMessageBox.Yes:
        mostra_messaggio(
            "Azione interrotta dall'utente durante la conferma finale.",
            Qgis.Warning
        )
        return

    # -------------------------------------------------------------------------
    # 9. PREPARAZIONE DELLE NUOVE ENTITÀ
    # -------------------------------------------------------------------------

    nuove_entita = []

    try:

        for particella in particelle_selezionate:

            if not particella.hasGeometry() or particella.geometry().isEmpty():
                raise RuntimeError(
                    f"La particella con ID {particella.id()} "
                    "non possiede una geometria valida."
                )

            nuova_associazione = QgsFeature(campi_associazioni)

            # Copia dei campi comuni
            for nome_sorgente, nome_dest in campi_comuni:

                nuova_associazione[nome_dest] = particella[nome_sorgente]

            # Copia geometria
            nuova_associazione.setGeometry(
                particella.geometry()
            )

            # Associazione alla pratica
            nuova_associazione["id_pratiche"] = id_pratica

            nuove_entita.append(nuova_associazione)

    except Exception as errore:

        mostra_messaggio(
            "Errore durante la preparazione dei dati. "
            "Nessuna modifica è stata apportata.\n\n"
            f"Dettaglio: {str(errore)}",
            Qgis.Critical
        )
        return

    # -------------------------------------------------------------------------
    # 10. SCRITTURA CONTROLLATA
    # -------------------------------------------------------------------------

    transazione_avviata = False

    try:

        # Avvia la sessione di modifica
        if not layer_associazioni.startEditing():
            raise RuntimeError(
                "Impossibile avviare la sessione di modifica del layer."
            )

        transazione_avviata = True

        # Inserimento delle entità
        for nuova_associazione in nuove_entita:

            if not layer_associazioni.addFeature(nuova_associazione):
                raise RuntimeError(
                    "Il provider non è riuscito a inserire una delle entità."
                )

        # Conferma delle modifiche
        if not layer_associazioni.commitChanges():

            errori = "\n".join(
                layer_associazioni.commitErrors()
            )

            raise RuntimeError(
                "Il salvataggio delle modifiche non è riuscito.\n"
                f"{errori}"
            )

        transazione_avviata = False

        # ---------------------------------------------------------------------
        # 11. CONFERMA FINALE
        # ---------------------------------------------------------------------

        mostra_messaggio(
            f"Inserimento completato correttamente!\n\n"
            f"Record inseriti: {len(nuove_entita)}\n"
            f"Pratica associata: {prat_num}/{prat_anno}",
            Qgis.Info
        )

    except Exception as errore:

        # Rollback in caso di errore
        if transazione_avviata and layer_associazioni.isEditable():

            if not layer_associazioni.rollBack():

                errore_rollback = "\n".join(
                    layer_associazioni.commitErrors()
                )

                errore = (
                    f"{str(errore)}\n\n"
                    f"ATTENZIONE: anche il rollback non è riuscito.\n"
                    f"{errore_rollback}"
                )

        mostra_messaggio(
            "Operazione non completata.\n\n"
            f"Dettaglio: {str(errore)}",
            Qgis.Critical
        )


# =============================================================================
# AVVIO
# =============================================================================

esegui_script()
