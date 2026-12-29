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
SIT QGIS REGIONE SARDEGNA - ACTION ANALISI URBANISTICA POLIGONO
29.12.2026
===============================================================================
"""

from qgis.PyQt.QtWidgets import (
    QMessageBox,
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QPushButton,
    QHeaderView,
    QApplication,
    QFrame,
    QWidget,
    QProgressBar,
    QFileDialog
)

from qgis.PyQt.QtCore import (
    QVariant,
    QUrl,
    Qt
)

from qgis.PyQt.QtGui import QPixmap, QDesktopServices, QColor

from qgis.PyQt.QtNetwork import (
    QNetworkAccessManager,
    QNetworkRequest
)

from qgis.core import (
    QgsProject,
    QgsFeature,
    QgsField,
    QgsVectorLayer,
    QgsWkbTypes,
    QgsVariantUtils,
    QgsFeatureRequest,
    QgsCoordinateTransform,
    QgsGeometry,
    Qgis
)

from qgis.gui import QgsHighlight
from qgis.utils import iface

import processing
import os
import re

import sys
import subprocess

# ============================================================
# CONTROLLO / INSTALLAZIONE PYTHON-DOCX
# ============================================================

def ensure_python_docx():

    try:

        import docx

        print(
            f"python-docx già installato: {docx.__version__}"
        )

        return True

    except ImportError:

        pass


    # --------------------------------------------------------
    # Ricava il vero Python utilizzato da QGIS
    # --------------------------------------------------------

    qgis_root = os.path.dirname(
        os.path.dirname(
            sys.executable
        )
    )

    python_version = (
        f"Python{sys.version_info.major}{sys.version_info.minor}"
    )

    python_exe = os.path.join(
        qgis_root,
        "apps",
        python_version,
        "python.exe"
    )


    print(
        "python-docx non trovato."
    )

    print(
        "Python QGIS:"
    )

    print(
        python_exe
    )


    if not os.path.isfile(
        python_exe
    ):

        QMessageBox.critical(
            None,
            "Dipendenza mancante",
            "Impossibile individuare il Python utilizzato da QGIS."
        )

        return False


    # --------------------------------------------------------
    # Installazione automatica
    # --------------------------------------------------------

    iface.messageBar().pushMessage(
        "CDU",
        "Installazione del componente python-docx in corso... Attendere.",
        level=Qgis.Info,
        duration=0
    )


    QApplication.processEvents()


    try:

        result = subprocess.run(
            [
                python_exe,
                "-m",
                "pip",
                "install",
                "python-docx"
            ],
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW
        )


    except Exception as e:

        QMessageBox.critical(
            None,
            "Installazione fallita",
            f"Impossibile avviare l'installazione di python-docx.\n\n{e}"
        )

        return False


    iface.messageBar().clearWidgets()


    # --------------------------------------------------------
    # Verifica risultato pip
    # --------------------------------------------------------

    print(
        "=== INSTALLAZIONE PYTHON-DOCX ==="
    )

    print(
        result.stdout
    )


    if result.stderr:

        print(
            result.stderr
        )


    print(
        "Return code:",
        result.returncode
    )


    if result.returncode != 0:

        QMessageBox.critical(
            None,
            "Installazione fallita",
            "L'installazione di python-docx non è riuscita.\n\n"
            "Controlla la console Python di QGIS per i dettagli."
        )

        return False


    # --------------------------------------------------------
    # Verifica finale
    # --------------------------------------------------------

    try:

        import docx

        print(
            "python-docx installato correttamente."
        )

        print(
            "Versione:",
            docx.__version__
        )

        print(
            "Percorso:",
            docx.__file__
        )

        return True


    except ImportError as e:

        QMessageBox.critical(
            None,
            "Errore",
            "python-docx è stato installato ma QGIS non riesce a importarlo "
            "RIAVVIA QGIS PER TERMINARE L'INSTALLAZIONE DELL'AZIONE CDU.\n\n"
            f"{e}"
        )

        return False

def run_analysis():

    progress_dialog = None
    error_dialog_shown = False

    try:
        
        # ----------------------------------------------------
        # Controllo iniziale dipendenza python-docx
        # ----------------------------------------------------

        if not ensure_python_docx():
            return

        # ============================================================
        # MEMORIA TEMPORANEA DEL DIALOGO
        # VALIDA SOLTANTO PER LA SESSIONE CORRENTE DI QGIS
        # ============================================================

        if not hasattr(iface, "_agis_cdu_geometry"):
            iface._agis_cdu_geometry = None

        # ============================================================
        # CHIUSURA DEL PRECEDENTE DIALOGO
        # ============================================================

        previous_dialog = getattr(
            iface,
            "_agis_cdu_dialog",
            None
        )

        if previous_dialog is not None:
            previous_dialog.close()

        iface._agis_cdu_dialog = None

        # ============================================================
        # DATI DELLA FEATURE CORRENTE
        # ============================================================

        fid_val = '[% "fid" %]'
        layer_id = "[% @layer_id %]"

        project = QgsProject.instance()

        # ============================================================
        # IDENTIFICAZIONE DEL LAYER DI PARTENZA
        # ============================================================

        source_layer = project.mapLayer(layer_id)

        if not source_layer:

            error_dialog_shown = True

            QMessageBox.critical(
                iface.mainWindow(),
                "AGis - Analisi urbanistica",
                "Impossibile individuare il layer di partenza."
            )

            raise Exception("Layer di partenza non trovato")

        # ============================================================
        # CONTROLLO GEOMETRIA POLIGONALE
        # ============================================================

        if (
            QgsWkbTypes.geometryType(source_layer.wkbType())
            != QgsWkbTypes.PolygonGeometry
        ):

            error_dialog_shown = True

            QMessageBox.critical(
                iface.mainWindow(),
                "AGis - Analisi urbanistica",
                "Il layer di partenza deve essere poligonale."
            )

            raise Exception("Il layer di partenza non è poligonale")

        # ============================================================
        # FINESTRA DI ATTESA AGIS
        # ============================================================

        progress_dialog = QDialog(iface.mainWindow())

        progress_dialog.setWindowTitle(
            "AGis - Analisi urbanistica"
        )

        progress_dialog.setWindowFlags(
            Qt.Dialog |
            Qt.WindowTitleHint |
            Qt.CustomizeWindowHint |
            Qt.WindowStaysOnTopHint
        )

        progress_dialog.setWindowModality(Qt.NonModal)
        progress_dialog.setFixedSize(340, 115)

        progress_layout = QVBoxLayout(progress_dialog)

        progress_layout.setContentsMargins(20, 15, 20, 15)
        progress_layout.setSpacing(12)

        progress_label = QLabel(
            "Elaborazione delle intersezioni territoriali..."
        )

        progress_label.setAlignment(Qt.AlignCenter)
        progress_layout.addWidget(progress_label)

        progress_bar = QProgressBar()
        progress_bar.setRange(0, 0)
        progress_bar.setTextVisible(False)
        progress_bar.setFixedHeight(12)

        progress_layout.addWidget(progress_bar)

        progress_dialog.show()
        progress_dialog.raise_()

        QApplication.processEvents()

        # ============================================================
        # CERCA IL CAMPO FID
        # ============================================================

        fid_field = next(
            (
                name
                for name in source_layer.fields().names()
                if name.lower() == "fid"
            ),
            None
        )

        if not fid_field:

            error_dialog_shown = True

            progress_dialog.hide()
            QApplication.processEvents()

            QMessageBox.critical(
                iface.mainWindow(),
                "AGis - Analisi urbanistica",
                "Nel layer di partenza non è presente "
                "il campo 'fid'."
            )

            raise Exception("Campo fid non trovato")

        # ============================================================
        # CERCA LA FEATURE CORRENTE
        #
        # L'azione opera esclusivamente sull'elemento corrente.
        # Le selezioni del layer non vengono considerate.
        # ============================================================

        clicked_feature = None

        for feature in source_layer.getFeatures():

            value = feature[fid_field]

            if str(value).strip() == str(fid_val).strip():

                clicked_feature = feature
                break

        if clicked_feature is None:

            error_dialog_shown = True

            progress_dialog.hide()
            QApplication.processEvents()

            QMessageBox.critical(
                iface.mainWindow(),
                "AGis - Analisi urbanistica",
                "L'elemento richiamato dall'azione "
                "non è stato trovato nel layer."
            )

            raise Exception("Feature non trovata")

        # ============================================================
        # GEOMETRIA DI PARTENZA
        # ============================================================

        parcel_geometry = QgsGeometry(
            clicked_feature.geometry()
        )

        if (
            parcel_geometry.isNull()
            or parcel_geometry.isEmpty()
        ):

            raise Exception(
                "L'elemento selezionato non contiene "
                "una geometria valida."
            )

        # ============================================================
        # CALCOLO SUPERFICIE DEL POLIGONO DI PARTENZA
        #
        # Il layer utilizza il CRS metrico EPSG:7791.
        # ============================================================

        source_area = parcel_geometry.area()

        if source_area <= 0:

            raise Exception(
                "La superficie del poligono di partenza "
                "è nulla o non valida."
            )

        # ============================================================
        # EVIDENZIAZIONE DEL PERIMETRO
        # ============================================================

        canvas = iface.mapCanvas()

        highlight = QgsHighlight(
            canvas,
            clicked_feature.geometry(),
            source_layer
        )

        highlight.setColor(QColor(255, 0, 0))
        highlight.setFillColor(QColor(255, 0, 0, 0))
        highlight.setWidth(2)
        highlight.show()

        # ============================================================
        # LAYER TEMATICI CONFIGURATI TRAMITE ID QGIS
        # ============================================================

        THEMATIC_IDS = [
        "T000101_LIMITI_AMMINISTRATIVI_862cc9d2_66cc_4a2d_ada2_6c398239e91d",
        "T010101_PUC_SARROCH_e4549919_4220_428f_9590_58854900887a",
        "T020101_RETICOLO_IDROGRAFICO_a14d1f97_5ed8_43d6_9b17_8f57475f5c4f",
        "T020301_PERICOLOSITA_IDRAULICA_c233f090_dbc7_486c_a50f_33c882f433c9",
        "T020401_PERICOLOSITA_DA_FRANA_c285190e_d216_48f2_b098_99f13ff262ac",
        "T020501_RISCHIO_IDRAULICO_eedc6cd2_cf75_4590_8990_d930b2126f6d",
        "T020601_RISCHIO_FRANA_c40ff88d_14be_4a7f_b619_5052960a59a0",
        "T030101_AREE_INCENDIATE_6d09af98_a4d3_445f_ae7a_3a75778f3881",
        "T040101_SIC_ZSC_3b17d12e_a5e9_49ee_a68f_46565ee65585",
        "T040201_ZPS_fc97f9fe_1c75_4bdf_ba71_97831591046b",
        "T040301_AREE_MARINE_PROTETTE_2d48e3e7_afec_468b_a2de_1cbd73757e19",
        "T040401_PARCHI_NAZIONALI_a98b83dc_8da4_43f1_8d2e_9575b64683d5",
        "T040501_PARCHI_REGIONALI_680da046_4f39_48fd_951f_851c43f3f238",
        "T040601_AREE_RIN_e724aec2_02f5_4e9b_9054_52b77e1e1238",
        "T040701_MONUMENTI_NATURALI_3d3a1637_b09e_4cd4_8ab1_3b69d00b485b",
        "T040801_IBA_8ea0a350_f313_4879_8638_0bedce012498",
        "T041001_OASI_PROT_FAUN_ISTITUITE_ee32512b_1489_4395_af05_c804a849729b",
        "T041101_OASI_PROT_FAUN_PROPOSTE_868fa905_eef4_44bf_9bb5_e8d39bc4ff79",
        "T050101_FASCIA300MT_BATTIGIA_MARINA_d55834a1_f6a7_498c_b2c6_2f25e19a7ee2",
        "T050301_FASCIA_150MT_ACQUE_PUBBLICHE_41a7af80_eee5_4acb_ba2c_a559184fc286",
        "T050401_FASCIA_300MT_LAGHI_df640a1a_29c6_4afa_82f6_071b916f83b7",
        "T050401_MONTAGNE_OLTRE_1200MT_7bd19bcc_f043_4584_8f2d_a308fa0cdc0f",
        "T050601_PARCHI_RISERVE_e459f7d7_9a71_494d_a57f_1a98042dcf99",
        "T050701_ZONE_UMIDE_DPR_448_1976_b2002599_9a8d_4a3c_a5d6_3bf3702278af",
        "T050801_VULCANI_6c2cdc62_f23a_4444_8c61_039a872ebf43",
        "T050901_ZONE_INT_ARCHEOLOGICO_00fae49a_7ee4_4f7a_b3d4_3d025bb7ba65",
        "T051001_USI_CIVICI_ccace746_e51d_49c3_a20e_75864cc19b76",
        "T051101_FORESTE_BOSCHI_4d42591d_0aa1_4885_a354_197ae9e676f2",
        "T060201_AREE_NOT_INTERESSE_PUBBL_154ec4fa_34d3_4612_8d32_f765d4757fbc",
        "T070101_AMBITI_DI_PAESAGGIO_9f8f714c_9b0e_4d75_86dc_e885d2182d30",
        "T070201_FASCIA_COSTIERA_77b1721b_9581_4095_a4b1_bd71f62ff0f4",
        "T070301_SISTE_BAIE_PROMONTORI_84c048be_df95_46f2_8ccd_adc9fe6bde7a",
        "T100101_CAMPI_DUNARI_SIST_SPIAGGIA_f6884c3d_b501_45d9_a551_d848536abbde",
        "T110101_AREE_ROCC_AREE900_d78945c2_a5b6_43f2_b30d_36668c66fcad",
        "T140101_LAGHI_INVASI_STAGNI_8da0d93a_873d_437d_b5c5_31bc123e2506",
        "T140201_FASCIA300_LAGHI_INVASI_STAGNI_6be5312d_f592_47ef_ae44_c7a6e4b8f735",
        "T140301_ZONE_UMIDE_COSTIERE_3768a721_b422_4b4e_972a_285694106696",
        "T150201_FASCIA_150_MT_FIUMI_MAPPATI_108c671b_42bc_42a0_a22d_3d0648e41e25",
        "T160101_AREE_NOT_INT_FAUNISTICO_cf1d7d14_7f3d_4e3f_b8b8_b78433e651dd",
        "T160201_AREE_NOT_INT_BOTANISO_d93afb5e_f2b9_4a18_a925_4466de90bc29",
        "T071701_PARCHI_AREE_PROTETTE_NAZ_REG_f7ece19f_5ff4_4215_b88d_c70b056a060a",
        "T071801_AREA_BOSCATA_07917007_d9d3_4cf9_b891_0fc498523c39",
        "T074001_CENTRO_MATRICE_6457a7fb_7357_4b8c_b62b_641c64ac591c",
        "T072201_BENI_PAESAGGISTICI_TIPIZZATI_AREALI_df0d5437_a746_4718_b25c_687a535bff16",
        "T072401_AREE_ORGANIZZAZIONE_MINERARIA_f3ba6730_0d3f_4766_b8de_24a9634afaee",
        "T072501_AREE_BONIFICA_PPR_5e06bb28_e0e5_4e80_888e_4d32a7a980fb",
        "T072601_AREE_BONIFICA_AGG_e0a3ff05_ba7f_4486_b71b_246d59bcb1aa",
        "T072701_SALINE_STORICHE_b68919fe_9d91_44f7_882c_99973c17a157",
        "T072801_PARCO_GEOMINERARIO_PPR_93fd4162_7379_4c06_9d10_208d5a07d308",
        "T072901_PARCO_GEOMINERARIO_AGG_304c52ab_68be_4e97_aeb8_82f3b08734fd",
        "T073101_AREE_SIC_PPR_68ed998c_4eef_4a56_b164_ee57ce394b43",
        "T073201_AREE_ZPS_PPR_01fdb08f_ff9a_4e84_9a1b_9367d4487621",
        "T073301_SISTEMA_REGIONALE_PARCHI_69608cb3_a262_411a_9098_171869c37736",
        "T073401_OASI_PROTEZIONE_FAUNISTICA_PPR_ba81ccc5_2ea7_45f3_acfb_a50512f8bbbd",
        "T073501_AREE_GEST_SPEC_ENTE_FORESTE_cf029b01_8c03_49d1_96bb_bf2bb96f8e17",
        "T073601_SITI_INQUINATI_7d29529a_63f9_4c48_b86d_2164a7114ae9",
        "T073701_AREE_MINERARIE_DISMESSE_7ce02d2c_7847_4755_b6b8_8e87fdcead17",
        "T073801_DISCARICHE_e72bbf43_9bd3_42b5_991f_8eced8b16934",
        "T073901_SCAVI_79bef876_dec0_4052_9111_0246e495597a",
        "T075301_AREE_PARCHI_EOLICI_72988bf6_0b9d_44ae_b16d_503d377670a9",
        "T074101_COMP_PAESAGGIO_INSEDIATIVE_d0919606_416c_4da8_a0d9_6ff4bce23a9f",
        "T074201_GRANDI_AREE_INDUSTRIALI_869869cc_31a5_47fa_9252_c90a8ab20a2a",
        "T074301_COMPONENTI_PAESAGGIO_AMBIENTALI_b3dd21ec_e180_463c_a592_ae399f38f1c3",
        "T080101_VINCOLI_IDROGEOLOGICI_FORESTALI_9d999d2e_6468_468c_80a7_a8d2a35a1432"
    ]

        selected_layers = []

        for thematic_id in THEMATIC_IDS:

            layer = project.mapLayer(thematic_id)

            if not layer:

                error_dialog_shown = True

                progress_dialog.hide()
                QApplication.processEvents()

                QMessageBox.critical(
                    iface.mainWindow(),
                    "AGis - Analisi urbanistica",
                    "Layer tematico non trovato.\n\n"
                    "ID layer:\n" + thematic_id
                )

                raise Exception(
                    "Layer tematico non trovato: " + thematic_id
                )

            selected_layers.append(layer)

        # ============================================================
        # CREA LAYER TEMPORANEO CON LA SOLA GEOMETRIA DI PARTENZA
        #
        # Gli attributi originali non vengono trasferiti.
        # Viene mantenuto soltanto FK_SRC come riferimento interno.
        # ============================================================

        geom_string = QgsWkbTypes.displayString(
            source_layer.wkbType()
        )

        temp_uri = (
            geom_string
            + "?crs="
            + source_layer.crs().authid()
        )

        single_parcel = QgsVectorLayer(
            temp_uri,
            "Geometria di analisi",
            "memory"
        )

        if not single_parcel.isValid():

            raise Exception(
                "Impossibile creare il layer temporaneo "
                "della geometria di partenza."
            )

        single_parcel.dataProvider().addAttributes([
            QgsField("FK_SRC", QVariant.Int)
        ])

        single_parcel.updateFields()

        new_feature = QgsFeature(
            single_parcel.fields()
        )

        new_feature.setGeometry(
            clicked_feature.geometry()
        )

        try:
            fk_src_value = int(fid_val)
        except Exception:
            fk_src_value = None

        new_feature.setAttributes([
            fk_src_value
        ])

        single_parcel.dataProvider().addFeature(
            new_feature
        )

        single_parcel.updateExtents()

        # ============================================================
        # FILTRO SPAZIALE
        # ESTRAZIONE DELLE SOLE GEOMETRIE TEMATICHE PERTINENTI
        # ============================================================

        filtered_layers = []

        for thematic_layer in selected_layers:

            if not thematic_layer.isValid():

                raise Exception(
                    "Layer tematico non valido: "
                    + thematic_layer.name()
                )

            # --------------------------------------------------------
            # TRASFORMAZIONE DELLA GEOMETRIA NEL CRS DEL TEMATISMO
            # --------------------------------------------------------

            thematic_parcel_geometry = QgsGeometry(
                parcel_geometry
            )

            if source_layer.crs() != thematic_layer.crs():

                transform = QgsCoordinateTransform(
                    source_layer.crs(),
                    thematic_layer.crs(),
                    project
                )

                thematic_parcel_geometry.transform(
                    transform
                )

            # --------------------------------------------------------
            # FILTRO SPAZIALE SUL PROVIDER
            # --------------------------------------------------------

            request = QgsFeatureRequest()

            request.setFilterRect(
                thematic_parcel_geometry.boundingBox()
            )

            # --------------------------------------------------------
            # LAYER TEMPORANEO CON STRUTTURA DEL TEMATISMO
            # --------------------------------------------------------

            geometry_type = QgsWkbTypes.displayString(
                thematic_layer.wkbType()
            )

            filtered_layer = QgsVectorLayer(
                geometry_type,
                "ANALISI_" + thematic_layer.name(),
                "memory"
            )

            filtered_layer.setCrs(
                thematic_layer.crs()
            )

            provider = filtered_layer.dataProvider()

            provider.addAttributes(
                thematic_layer.fields()
            )

            filtered_layer.updateFields()

            # --------------------------------------------------------
            # RECUPERA I CANDIDATI E VERIFICA L'INTERSEZIONE
            # --------------------------------------------------------

            features_to_add = []

            for source_feature in thematic_layer.getFeatures(request):

                source_geometry = source_feature.geometry()

                if (
                    source_geometry.isNull()
                    or source_geometry.isEmpty()
                ):
                    continue

                if not source_geometry.intersects(
                    thematic_parcel_geometry
                ):
                    continue

                new_feature = QgsFeature(
                    filtered_layer.fields()
                )

                new_feature.setGeometry(
                    source_geometry
                )

                new_feature.setAttributes(
                    source_feature.attributes()
                )

                features_to_add.append(
                    new_feature
                )

            if features_to_add:

                provider.addFeatures(
                    features_to_add
                )

            filtered_layer.updateExtents()

            filtered_layers.append(
                filtered_layer
            )

            QApplication.processEvents()

        # ============================================================
        # NORMALIZZAZIONE Z / M
        # ============================================================

        normalized_layers = []

        for thematic_layer in filtered_layers:

            wkb_type = thematic_layer.wkbType()

            has_z = QgsWkbTypes.hasZ(wkb_type)
            has_m = QgsWkbTypes.hasM(wkb_type)

            # I layer già 2D vengono utilizzati direttamente.
            if not has_z and not has_m:

                normalized_layers.append(
                    thematic_layer
                )

                QApplication.processEvents()

                continue

            try:

                result = processing.run(
                    "native:dropmzvalues",
                    {
                        "INPUT": thematic_layer,
                        "DROP_M_VALUES": True,
                        "DROP_Z_VALUES": True,
                        "OUTPUT": "TEMPORARY_OUTPUT"
                    }
                )

                normalized_layer = result["OUTPUT"]

                if not normalized_layer:

                    raise Exception(
                        "L'algoritmo non ha restituito un layer."
                    )

                normalized_wkb = normalized_layer.wkbType()

                if (
                    QgsWkbTypes.hasZ(normalized_wkb)
                    or QgsWkbTypes.hasM(normalized_wkb)
                ):

                    raise Exception(
                        "Il layer risultante contiene ancora Z o M."
                    )

                normalized_layers.append(
                    normalized_layer
                )

                QApplication.processEvents()

            except Exception as e:

                error_dialog_shown = True

                progress_dialog.hide()
                QApplication.processEvents()

                QMessageBox.critical(
                    iface.mainWindow(),
                    "AGis - Analisi urbanistica",
                    "Errore durante l'eliminazione "
                    "dei valori Z/M dal layer:\n\n"
                    + thematic_layer.name()
                    + "\n\n"
                    + str(e)
                )

                raise

        # ============================================================
        # MERGE DEI LAYER TEMATICI FILTRATI E NORMALIZZATI
        # ============================================================

        try:

            merged = processing.run(
                "native:mergevectorlayers",
                {
                    "LAYERS": normalized_layers,
                    "CRS": source_layer.crs().authid(),
                    "OUTPUT": "TEMPORARY_OUTPUT"
                }
            )["OUTPUT"]

        except Exception as e:

            error_dialog_shown = True

            progress_dialog.hide()
            QApplication.processEvents()

            QMessageBox.critical(
                iface.mainWindow(),
                "AGis - Analisi urbanistica",
                "Errore nella fusione dei layer tematici:\n\n"
                + str(e)
            )

            raise

        # ============================================================
        # INTERSEZIONE CON LA GEOMETRIA DI PARTENZA
        # ============================================================

        try:

            inter = processing.run(
                "native:intersection",
                {
                    "INPUT": single_parcel,
                    "OVERLAY": merged,
                    "OUTPUT": "TEMPORARY_OUTPUT"
                }
            )["OUTPUT"]

        except Exception as e:

            error_dialog_shown = True

            progress_dialog.hide()
            QApplication.processEvents()

            QMessageBox.critical(
                iface.mainWindow(),
                "AGis - Analisi urbanistica",
                "Errore durante l'intersezione:\n\n"
                + str(e)
            )

            raise

        # ============================================================
        # AGGIUNGE I CAMPI PERCENT E PERCENT_V
        # ============================================================

        field_names_upper = [
            name.upper()
            for name in inter.fields().names()
        ]

        fields_to_add = []

        if "PERCENT" not in field_names_upper:

            fields_to_add.append(
                QgsField("PERCENT", QVariant.Int)
            )

        if "PERCENT_V" not in field_names_upper:

            fields_to_add.append(
                QgsField("PERCENT_V", QVariant.String)
            )

        if fields_to_add:

            if not inter.dataProvider().addAttributes(fields_to_add):

                raise Exception(
                    "Impossibile aggiungere i campi PERCENT e PERCENT_V."
                )

            inter.updateFields()

        # ------------------------------------------------------------
        # INDIVIDUAZIONE INDICI DEI CAMPI
        # ------------------------------------------------------------

        percent_field = next(
            name
            for name in inter.fields().names()
            if name.upper() == "PERCENT"
        )

        percent_v_field = next(
            name
            for name in inter.fields().names()
            if name.upper() == "PERCENT_V"
        )

        percent_index = inter.fields().indexFromName(
            percent_field
        )

        percent_v_index = inter.fields().indexFromName(
            percent_v_field
        )

        # ------------------------------------------------------------
        # MODALITÀ MODIFICA
        # ------------------------------------------------------------

        if not inter.startEditing():

            raise Exception(
                "Impossibile avviare la modifica del layer delle intersezioni."
            )

        # ------------------------------------------------------------
        # CALCOLO PERCENTUALE
        # ------------------------------------------------------------

        for feature in inter.getFeatures():

            intersection_area = feature.geometry().area()

            if source_area > 0:

                percent = round(
                    intersection_area / source_area * 100
                )

            else:

                percent = 0

            percent_v = (
                "<1"
                if percent == 0
                else str(percent)
            )

            inter.changeAttributeValue(
                feature.id(),
                percent_index,
                percent
            )

            inter.changeAttributeValue(
                feature.id(),
                percent_v_index,
                percent_v
            )

        # ------------------------------------------------------------
        # CONFERMA MODIFICHE
        # ------------------------------------------------------------

        if not inter.commitChanges():

            raise Exception(
                "Errore durante il salvataggio dei campi percentuali:\n\n"
                + "\n".join(inter.commitErrors())
            )
        # ============================================================
        # ESTRAZIONE RECORD
        # ============================================================

        records = []

        def get_field_value(
            feature,
            layer,
            field_name
        ):

            if field_name in layer.fields().names():

                value = feature[field_name]

                if value is None:
                    return ""

                return str(value)

            return ""

        inter_field_names = set(
            inter.fields().names()
        )

        # ============================================================
        # ESTRAZIONE COLLEGAMENTI
        # ============================================================

        def extract_feature_links(feature):

            """
            Estrae i collegamenti documentali della singola intersezione.

            Supporta anche più URL e descrizioni su righe separate.
            """

            links = []
            seen = set()

            def clean_link_value(value):

                try:

                    if QgsVariantUtils.isNull(value):
                        return ""

                except Exception:
                    pass

                if value is None:
                    return ""

                text = str(value).strip()

                if text.lower() in (
                    "null",
                    "<null>",
                    "none",
                    "<none>"
                ):
                    return ""

                return text

            for suffix in "ABCDEFG":

                link_field = "LINK_" + suffix
                desc_field = "DESLINK_" + suffix

                if (
                    link_field not in inter_field_names
                    or desc_field not in inter_field_names
                ):
                    continue

                link_value = clean_link_value(
                    feature[link_field]
                )

                desc_value = clean_link_value(
                    feature[desc_field]
                )

                if not link_value or not desc_value:
                    continue

                link_lines = [
                    value.strip()
                    for value in link_value.splitlines()
                    if value.strip()
                ]

                desc_lines = [
                    value.strip()
                    for value in desc_value.splitlines()
                    if value.strip()
                ]

                if not link_lines or not desc_lines:
                    continue

                # Una sola descrizione può accompagnare più URL.
                if len(desc_lines) == 1 and len(link_lines) > 1:
                    desc_lines = desc_lines * len(link_lines)

                for url_value, description in zip(
                    link_lines,
                    desc_lines
                ):

                    pair = (
                        url_value,
                        description
                    )

                    if pair in seen:
                        continue

                    seen.add(pair)

                    links.append({
                        "url": url_value,
                        "description": description
                    })

            return links

        # ============================================================
        # COSTRUZIONE RECORD
        # SOLTANTO ATTRIBUTI DEI LAYER TEMATICI
        # ============================================================

        for feature in inter.getFeatures():

            rec = {

                "tema": get_field_value(
                    feature,
                    inter,
                    "TEMA"
                ),

                "zona": get_field_value(
                    feature,
                    inter,
                    "ZONA"
                ),

                "dettaglio": get_field_value(
                    feature,
                    inter,
                    "DETTAGLIO"
                ),

                "norme": get_field_value(
                    feature,
                    inter,
                    "NORME"
                ),

                "percent_v": get_field_value(
                    feature,
                    inter,
                    "PERCENT_V"
                ),

                "links": extract_feature_links(
                    feature
                )

            }

            records.append(rec)

        # ============================================================
        # APERTURA COLLEGAMENTI WEB O FILE LOCALI
        # ============================================================

        def open_document_link(link_value):

            link_value = str(link_value).strip()

            if not link_value:
                return

            # Prima si riconoscono i percorsi Windows assoluti:
            # QUrl può interpretare la lettera dell'unità come schema.
            is_windows_path = bool(
                re.match(
                    r"^[A-Za-z]:[\\/]",
                    link_value
                )
            )

            if is_windows_path:

                local_path = os.path.normpath(link_value)

                if not os.path.exists(local_path):

                    QMessageBox.warning(
                        dialog,
                        "Collegamento documentale",
                        "Il file collegato non è stato trovato:\n\n"
                        + local_path
                    )

                    return

                QDesktopServices.openUrl(
                    QUrl.fromLocalFile(local_path)
                )

                return

            url = QUrl(link_value)
            scheme = url.scheme().lower()

            if scheme in (
                "http",
                "https",
                "file",
                "mailto"
            ):

                QDesktopServices.openUrl(url)
                return

            if os.path.isabs(link_value):

                local_path = os.path.normpath(link_value)

            else:

                project_file = project.fileName()

                if not project_file:

                    QMessageBox.warning(
                        dialog,
                        "Collegamento documentale",
                        "Il progetto QGIS non è stato salvato. "
                        "Impossibile risolvere il percorso relativo:\n\n"
                        + link_value
                    )

                    return

                project_dir = os.path.dirname(project_file)

                local_path = os.path.normpath(
                    os.path.join(
                        project_dir,
                        link_value
                    )
                )

            if not os.path.exists(local_path):

                QMessageBox.warning(
                    dialog,
                    "Collegamento documentale",
                    "Il file collegato non è stato trovato:\n\n"
                    + local_path
                )

                return

            QDesktopServices.openUrl(
                QUrl.fromLocalFile(local_path)
            )

        # ============================================================
        # ORDINAMENTO RECORD
        # ============================================================

        records = sorted(
            records,
            key=lambda r: (
                r["tema"],
                r["zona"],
                r["percent_v"]
            )
        )

        # ============================================================
        # FINESTRA RISULTATI
        # ============================================================

        dialog = QDialog(
            iface.mainWindow()
        )

        dialog.setWindowTitle(
            "Analisi urbanistica - "
            + source_layer.name()
            + " (FID "
            + str(fid_val)
            + ")"
        )

        dialog.resize(1120, 620)

        layout = QVBoxLayout(dialog)

        # ============================================================
        # LOGO AGIS DA GITHUB
        # ============================================================

        logo_url = (
            "https://raw.githubusercontent.com/"
            "aldogessa/aldogessa.github.io/main/"
            "docs/risorse/immagini/LogoAgisModulo.png"
        )

        logo_frame = QFrame()
        logo_frame.setMinimumHeight(80)
        logo_frame.setStyleSheet(
            "background-color: white;"
        )

        logo_layout = QHBoxLayout(logo_frame)

        logo_layout.setContentsMargins(0, 0, 0, 0)
        logo_layout.setAlignment(
            Qt.AlignLeft | Qt.AlignVCenter
        )

        logo_label = QLabel()
        logo_label.setAlignment(
            Qt.AlignLeft | Qt.AlignVCenter
        )
        logo_label.setMinimumHeight(80)

        logo_layout.addWidget(logo_label)
        layout.addWidget(logo_frame)

        network_manager = QNetworkAccessManager(dialog)

        request = QNetworkRequest(
            QUrl(logo_url)
        )

        reply = network_manager.get(request)

        def logo_download_finished():

            if reply.error() == reply.NetworkError.NoError:

                pixmap = QPixmap()

                if pixmap.loadFromData(reply.readAll()):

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

        reply.finished.connect(logo_download_finished)

        # ============================================================
        # INTESTAZIONE DINAMICA
        # PRIMI DUE ATTRIBUTI DEL LAYER DI PARTENZA
        # ============================================================

        info_layout = QHBoxLayout()

        first_fields = [
            source_layer.fields().at(i)
            for i in range(min(2, len(source_layer.fields())))
        ]

        for index, field in enumerate(first_fields):

            field_name = field.name()
            field_value = clicked_feature[field_name]

            if field_value is None:
                field_value = ""

            field_text = str(field_value)

            # Il secondo attributo viene abbreviato a 20 caratteri.
            if index == 1 and len(field_text) > 20:
                field_text = field_text[:20] + "..."

            info_label = QLabel(
                "<b>"
                + field_name
                + ":</b> "
                + field_text
            )

            info_layout.addWidget(info_label)

        info_layout.addStretch()
        layout.addLayout(info_layout)

        # ============================================================
        # TABELLA RISULTATI
        # SOLTANTO ATTRIBUTI TEMATICI
        # ============================================================

        headers = [
            "Tema",
            "Zona",
            "Dettaglio",
            "Norme Specifiche",
            "Q.tà* %",
            "LINK"
        ]

        table = QTableWidget()
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setRowCount(len(records))

        for row, record in enumerate(records):

            values = [
                record["tema"],
                record["zona"],
                record["dettaglio"],
                record["norme"],
                record["percent_v"],
                ""
            ]

            for col, value in enumerate(values):

                item = QTableWidgetItem(str(value))
                item.setToolTip(str(value))
                item.setTextAlignment(0x0001 | 0x0080)

                table.setItem(row, col, item)

            # --------------------------------------------------------
            # COLLEGAMENTI DELLA SINGOLA INTERSEZIONE
            # --------------------------------------------------------

            row_links = record.get("links", [])

            if row_links:

                links_widget = QWidget()
                links_layout = QVBoxLayout(links_widget)

                links_layout.setContentsMargins(4, 3, 4, 3)
                links_layout.setSpacing(2)

                for document_link in row_links:

                    description = document_link["description"]
                    target = document_link["url"]

                    link_button = QPushButton(description)
                    link_button.setCursor(Qt.PointingHandCursor)
                    link_button.setToolTip(target)

                    link_button.setStyleSheet(
                        "QPushButton {"
                        " color: #0563C1;"
                        " text-align: left;"
                        " text-decoration: underline;"
                        " border: none;"
                        " background: transparent;"
                        " padding: 1px 0px;"
                        "}"
                        "QPushButton:hover { color: #003A8C; }"
                    )

                    link_button.setMinimumHeight(20)

                    link_button.clicked.connect(
                        lambda checked=False, value=target:
                        open_document_link(value)
                    )

                    links_layout.addWidget(link_button)

                links_layout.addStretch(1)

                table.setCellWidget(
                    row,
                    5,
                    links_widget
                )

        # ============================================================
        # DIMENSIONAMENTO COLONNE
        # ============================================================

        SHORT_WIDTH = {
            4: 65
        }

        LONG_WIDTH = {
            0: 140,
            1: 140,
            2: 190,
            3: 300,
            5: 220
        }

        header = table.horizontalHeader()

        header.setSectionResizeMode(QHeaderView.Fixed)

        for column, width in SHORT_WIDTH.items():
            table.setColumnWidth(column, width)

        for column, width in LONG_WIDTH.items():
            table.setColumnWidth(column, width)

        table.setWordWrap(True)

        for row in range(table.rowCount()):

            table.resizeRowToContents(row)

            link_count = len(
                records[row].get("links", [])
            )

            if link_count:

                table.setRowHeight(
                    row,
                    max(
                        table.rowHeight(row),
                        8 + link_count * 23
                    )
                )

        table.verticalHeader().setMinimumSectionSize(30)
        table.setAlternatingRowColors(True)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        table.setEditTriggers(QTableWidget.NoEditTriggers)

        layout.addWidget(table)

        if not records:

            label = QLabel(
                "<b>Nessuna intersezione trovata "
                "con i layer selezionati.</b>"
            )

            layout.addWidget(label)

        # ============================================================
        # FUNZIONE COPIA NEGLI APPUNTI
        # ESCLUDE LA COLONNA LINK
        # ============================================================

        def copia_tabella():

            righe = []

            colonne = [
                col
                for col in range(table.columnCount())
                if (
                    table.horizontalHeaderItem(col)
                    .text()
                    .strip()
                    .upper() != "LINK"
                )
            ]

            headers_copy = [
                table.horizontalHeaderItem(col).text()
                for col in colonne
            ]

            righe.append("\t".join(headers_copy))

            for row in range(table.rowCount()):

                valori = []

                for col in colonne:

                    item = table.item(row, col)

                    valore = (
                        item.text()
                        if item
                        else ""
                    )

                    valore = (
                        valore
                        .replace("\t", " ")
                        .replace("\n", " ")
                        .replace("\r", " ")
                    )

                    valori.append(valore)

                righe.append("\t".join(valori))

            testo = "\n".join(righe)

            QApplication.clipboard().setText(testo)

        # ============================================================
        # GENERAZIONE REPORT DOCX
        # ============================================================

        def genera_report():

            try:

                # ----------------------------------------------------
                # IMPORT PYTHON-DOCX
                # ----------------------------------------------------

                try:

                    from docx import Document
                    from docx.oxml import OxmlElement
                    from docx.oxml.ns import qn
                    from docx.opc.constants import RELATIONSHIP_TYPE as RT
                    from docx.text.paragraph import Paragraph
                    from docx.shared import Pt
                    from copy import deepcopy

                except Exception as e:

                    QMessageBox.critical(
                        dialog,
                        "AGis - Generazione report",
                        "La libreria python-docx non è disponibile "
                        "nell'ambiente Python di QGIS.\n\n"
                        "Dettaglio:\n"
                        + str(e)
                    )

                    return

                # ----------------------------------------------------
                # INDIVIDUAZIONE TEMPLATE
                # ----------------------------------------------------

                project_file = project.fileName()

                if not project_file:

                    QMessageBox.warning(
                        dialog,
                        "AGis - Generazione report",
                        "Il progetto QGIS deve essere salvato "
                        "prima di generare il report."
                    )

                    return

                project_dir = os.path.dirname(project_file)

                template_path = os.path.join(
                    project_dir,
                    "media",
                    "template",
                    "01_TemplateReportOggetti.docx"
                )

                if not os.path.isfile(template_path):

                    QMessageBox.critical(
                        dialog,
                        "AGis - Generazione report",
                        "Il template Word non è stato trovato.\n\n"
                        "Percorso atteso:\n"
                        + template_path
                    )

                    return

                # ----------------------------------------------------
                # APERTURA DOCUMENTO
                # ----------------------------------------------------

                doc = Document(template_path)

                if len(doc.tables) < 2:

                    raise Exception(
                        "Il template deve contenere almeno "
                        "due tabelle."
                    )

                object_table = doc.tables[0]
                analysis_table = doc.tables[1]

                # ----------------------------------------------------
                # CONTROLLO STRUTTURA TABELLE
                # ----------------------------------------------------

                if len(object_table.columns) != 2:

                    raise Exception(
                        "La prima tabella deve avere esattamente "
                        "due colonne: Campo e Valore."
                    )

                # La seconda tabella è a sei colonne.
                # La colonna LINK rimane vuota: i collegamenti
                # vengono riportati nella sezione documentale.
                if len(analysis_table.columns) != 5:

                    raise Exception(
                        "La seconda tabella deve avere esattamente "
                        "cinque colonne: TEMA, ZONA, DETTAGLIO, "
                        "NORME e INCIDENZA %."
                    )

                if (
                    len(object_table.rows) < 2
                    or len(analysis_table.rows) < 2
                ):

                    raise Exception(
                        "Entrambe le tabelle devono contenere "
                        "una riga di intestazione e una riga "
                        "vuota di esempio."
                    )

                # ----------------------------------------------------
                # FUNZIONE DI CONVERSIONE VALORI
                # ----------------------------------------------------

                def report_value(value):

                    try:

                        if QgsVariantUtils.isNull(value):
                            return ""

                    except Exception:
                        pass

                    if value is None:
                        return ""

                    return str(value)

                # ----------------------------------------------------
                # SCRITTURA CELLA SENZA PERDERE LA FORMATTAZIONE
                #
                # Mantiene:
                # - formattazione del paragrafo;
                # - formattazione carattere del primo run modello;
                # - stile della cella e della riga.
                # ----------------------------------------------------

                def set_cell_text_preserving_format(cell, value):

                    text_value = report_value(value)

                    # Mantiene il primo paragrafo della cella.
                    paragraphs = cell.paragraphs

                    if paragraphs:
                        paragraph = paragraphs[0]
                    else:
                        paragraph = cell.add_paragraph()

                    # Memorizza la formattazione carattere del primo run.
                    run_properties = None

                    if paragraph.runs:

                        first_run = paragraph.runs[0]

                        if first_run._r.rPr is not None:
                            run_properties = deepcopy(
                                first_run._r.rPr
                            )

                    # Rimuove eventuali paragrafi aggiuntivi.
                    for extra_paragraph in cell.paragraphs[1:]:
                        cell._tc.remove(extra_paragraph._p)

                    # Svuota il primo paragrafo, senza eliminare pPr.
                    for child in list(paragraph._p):

                        if child.tag != qn("w:pPr"):
                            paragraph._p.remove(child)

                    # Inserisce il nuovo testo.
                    new_run = paragraph.add_run(text_value)

                    # Ripristina la formattazione del run modello.
                    if run_properties is not None:

                        if new_run._r.rPr is not None:
                            new_run._r.remove(new_run._r.rPr)

                        new_run._r.insert(
                            0,
                            deepcopy(run_properties)
                        )

                # ----------------------------------------------------
                # FUNZIONE POPOLAMENTO TABELLE
                #
                # Prima riga: intestazione.
                # Seconda riga: modello grafico della riga dati.
                # Le nuove righe duplicano il modello XML.
                # ----------------------------------------------------

                def populate_template_table(
                    target_table,
                    data_rows
                ):

                    if len(target_table.rows) < 2:

                        raise Exception(
                            "Manca la riga vuota di esempio "
                            "nella tabella Word."
                        )

                    template_row = deepcopy(
                        target_table.rows[1]._tr
                    )

                    # Rimuove tutte le righe successive
                    # all'intestazione.
                    for row in list(target_table.rows)[1:]:

                        target_table._tbl.remove(
                            row._tr
                        )

                    # Crea una nuova riga per ogni record.
                    for values in data_rows:

                        if len(values) != len(target_table.columns):

                            raise Exception(
                                "Numero di valori incompatibile "
                                "con la struttura della tabella."
                            )

                        new_row = deepcopy(template_row)

                        target_table._tbl.append(new_row)

                        cells = target_table.rows[-1].cells

                        if len(cells) != len(values):

                            raise Exception(
                                "Numero di celle incompatibile "
                                "con i valori da inserire."
                            )

                        for cell, value in zip(cells, values):

                            set_cell_text_preserving_format(
                                cell,
                                value
                            )

                # ----------------------------------------------------
                # PRIMA TABELLA
                # IDENTIFICAZIONE OGGETTO
                #
                # Tutti i campi originali della feature,
                # compreso FID, nell'ordine originale.
                # ----------------------------------------------------

                object_rows = []

                for index, field in enumerate(source_layer.fields()):

                    field_name = field.name()
                    field_value = clicked_feature[index]

                    object_rows.append([
                        field_name,
                        report_value(field_value)
                    ])

                populate_template_table(
                    object_table,
                    object_rows
                )

                # ----------------------------------------------------
                # SECONDA TABELLA
                # RISULTATI ANALISI URBANISTICA
                #
                # Sei colonne:
                # TEMA, ZONA, DETTAGLIO, NORME, INCIDENZA %, LINK.
                # La colonna LINK resta vuota perché i link sono
                # riportati nella sezione documentale dedicata.
                # ----------------------------------------------------

                analysis_rows = []

                for record in records:

                    analysis_rows.append([

                        record["tema"],
                        record["zona"],
                        record["dettaglio"],
                        record["norme"],
                        record["percent_v"]                        

                    ])

                populate_template_table(
                    analysis_table,
                    analysis_rows
                )

                # ----------------------------------------------------
                # RACCOLTA LINK UNIVOCI
                #
                # Deduplicazione globale per URL.
                # Se un URL compare più volte viene mantenuta
                # la prima descrizione incontrata.
                # ----------------------------------------------------

                unique_links = []
                seen_urls = set()

                for record in records:

                    for document_link in record.get("links", []):

                        url_value = str(
                            document_link.get("url", "")
                        ).strip()

                        description = str(
                            document_link.get("description", "")
                        ).strip()

                        if not url_value:
                            continue

                        # Il confronto è letterale: non si modifica
                        # maiuscolo/minuscolo perché il path URL
                        # può essere case-sensitive.
                        if url_value in seen_urls:
                            continue

                        seen_urls.add(url_value)

                        unique_links.append({

                            "url": url_value,

                            "description": (
                                description
                                if description
                                else url_value
                            )

                        })

                # ----------------------------------------------------
                # RISOLUZIONE URL PER WORD
                #
                # I collegamenti relativi diventano percorsi
                # assoluti rispetto alla cartella del progetto.
                # ----------------------------------------------------

                def resolve_report_link(link_value):

                    link_value = str(link_value).strip()

                    if not link_value:
                        return None

                    # Prima riconosce i percorsi Windows assoluti:
                    # QUrl altrimenti può interpretare "C:" come schema.
                    is_windows_path = bool(
                        re.match(
                            r"^[A-Za-z]:[\\/]",
                            link_value
                        )
                    )

                    if is_windows_path or os.path.isabs(link_value):

                        local_path = os.path.normpath(link_value)

                    else:

                        parsed_url = QUrl(link_value)
                        scheme = parsed_url.scheme().lower()

                        if scheme in (
                            "http",
                            "https",
                            "mailto",
                            "file"
                        ):

                            return link_value

                        local_path = os.path.normpath(
                            os.path.join(
                                project_dir,
                                link_value
                            )
                        )

                    return QUrl.fromLocalFile(
                        local_path
                    ).toString()

                # ----------------------------------------------------
                # FUNZIONE HYPERLINK DOCX
                #
                # Carattere: Calibri Light
                # Dimensione: 10 pt
                # Colore blu e sottolineatura
                # ----------------------------------------------------

                def add_hyperlink(
                    paragraph,
                    text,
                    url
                ):

                    relationship_id = paragraph.part.relate_to(
                        url,
                        RT.HYPERLINK,
                        is_external=True
                    )

                    hyperlink = OxmlElement("w:hyperlink")

                    hyperlink.set(
                        qn("r:id"),
                        relationship_id
                    )

                    new_run = OxmlElement("w:r")
                    run_properties = OxmlElement("w:rPr")

                    # Carattere Calibri Light.
                    fonts = OxmlElement("w:rFonts")

                    fonts.set(qn("w:ascii"), "Calibri Light")
                    fonts.set(qn("w:hAnsi"), "Calibri Light")
                    fonts.set(qn("w:eastAsia"), "Calibri Light")
                    fonts.set(qn("w:cs"), "Calibri Light")

                    run_properties.append(fonts)

                    # Dimensione 10 pt = 20 half-points.
                    size = OxmlElement("w:sz")
                    size.set(qn("w:val"), "20")
                    run_properties.append(size)

                    size_cs = OxmlElement("w:szCs")
                    size_cs.set(qn("w:val"), "20")
                    run_properties.append(size_cs)

                    # Colore blu.
                    color = OxmlElement("w:color")
                    color.set(qn("w:val"), "0563C1")
                    run_properties.append(color)

                    # Sottolineatura.
                    underline = OxmlElement("w:u")
                    underline.set(qn("w:val"), "single")
                    run_properties.append(underline)

                    new_run.append(run_properties)

                    text_element = OxmlElement("w:t")
                    text_element.text = str(text)

                    text_element.set(
                        "{http://www.w3.org/XML/1998/namespace}space",
                        "preserve"
                    )

                    new_run.append(text_element)
                    hyperlink.append(new_run)
                    paragraph._p.append(hyperlink)

                # ----------------------------------------------------
                # INSERIMENTO LINK NEL PUNTO SEGNAPOSTO
                #
                # Nel template deve esistere un paragrafo autonomo
                # contenente esattamente [[LINK_DOCUMENTALI]].
                #
                # Il paragrafo viene sostituito dal primo link;
                # i successivi vengono inseriti subito dopo,
                # mantenendo la formattazione del paragrafo modello.
                # ----------------------------------------------------

                marker_text = "[[LINK_DOCUMENTALI]]"

                marker_paragraph = next(
                    (
                        paragraph
                        for paragraph in doc.paragraphs
                        if paragraph.text.strip() == marker_text
                    ),
                    None
                )

                if unique_links and marker_paragraph is None:

                    raise Exception(
                        "Nel template Word non è stato trovato "
                        "il paragrafo-segnaposto "
                        "[[LINK_DOCUMENTALI]].\n\n"
                        "Inserisci il segnaposto in un paragrafo "
                        "autonomo nel punto in cui devono comparire "
                        "i collegamenti documentali."
                    )

                if marker_paragraph is not None:

                    if not unique_links:

                        # Nessun collegamento: elimina il segnaposto.
                        marker_paragraph._p.getparent().remove(
                            marker_paragraph._p
                        )

                    else:

                        # Conserva una copia del paragrafo originale,
                        # inclusa la formattazione del modello.
                        paragraph_template_xml = deepcopy(
                            marker_paragraph._p
                        )

                        current_paragraph = marker_paragraph

                        for index, document_link in enumerate(unique_links):

                            if index == 0:

                                target_paragraph = marker_paragraph

                            else:

                                new_paragraph_xml = deepcopy(
                                    paragraph_template_xml
                                )

                                current_paragraph._p.addnext(
                                    new_paragraph_xml
                                )

                                target_paragraph = Paragraph(
                                    new_paragraph_xml,
                                    current_paragraph._parent
                                )

                            # Rimuove il testo-segnaposto, mantenendo
                            # le proprietà del paragrafo (pPr).
                            for child in list(target_paragraph._p):

                                if child.tag != qn("w:pPr"):
                                    target_paragraph._p.remove(child)

                            # Spaziatura verticale tra i collegamenti.
                            target_paragraph.paragraph_format.space_before = Pt(0)
                            target_paragraph.paragraph_format.space_after = Pt(6)
                            target_paragraph.paragraph_format.line_spacing = 1.0

                            target = resolve_report_link(
                                document_link["url"]
                            )

                            if target:

                                add_hyperlink(
                                    target_paragraph,
                                    document_link["description"],
                                    target
                                )

                            current_paragraph = target_paragraph

                # ----------------------------------------------------
                # SALVATAGGIO DOCUMENTO
                # ----------------------------------------------------

                safe_fid = re.sub(
                    r"[^A-Za-z0-9_-]",
                    "_",
                    str(fid_val)
                )

                default_filename = (
                    "Report_Analisi_Urbanistica_FID_"
                    + safe_fid
                    + ".docx"
                )

                default_path = os.path.join(
                    project_dir,
                    default_filename
                )

                output_path, selected_filter = (
                    QFileDialog.getSaveFileName(
                        dialog,
                        "Salva report di analisi urbanistica",
                        default_path,
                        "Documenti Word (*.docx)"
                    )
                )

                if not output_path:
                    return

                if not output_path.lower().endswith(".docx"):
                    output_path += ".docx"

                doc.save(output_path)

                # ----------------------------------------------------
                # MESSAGGIO QGIS E APERTURA AUTOMATICA
                # ----------------------------------------------------

                iface.messageBar().pushMessage(
                    "AGis – Report generato",
                    "Report di analisi urbanistica generato correttamente.",
                    level=Qgis.Success,
                    duration=5
                )

                QDesktopServices.openUrl(
                    QUrl.fromLocalFile(
                        os.path.abspath(output_path)
                    )
                )

            except Exception as e:

                QMessageBox.critical(
                    dialog,
                    "AGis - Generazione report",
                    "Non è stato possibile generare il documento.\n\n"
                    + str(e)
                )


        # ============================================================
        # PULSANTI
        # ============================================================

        button_layout = QHBoxLayout()
        button_layout.addStretch()

        copy_button = QPushButton("Copia tabella")

        copy_button.clicked.connect(copia_tabella)
        button_layout.addWidget(copy_button)

        report_button = QPushButton("Genera report DOCX")

        report_button.setToolTip(
            "Genera il report Word dell'oggetto analizzato"
        )

        report_button.clicked.connect(genera_report)
        button_layout.addWidget(report_button)

        close_button = QPushButton("Chiudi")
        close_button.clicked.connect(dialog.close)
        button_layout.addWidget(close_button)

        layout.addLayout(button_layout)

        # ============================================================
        # DIALOGO NON BLOCCANTE
        # MEMORIA TEMPORANEA POSIZIONE E DIMENSIONE
        # ============================================================

        dialog._agis_highlight = highlight

        def cleanup_cdu_dialog(
            result=None,
            dlg=dialog
        ):

            # Memorizza posizione e dimensioni.
            iface._agis_cdu_geometry = (
                dlg.pos(),
                dlg.size()
            )

            # Nasconde l'evidenziazione.
            dlg._agis_highlight.hide()
            del dlg._agis_highlight

            # Libera il riferimento globale.
            if (
                getattr(iface, "_agis_cdu_dialog", None)
                is dlg
            ):

                iface._agis_cdu_dialog = None

        # ------------------------------------------------------------
        # RIPRISTINO DIMENSIONI E POSIZIONE
        # ------------------------------------------------------------

        saved_geometry = iface._agis_cdu_geometry

        if saved_geometry is None:

            dialog.resize(1120, 620)

        else:

            saved_position, saved_size = saved_geometry

            dialog.resize(saved_size)
            dialog.move(saved_position)

        dialog.finished.connect(cleanup_cdu_dialog)

        iface._agis_cdu_dialog = dialog

        # ============================================================
        # APERTURA FINESTRA RISULTATI
        # ============================================================

        dialog.show()
        dialog.raise_()

    except Exception as e:

        if not error_dialog_shown:

            if progress_dialog is not None:

                progress_dialog.hide()
                QApplication.processEvents()

            QMessageBox.critical(
                iface.mainWindow(),
                "AGis - Analisi urbanistica",
                "L'analisi urbanistica non è stata completata.\n\n"
                + str(e)
            )

    finally:

        if progress_dialog is not None:

            try:

                progress_dialog.close()
                progress_dialog.deleteLater()

                QApplication.processEvents()

            except Exception:
                pass


run_analysis()
