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
VERSIONE STABILE E FUNZIONATE AL 19.12.2026
===============================================================================
ANALISI URBANISTICA PARTICELLA
Azione da installare sul layer particelle.
Utilizza il motore AGis_IntersectionEngine.py.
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
        "00_REPORT_Schema.docx"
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
        "T010101_ZONIZZAZIONE_VIGENTE_ab1d7544_a791_4094_bd62_1b5c79ce0698",
        "T020201_FASCE_ART_30TER_676e6ed8_2690_4c6d_a24e_3847b3482828",
        "T020301_PERICOLOSITA_IDRAULICA_VIGENTE_967d343d_9e5e_49d2_8d7a_fc68648c1862",
        "T020401_PERICOLO_FRANA_VIGENTE_c0c02102_add4_469a_ad5b_d13dbf51d4ad",
        "T020501_RISCHIO_IDRAULICO_5571db8d_84b9_474c_97d7_e8aaadaf9be1",
        "T020601_RISCHIO_FRANA_7bc80673_0b24_4569_95f6_267b280ae0b0",
        "T030101_AREE_INCENDIATE_8fa9b765_b58e_4220_ad98_faaebdabd4dc",
        "T040201_FASCIA_150MT_ACQUE_PUBBLICHE_0cea6c1d_d63e_49a2_902f_14a816be7df4",
        "T040301_LAGHI_a0a1f85b_4ff9_4107_8b9c_90b15928dd7c",
        "T040401_FASCIA_300MT_LAGHI_db3adaa1_836e_4dff_ae81_6342f13bc6d7",
        "T040501_USI_CIVICI_70c71919_4270_4aa5_8726_bc35f084ea90",
        "T050301_FASCIA_150MT_FIUMI_MAPPATI_b3ac42f7_e965_4ce8_9216_22804c6bd958",
        "T050401_LAGHI_STAGNI_10630cba_75ae_47f2_aac5_8bb50dfb9024",
        "T050501_FASCIA_300MT_LAGHI_STAGNI_7a144963_50d9_4cf5_a24b_50991b7aec8a",
        "T050601_AREE_BOSCATE_6307084e_7064_48e6_8a7d_49fbb378e6d3",
        "T050701_CENTRO_MATRICE_87559ab8_96f7_4b34_a768_ac21b2891a37",
        "T050901_FASCIA_RISP_IMM_TIP_29722617_89ec_4b81_95b8_cea8bca7cb18",
        "T051001_AREE_GEST_ENTE_FORESTE_59af63e1_c566_434e_9a6b_966e8733fb9e",
        "T051101_AREE_DEGRADATE_SCAVI_6e9a996c_9a86_487d_b69b_f87b75751e98",
        "T051301_ASSETTO_INSEDIATIVO_34c3010b_aa57_4a3d_8d56_484407639d2d",
        "T051401_ASSETTO_AMBIENTALE_f443cd16_a46b_4b58_8a22_d2933f20a737",
        "T060101_VINCOLI_IDROG_FORESTALI_9cf8e79d_4bf8_4169_aa60_ac9053250cac"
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
