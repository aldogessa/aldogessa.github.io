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
SIT QGIS REGIONE SARDEGNA - ACTION ANALISI URBANISTICA PARTICELLA
(Layer Archivio Particelle, Particelle Finder WFS e Local)
Da salvare anche nel file di stile Particelle_WFS.qml (cartella stili)
Sfrutta il motore delle intersezioni AGis_IntersectionEngine.py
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

from qgis.PyQt.QtGui import QPixmap, QDesktopServices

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
from qgis.PyQt.QtGui import QColor

from qgis.utils import iface

import processing
import re
import os
import sys
import subprocess

project_path = QgsProject.instance().homePath()
python_path = os.path.join(project_path, "python")

if python_path not in sys.path:
    sys.path.insert(0, python_path)

from AGis_IntersectionEngine import run_intersections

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


# ============================================================
# AGIS - GENERAZIONE REPORT WORD
# Adattamento del generatore CDU ai records della singola particella
# ============================================================

def compile_single_parcel_report(records, output_file_path):

    from docx import Document
    from docx.shared import Pt
    from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import parse_xml, OxmlElement
    from docx.oxml.ns import qn
    from docx.text.paragraph import Paragraph
    from urllib.parse import urlparse
    import platform
    import subprocess

    # --------------------------------------------------------
    # TEMPLATE
    # --------------------------------------------------------

    template_path = os.path.join(
        QgsProject.instance().homePath(),
        "media",
        "template",
        "00_TemplateReportParticella.docx"
    )

    if not os.path.isfile(template_path):
        raise FileNotFoundError(
            "Template Word non trovato:\n\n" + template_path
        )

    doc = Document(template_path)

    if not doc.tables:
        raise Exception(
            "Il template Word non contiene la tabella prevista."
        )

    table = doc.tables[0]

    headers = [
        "Fg.",
        "All.",
        "Map.",
        "Tema",
        "Zona",
        "Dettaglio",
        "Norme Specifiche",
        "Q.tà* %"
    ]

    allineamenti = [
        WD_ALIGN_PARAGRAPH.CENTER,
        WD_ALIGN_PARAGRAPH.CENTER,
        WD_ALIGN_PARAGRAPH.CENTER,
        WD_ALIGN_PARAGRAPH.LEFT,
        WD_ALIGN_PARAGRAPH.CENTER,
        WD_ALIGN_PARAGRAPH.LEFT,
        WD_ALIGN_PARAGRAPH.LEFT,
        WD_ALIGN_PARAGRAPH.CENTER
    ]

    if len(table.columns) != len(headers):
        raise Exception(
            "La tabella del template deve avere 8 colonne."
        )

    # --------------------------------------------------------
    # INTESTAZIONE
    # --------------------------------------------------------

    def aggiungi_intestazione():

        header_row = table.add_row()

        for i, h in enumerate(headers):

            cell = header_row.cells[i]
            cell.text = h

            for p in cell.paragraphs:

                if not p.runs:
                    p.add_run(h)

                run = p.runs[0]
                run.bold = True
                run.font.name = "Calibri Light"
                run.font.size = Pt(10)
                p.alignment = allineamenti[i]

            tcPr = cell._element.get_or_add_tcPr()

            for shd in tcPr.findall(
                ".//w:shd",
                {
                    "w":
                    "http://schemas.openxmlformats.org/"
                    "wordprocessingml/2006/main"
                }
            ):
                tcPr.remove(shd)

            cell.vertical_alignment = (
                WD_CELL_VERTICAL_ALIGNMENT.CENTER
            )

    # --------------------------------------------------------
    # POPOLAMENTO TABELLA
    # --------------------------------------------------------

    ultimo_gruppo = None

    for record in records:

        foglio = int(record["foglio"])
        allegato = record["allegato"]
        mappale = record["mappale"]

        gruppo = (foglio, mappale)

        if ultimo_gruppo != gruppo:

            sep_row = table.add_row()
            first_cell = sep_row.cells[0]

            for cell in sep_row.cells[1:]:
                first_cell.merge(cell)

            first_cell.text = (
                f"Foglio {foglio} – Mappale {mappale}"
            )

            for p in first_cell.paragraphs:

                if not p.runs:
                    p.add_run(first_cell.text)

                run = p.runs[0]
                run.bold = True
                run.font.name = "Calibri"
                run.font.size = Pt(11)
                p.paragraph_format.space_before = Pt(6)

            tcPr = first_cell._element.get_or_add_tcPr()

            for shd in tcPr.findall(
                ".//w:shd",
                {
                    "w":
                    "http://schemas.openxmlformats.org/"
                    "wordprocessingml/2006/main"
                }
            ):
                tcPr.remove(shd)

            borders = parse_xml(
                r'''
                <w:tcBorders xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                    <w:top w:val="nil"/>
                    <w:bottom w:val="single" w:sz="6"/>
                    <w:left w:val="nil"/>
                    <w:right w:val="nil"/>
                </w:tcBorders>
                '''
            )

            tcPr.append(borders)

            first_cell.vertical_alignment = (
                WD_CELL_VERTICAL_ALIGNMENT.CENTER
            )

            aggiungi_intestazione()

            ultimo_gruppo = gruppo

        # ----------------------------------------------------
        # RIGA DATI
        # ----------------------------------------------------

        row = table.add_row()

        valori = [
            str(foglio),
            str(allegato),
            str(mappale),
            str(record["tema"]),
            str(record["zona"]),
            str(record["dettaglio"]),
            str(record["norme"]),
            str(record["percent_v"])
        ]

        for i, cell in enumerate(row.cells):

            cell.text = valori[i]

            for p in cell.paragraphs:

                if not p.runs:
                    p.add_run(valori[i])

                run = p.runs[0]
                run.font.name = "Calibri Light"
                run.font.size = Pt(10)
                p.alignment = allineamenti[i]

            cell.vertical_alignment = (
                WD_CELL_VERTICAL_ALIGNMENT.CENTER
            )

    # --------------------------------------------------------
    # RIMOZIONE RIGA FANTASMA
    # --------------------------------------------------------

    if (
        table.rows
        and
        all(
            cell.text.strip() == ""
            for cell in table.rows[0].cells
        )
    ):
        table._tbl.remove(table.rows[0]._tr)

    # ========================================================
    # COLLEGAMENTI DOCUMENTALI
    # ========================================================

    # Adattamento dei records:
    # nell'azione attuale il campo si chiama "links",
    # mentre il generatore CDU utilizza "document_links".

    document_links = []
    seen_urls = set()

    for record in records:

        for item in record.get("links", []):

            url = str(item.get("url", "")).strip()
            description = str(
                item.get("description", "")
            ).strip()

            if not url or url in seen_urls:
                continue

            seen_urls.add(url)

            document_links.append({
                "url": url,
                "description": description or url
            })

    # --------------------------------------------------------
    # RISOLUZIONE DESTINAZIONE
    # --------------------------------------------------------

    def resolve_document_url(url):

        url = str(url).strip()

        # Percorsi Windows assoluti
        if (
            re.match(r"^[A-Za-z]:[\\/]", url)
            or url.startswith("\\\\")
        ):
            return QUrl.fromLocalFile(
                os.path.normpath(url)
            ).toString()

        parsed = urlparse(url)

        # URL web, mail e file già definiti
        if parsed.scheme.lower() in (
            "http",
            "https",
            "mailto",
            "file"
        ):
            return url

        # Percorsi relativi alla cartella del progetto
        project_path = os.path.join(
            QgsProject.instance().homePath(),
            url
        )

        project_path = os.path.abspath(
            os.path.normpath(project_path)
        )

        return QUrl.fromLocalFile(
            project_path
        ).toString()

    # --------------------------------------------------------
    # CREAZIONE HYPERLINK WORD
    # --------------------------------------------------------

    def add_word_hyperlink(paragraph, description, target):

        relationship_id = paragraph.part.relate_to(
            target,
            "http://schemas.openxmlformats.org/"
            "officeDocument/2006/relationships/hyperlink",
            is_external=True
        )

        hyperlink = OxmlElement("w:hyperlink")

        hyperlink.set(
            qn("r:id"),
            relationship_id
        )

        run = OxmlElement("w:r")
        run_properties = OxmlElement("w:rPr")

        fonts = OxmlElement("w:rFonts")
        fonts.set(qn("w:ascii"), "Calibri Light")
        fonts.set(qn("w:hAnsi"), "Calibri Light")
        run_properties.append(fonts)

        size = OxmlElement("w:sz")
        size.set(qn("w:val"), "20")
        run_properties.append(size)

        color = OxmlElement("w:color")
        color.set(qn("w:val"), "0563C1")
        run_properties.append(color)

        underline = OxmlElement("w:u")
        underline.set(qn("w:val"), "single")
        run_properties.append(underline)

        run.append(run_properties)

        text_element = OxmlElement("w:t")
        text_element.text = description
        run.append(text_element)

        hyperlink.append(run)
        paragraph._p.append(hyperlink)

        paragraph.paragraph_format.space_after = Pt(6)

    # --------------------------------------------------------
    # INDIVIDUAZIONE SEGNAPOSTO
    # --------------------------------------------------------

    marker = "[[LINK_DOCUMENTALI]]"

    marker_paragraph = next(
        (
            p
            for p in doc.paragraphs
            if p.text.strip() == marker
        ),
        None
    )

    if document_links and marker_paragraph is None:

        raise Exception(
            "Nel template CDU non è stato trovato "
            "il segnaposto [[LINK_DOCUMENTALI]]."
        )

    # --------------------------------------------------------
    # INSERIMENTO COLLEGAMENTI
    # --------------------------------------------------------

    if marker_paragraph is not None:

        if not document_links:

            marker_paragraph._element.getparent().remove(
                marker_paragraph._element
            )

        else:

            for run in list(marker_paragraph.runs):
                marker_paragraph._p.remove(run._r)

            current_paragraph = marker_paragraph

            for index, item in enumerate(document_links):

                if index > 0:

                    new_paragraph_element = OxmlElement("w:p")

                    current_paragraph._p.addnext(
                        new_paragraph_element
                    )

                    current_paragraph = Paragraph(
                        new_paragraph_element,
                        current_paragraph._parent
                    )

                target = resolve_document_url(
                    item["url"]
                )

                add_word_hyperlink(
                    current_paragraph,
                    item["description"],
                    target
                )

    # ========================================================
    # SALVATAGGIO E APERTURA DOCUMENTO
    # ========================================================

    doc.save(output_file_path)

    if not os.path.exists(output_file_path):
        raise FileNotFoundError(
            "Il documento Word non è stato creato:\n"
            + output_file_path
        )

    if platform.system() == "Windows":

        ok = QDesktopServices.openUrl(
            QUrl.fromLocalFile(
                os.path.normpath(output_file_path)
            )
        )

        if not ok:
            subprocess.Popen(
                ["explorer.exe", output_file_path]
            )

    elif platform.system() == "Darwin":

        subprocess.Popen(["open", output_file_path])

    elif platform.system() == "Linux":

        subprocess.Popen(["xdg-open", output_file_path])

    return True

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
        # MEMORIA TEMPORANEA DEL DIALOGO CDU
        # Valida soltanto per la sessione corrente di QGIS
        # ============================================================

        if not hasattr(iface, "_agis_cdu_geometry"):
            iface._agis_cdu_geometry = None

        # ============================================================
        # CHIUSURA DEL PRECEDENTE CDU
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
        # DATI DELLA FEATURE CLICCATA
        # ============================================================

        fid_val = '[% "fid" %]'
        foglio_val = '[% "FOGLIO" %]'
        allegato_val = '[% "ALLEGATO" %]'
        mappale_val = '[% "MAPPALE" %]'

        layer_id = "[% @layer_id %]"

        project = QgsProject.instance()


        # ============================================================
        # CONTROLLI INIZIALI
        # ============================================================

        parcels_layer = project.mapLayer(layer_id)

        if not parcels_layer:

            error_dialog_shown = True
            if progress_dialog is not None:
                progress_dialog.hide()
                QApplication.processEvents()
            QMessageBox.critical(
                iface.mainWindow(),
                "CDU particella",
                "Impossibile individuare il layer della particella."
            )

            raise Exception("Layer particelle non trovato")


        # ============================================================
        # FINESTRA DI ATTESA AGIS
        # ============================================================

        progress_dialog = QDialog(iface.mainWindow())

        progress_dialog.setWindowTitle("AGis - Analisi urbanistica")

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

        # Barra animata senza percentuale.
        progress_bar.setRange(0, 0)
        progress_bar.setTextVisible(False)
        progress_bar.setFixedHeight(12)

        progress_layout.addWidget(progress_bar)

        progress_dialog.show()
        progress_dialog.raise_()

        # Forza l'aggiornamento immediato della finestra.
        QApplication.processEvents()

        # ============================================================
        # CERCA IL CAMPO FID
        # ============================================================

        fid_field = next(
            (
                name
                for name in parcels_layer.fields().names()
                if name.lower() == "fid"
            ),
            None
        )


        if not fid_field:

            error_dialog_shown = True
            if progress_dialog is not None:
                progress_dialog.hide()
                QApplication.processEvents()
            QMessageBox.critical(
                iface.mainWindow(),
                "CDU particella",
                "Nel layer delle particelle non è presente "
                "il campo 'fid'."
            )

            raise Exception("Campo fid non trovato")


        # ============================================================
        # CERCA LA FEATURE CLICCATA
        # ============================================================

        clicked_feature = None


        for feature in parcels_layer.getFeatures():

            value = feature[fid_field]

            if str(value).strip() == str(fid_val).strip():

                clicked_feature = feature
                break


        if clicked_feature is None:

            error_dialog_shown = True
            if progress_dialog is not None:
                progress_dialog.hide()
                QApplication.processEvents()
            QMessageBox.critical(
                iface.mainWindow(),
                "CDU particella",
                "La particella cliccata non è stata trovata "
                "nel layer."
            )

            raise Exception("Feature non trovata")

        # ============================================================
        # EVIDENZIAZIONE DEL PERIMETRO DELLA PARTICELLA
        # ============================================================

        canvas = iface.mapCanvas()

        highlight = QgsHighlight(
            canvas,
            clicked_feature.geometry(),
            parcels_layer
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


        for layer_id in THEMATIC_IDS:

            layer = project.mapLayer(layer_id)

            if not layer:

                error_dialog_shown = True
                if progress_dialog is not None:
                    progress_dialog.hide()
                    QApplication.processEvents()
                QMessageBox.critical(
                    iface.mainWindow(),
                    "CDU particella",
                    "Layer tematico non trovato.\n\n"
                    "ID layer:\n" + layer_id
                )

                raise Exception(
                    "Layer tematico non trovato: " + layer_id
                )

            selected_layers.append(layer)


        # ============================================================
        # CREA LAYER TEMPORANEO CON LA SOLA PARTICELLA CLICCATA
        # ============================================================

        geom_string = QgsWkbTypes.displayString(
            parcels_layer.wkbType()
        )

        temp_uri = (
            geom_string
            + "?crs="
            + parcels_layer.crs().authid()
        )

        single_parcel = QgsVectorLayer(
            temp_uri,
            "Particella CDU",
            "memory"
        )


        if not single_parcel.isValid():

            error_dialog_shown = True
            if progress_dialog is not None:
                progress_dialog.hide()
                QApplication.processEvents()
            QMessageBox.critical(
                iface.mainWindow(),
                "CDU particella",
                "Impossibile creare il layer temporaneo "
                "della particella."
            )

            raise Exception(
                "Layer temporaneo non valido"
            )


        single_parcel.dataProvider().addAttributes(
            parcels_layer.fields()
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

        attributes = []


        for field in single_parcel.fields():

            field_name = field.name()

            if field_name == "FK_SRC":

                try:
                    attributes.append(
                        int(fid_val)
                    )

                except:
                    attributes.append(None)

            else:

                if field_name in parcels_layer.fields().names():

                    attributes.append(
                        clicked_feature[field_name]
                    )

                else:

                    attributes.append(None)


        new_feature.setAttributes(
            attributes
        )

        single_parcel.dataProvider().addFeature(
            new_feature
        )

        single_parcel.updateExtents()


        # ============================================================
        # NORMALIZZAZIONE TEMATICA
        # ELIMINAZIONE TEMPORANEA DI Z / M
        #
        # I layer originali nella TOC NON vengono modificati.
        #
        # I layer già 2D vengono utilizzati direttamente.
        #
        # I layer con Z o M vengono elaborati con:
        #
        # native:dropmzvalues
        #
        # ottenendo una copia temporanea 2D.
        # ============================================================


        # ============================================================
        # MOTORE INTERSEZIONI AGIS
        # ============================================================

        try:

            inter = run_intersections(
                single_parcel,
                selected_layers
            )

            # Se non esistono intersezioni, crea un layer vuoto
            # per mantenere compatibile il flusso successivo.
            if inter is None:

                geom_type = QgsWkbTypes.displayString(
                    single_parcel.wkbType()
                )

                inter = QgsVectorLayer(
                    geom_type + "?crs=" + single_parcel.crs().authid(),
                    "Intersezioni CDU",
                    "memory"
                )

        except Exception as e:

            error_dialog_shown = True

            if progress_dialog is not None:
                progress_dialog.hide()
                QApplication.processEvents()

            QMessageBox.critical(
                iface.mainWindow(),
                "CDU particella",
                "Errore durante l'elaborazione "
                "delle intersezioni:\n\n"
                + str(e)
            )

            raise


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


        inter_field_names = set(inter.fields().names())


        def extract_feature_links(feature):
            """Restituisce solo i collegamenti valorizzati della singola riga tematica."""
            links = []
            seen = set()

            def clean_link_value(value):
                # Gestisce sia i NULL nativi di QGIS sia eventuali NULL testuali.
                try:
                    if QgsVariantUtils.isNull(value):
                        return ""
                except Exception:
                    pass

                if value is None:
                    return ""

                text = str(value).strip()
                if text.lower() in ("null", "<null>", "none", "<none>"):
                    return ""

                return text

            for suffix in "ABCDEFG":
                link_field = "LINK_" + suffix
                desc_field = "DESLINK_" + suffix

                if link_field not in inter_field_names or desc_field not in inter_field_names:
                    continue

                link_value = clean_link_value(feature[link_field])
                desc_value = clean_link_value(feature[desc_field])

                # Non mostrare pulsanti se il link o la sua descrizione sono vuoti/nulli.
                if not link_value or not desc_value:
                    continue

                pair = (link_value, desc_value)
                if pair in seen:
                    continue

                seen.add(pair)
                links.append({"url": link_value, "description": desc_value})

            return links


        for feature in inter.getFeatures():

            rec = {

                "foglio": get_field_value(
                    feature,
                    inter,
                    "FOGLIO"
                ),

                "allegato": get_field_value(
                    feature,
                    inter,
                    "ALLEGATO"
                ),

                "mappale": get_field_value(
                    feature,
                    inter,
                    "MAPPALE"
                ),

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

                "fk_cat": get_field_value(
                    feature,
                    inter,
                    "FK_SRC"
                ),

                "links": extract_feature_links(feature)
            }


            records.append(
                rec
            )


        # ============================================================
        # I collegamenti sono associati alla singola riga tematica
        # tramite extract_feature_links(); non viene creata una sezione
        # documentale separata.
        # ============================================================


        # ============================================================
        # APERTURA COLLEGAMENTI WEB O FILE LOCALI
        # ============================================================

        def open_document_link(link_value):

            link_value = str(link_value).strip()

            if not link_value:
                return

            url = QUrl(link_value)
            scheme = url.scheme().lower()

            # URL web o altri schemi espliciti (es. file://).
            if scheme in ("http", "https", "file", "mailto"):
                QDesktopServices.openUrl(url)
                return

            # In assenza di schema, il collegamento è trattato come percorso
            # assoluto o relativo alla cartella del progetto QGIS.
            if os.path.isabs(link_value):
                local_path = os.path.normpath(link_value)
            else:
                project_file = project.fileName()

                if not project_file:
                    QMessageBox.warning(
                        dialog,
                        "Collegamento documentale",
                        "Il progetto QGIS non è stato salvato. "
                        "Impossibile risolvere il percorso relativo:\\n\\n"
                        + link_value
                    )
                    return

                project_dir = os.path.dirname(project_file)
                local_path = os.path.normpath(os.path.join(project_dir, link_value))

            if not os.path.exists(local_path):
                QMessageBox.warning(
                    dialog,
                    "Collegamento documentale",
                    "Il file collegato non è stato trovato:\\n\\n" + local_path
                )
                return

            QDesktopServices.openUrl(QUrl.fromLocalFile(local_path))


        # ============================================================
        # ORDINAMENTO
        # ============================================================

        def parse_mappale(value):

            v = str(value).strip()


            if v.isdigit():

                return (
                    0,
                    int(v),
                    ""
                )


            match = re.match(
                r"^(\d+)([A-Za-z]+)$",
                v
            )


            if match:

                return (
                    1,
                    int(match.group(1)),
                    match.group(2)
                )


            if v.isalpha():

                return (
                    2,
                    0,
                    v
                )


            return (
                3,
                0,
                v
            )


        def foglio_sort(value):

            try:

                return int(
                    str(value)
                )

            except:

                return 0


        records = sorted(
            records,
            key=lambda r: (
                foglio_sort(
                    r["foglio"]
                ),
                parse_mappale(
                    r["mappale"]
                ),
                r["tema"],
                r["zona"],
                r["percent_v"]
            )
        )


        # ============================================================
        # FINESTRA RISULTATI
        # ============================================================

        dialog = QDialog(iface.mainWindow())


        dialog.setWindowTitle(
            "CDU - Particella "
            + str(mappale_val)
        )


        dialog.resize(
            1120,
            620
        )


        layout = QVBoxLayout(
            dialog
        )


        # ============================================================
        # LOGO AGIS DA GITHUB
        # ============================================================

        logo_url = (
            "https://raw.githubusercontent.com/"
            "aldogessa/aldogessa.github.io/main/"
            "docs/risorse/immagini/LogoAgisModulo.png"
        )


        logo_frame = QFrame()


        logo_frame.setMinimumHeight(
            80
        )


        logo_frame.setStyleSheet(
            "background-color: white;"
        )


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


        layout.addWidget(
            logo_frame
        )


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


        # ============================================================
        # INTESTAZIONE PARTICELLA
        # ============================================================

        info_layout = QHBoxLayout()


        info_layout.addWidget(
            QLabel(
                "<b>FID:</b> "
                + str(fid_val)
            )
        )


        info_layout.addWidget(
            QLabel(
                "<b>Foglio:</b> "
                + str(foglio_val)
            )
        )


        info_layout.addWidget(
            QLabel(
                "<b>Allegato:</b> "
                + str(allegato_val)
            )
        )


        info_layout.addWidget(
            QLabel(
                "<b>Mappale:</b> "
                + str(mappale_val)
            )
        )


        info_layout.addStretch()


        layout.addLayout(
            info_layout
        )


        # ============================================================
        # TABELLA
        # ============================================================

        headers = [
            "Fg.",
            "All.",
            "Map.",
            "Tema",
            "Zona",
            "Dettaglio",
            "Norme Specifiche",
            "Q.tà* %",
            "LINK"
        ]


        table = QTableWidget()


        table.setColumnCount(
            len(headers)
        )


        table.setHorizontalHeaderLabels(
            headers
        )


        table.setRowCount(
            len(records)
        )


        for row, record in enumerate(
            records
        ):

            values = [

                record["foglio"],
                record["allegato"],
                record["mappale"],
                record["tema"],
                record["zona"],
                record["dettaglio"],
                record["norme"],
                record["percent_v"],
                ""  # La colonna LINK viene popolata con pulsanti cliccabili.

            ]


            for col, value in enumerate(
                values
            ):

                item = QTableWidgetItem(
                    str(value)
                )


                item.setToolTip(
                    str(value)
                )


                item.setTextAlignment(
                    0x0001 | 0x0080
                )


                table.setItem(
                    row,
                    col,
                    item
                )

            # Collegamenti riferiti esclusivamente alla zona/intersezione di questa riga.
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
                        lambda checked=False, value=target: open_document_link(value)
                    )
                    links_layout.addWidget(link_button)

                links_layout.addStretch(1)
                table.setCellWidget(row, 8, links_widget)


        # ============================================================
        # DIMENSIONAMENTO DELLE COLONNE
        # ============================================================

        SHORT_WIDTH = {

            0: 45,
            1: 45,
            2: 55,
            7: 65

        }


        LONG_WIDTH = {

            3: 113,
            4: 113,
            5: 170,
            6: 210,
            8: 190

        }


        header = table.horizontalHeader()


        header.setSectionResizeMode(
            QHeaderView.Fixed
        )


        for column, width in SHORT_WIDTH.items():

            table.setColumnWidth(
                column,
                width
            )


        for column, width in LONG_WIDTH.items():

            table.setColumnWidth(
                column,
                width
            )


        table.setWordWrap(
            True
        )


        for row in range(
            table.rowCount()
        ):

            table.resizeRowToContents(
                row
            )

            # La cella LINK può contenere più titoli su righe distinte.
            link_count = len(records[row].get("links", []))
            if link_count:
                table.setRowHeight(
                    row,
                    max(table.rowHeight(row), 8 + link_count * 23)
                )


        table.verticalHeader().setMinimumSectionSize(
            30
        )


        table.setAlternatingRowColors(
            True
        )


        table.setSelectionBehavior(
            QTableWidget.SelectRows
        )


        table.setEditTriggers(
            QTableWidget.NoEditTriggers
        )


        layout.addWidget(
            table
        )


        if not records:

            label = QLabel(
                "<b>Nessuna intersezione trovata "
                "con i layer selezionati.</b>"
            )


            layout.addWidget(
                label
            )



        # ============================================================
        # FUNZIONE COPIA NEGLI APPUNTI
        # ESCLUDE LA COLONNA LINK
        # ============================================================

        def copia_tabella():

            righe = []

            # Individua le colonne da copiare, escludendo LINK
            colonne = [
                col
                for col in range(table.columnCount())
                if table.horizontalHeaderItem(col).text().strip().upper() != "LINK"
            ]

            # Intestazioni
            headers = [
                table.horizontalHeaderItem(col).text()
                for col in colonne
            ]

            righe.append("\t".join(headers))

            # Dati
            for row in range(table.rowCount()):

                valori = []

                for col in colonne:

                    item = table.item(row, col)

                    valore = item.text() if item else ""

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
        # PULSANTE CHIUDI
        # ============================================================


        # ============================================================
        # GENERAZIONE REPORT WORD
        # ============================================================

        def genera_report_word():

            if not records:

                QMessageBox.information(
                    dialog,
                    "Report Word",
                    "Non ci sono intersezioni da inserire nel report."
                )
                return

            # Nome iniziale del documento.
            default_name = (
                "Report_urbanistico_Foglio_"
                + str(foglio_val)
                + "_Mappale_"
                + str(mappale_val)
                + ".docx"
            )

            # Scelta del percorso di salvataggio.
            output_file_path, selected_filter = QFileDialog.getSaveFileName(
                dialog,
                "Salva report urbanistico",
                os.path.join(
                    project.homePath(),
                    default_name
                ),
                "Documento Word (*.docx)"
            )

            if not output_file_path:
                return

            # Garantisce l'estensione DOCX.
            if not output_file_path.lower().endswith(".docx"):
                output_file_path += ".docx"

            try:

                compile_single_parcel_report(
                    records,
                    output_file_path
                )

            except Exception as e:

                QMessageBox.critical(
                    dialog,
                    "Errore generazione report",
                    "Non è stato possibile generare il documento Word.\n\n"
                    + str(e)
                )

        button_layout = QHBoxLayout()
 
        button_layout.addStretch()

        report_button = QPushButton(
            "Genera report Word"
        )

        report_button.clicked.connect(
            genera_report_word
        )

        button_layout.addWidget(
            report_button
        )

        copy_button = QPushButton(
            "Copia tabella"
        )

        copy_button.clicked.connect(
            copia_tabella
        )


        button_layout.addWidget(
            copy_button
        )


        close_button = QPushButton(
            "Chiudi"
        )


        close_button.clicked.connect(
            dialog.close
        )


        button_layout.addWidget(
            close_button
        )


        layout.addLayout(
            button_layout
        )




        # ============================================================
        # DIALOGO CDU NON BLOCCANTE
        # SEMPRE IN PRIMO PIANO
        # MEMORIA TEMPORANEA DI POSIZIONE E DIMENSIONE
        # ============================================================

        # Associa l'evidenziazione al dialogo corrente.
        dialog._agis_highlight = highlight


        def cleanup_cdu_dialog(result=None, dlg=dialog):
            """Memorizza la geometria della finestra e nasconde l'evidenziazione."""

            # Memorizza posizione e dimensioni per la prossima apertura.
            iface._agis_cdu_geometry = (
                dlg.pos(),
                dlg.size()
            )

            # Nasconde l'evidenziazione della particella.
            dlg._agis_highlight.hide()
            del dlg._agis_highlight

            # Libera il riferimento globale solo se è il dialogo corrente.
            if getattr(iface, "_agis_cdu_dialog", None) is dlg:
                iface._agis_cdu_dialog = None


        # Prima apertura: dimensioni predefinite.
        # Aperture successive: recupera posizione e dimensioni precedenti.
        saved_geometry = iface._agis_cdu_geometry

        if saved_geometry is None:
            dialog.resize(1120, 620)
        else:
            saved_position, saved_size = saved_geometry
            dialog.resize(saved_size)
            dialog.move(saved_position)


        # Pulizia alla chiusura.
        dialog.finished.connect(cleanup_cdu_dialog)

        # Registra il dialogo corrente.
        iface._agis_cdu_dialog = dialog

        # Mantiene il dialogo sempre in primo piano.
        #dialog.setWindowFlag(Qt.WindowStaysOnTopHint, True)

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
                "L'analisi urbanistica non è stata completata.\n\n" + str(e)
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
