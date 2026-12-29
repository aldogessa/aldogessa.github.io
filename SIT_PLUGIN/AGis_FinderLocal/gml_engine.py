
# -*- coding: utf-8 -*-
"""
===============================================================================
AGis FinderLocal - motore di ricerca GML
AGis - Aldo Gessa
Software GIS e strumenti per la gestione territoriale
===============================================================================

COPYRIGHT © 2026 Aldo Gessa - Tutti i diritti riservati.
Il presente software è proprietà intellettuale dell'autore.
È vietata la distribuzione o la modifica non autorizzata.
===============================================================================
Gestione indice comuni, ZIP annidati e ricerca incrementale delle particelle.
"""

import os
import csv
import io
import re
import zipfile
import xml.etree.ElementTree as ET


def nome_locale(tag):
    return tag.split("}")[-1]


def testo_figlio(elemento, nome):
    for child in elemento:
        if nome_locale(child.tag) == nome:
            return (child.text or "").strip()
    return ""


def trova_estensione(elemento):
    for child in elemento:
        if nome_locale(child.tag) != "boundedBy":
            continue
        for sub in child.iter():
            if nome_locale(sub.tag) == "Envelope":
                lower = None
                upper = None
                for corner in sub:
                    nome = nome_locale(corner.tag)
                    if nome == "lowerCorner":
                        lower = corner.text
                    elif nome == "upperCorner":
                        upper = corner.text
                if lower and upper:
                    a = [float(v) for v in lower.split()]
                    b = [float(v) for v in upper.split()]
                    if len(a) >= 2 and len(b) >= 2:
                        # Nel GML catastale esaminato EPSG:6706 è latitudine, longitudine.
                        return (min(a[1], b[1]), min(a[0], b[0]),
                                max(a[1], b[1]), max(a[0], b[0]))
    return None


def analizza_ncr(ncr):
    """
    Analizza i due formati di riferimento catastale:

    Senza sezione:
        G113_003000.36

    Con sezione:
        G113A003000.36

    La sezione, quando presente, sostituisce il carattere underscore.
    """
    try:
        ncr = (ncr or "").strip().upper()

        corrispondenza = re.fullmatch(
            r"([A-Z0-9]{4})(?:_([A-Z0-9]{6})|([A-Z])([A-Z0-9]{6}))\.(.+)",
            ncr
        )

        if not corrispondenza:
            return None

        codice = corrispondenza.group(1)
        zona_senza_sezione = corrispondenza.group(2)
        sezione = corrispondenza.group(3) or ""
        zona_con_sezione = corrispondenza.group(4)

        zona = zona_senza_sezione or zona_con_sezione

        return {
            "codice": codice,
            "zona": zona,
            "sezione": sezione,
            "foglio": zona[:4],
            "allegato": zona[4],
            "sviluppo": zona[5],
            "mappale": corrispondenza.group(5)
        }

    except Exception:
        return None


def geometria_da_gml(xml_feature):
    """Costruisce Polygon/MultiPolygon dai posList, invertendo latitudine/longitudine."""
    from qgis.core import QgsGeometry

    elemento = ET.fromstring(xml_feature)
    poligoni = []
    for polygon in elemento.iter():
        if nome_locale(polygon.tag) != "Polygon":
            continue
        anelli = []
        for ring in polygon.iter():
            if nome_locale(ring.tag) != "LinearRing":
                continue
            poslist = None
            for child in ring.iter():
                if nome_locale(child.tag) == "posList":
                    poslist = child
                    break
            if poslist is None or not poslist.text:
                continue
            valori = [float(v) for v in poslist.text.split()]
            dimensione = int(poslist.attrib.get("srsDimension", "2"))
            if dimensione < 2:
                raise ValueError("Dimensione coordinate GML non valida.")
            if len(valori) % dimensione != 0:
                raise ValueError("Coordinate GML incomplete.")
            coordinate = []
            for i in range(0, len(valori), dimensione):
                latitudine, longitudine = valori[i], valori[i + 1]
                coordinate.append("{:.12f} {:.12f}".format(longitudine, latitudine))
            if len(coordinate) < 4:
                continue
            if coordinate[0] != coordinate[-1]:
                coordinate.append(coordinate[0])
            anelli.append("(" + ", ".join(coordinate) + ")")
        if anelli:
            poligoni.append(anelli)
    if not poligoni:
        raise ValueError("Nessun poligono valido trovato nella feature GML.")
    if len(poligoni) == 1:
        wkt = "POLYGON(" + ", ".join(poligoni[0]) + ")"
    else:
        wkt = "MULTIPOLYGON(" + ", ".join("(" + ", ".join(a) + ")" for a in poligoni) + ")"
    geometria = QgsGeometry.fromWkt(wkt)
    if geometria.isNull() or geometria.isEmpty():
        raise ValueError("Impossibile costruire la geometria della particella.")
    if not geometria.isGeosValid():
        raise ValueError("La geometria GML non supera il controllo di validità.")
    return geometria


def carica_comuni(percorso_csv):
    comuni = {}
    with open(percorso_csv, "r", encoding="utf-8-sig", newline="") as file:
        lettore = csv.DictReader(file)
        for riga in lettore:
            codice = (riga.get("cod_com") or "").strip()
            comune = (riga.get("comune") or "").strip()
            if codice and comune:
                comuni[codice] = comune
    return sorted([(nome, codice) for codice, nome in comuni.items()], key=lambda x: x[0].casefold())


def apri_gml_comunale(percorso_zip, codice_comune):
    archivio_regionale = zipfile.ZipFile(percorso_zip, "r")
    try:
        for nome_provinciale in archivio_regionale.namelist():
            if not nome_provinciale.lower().endswith(".zip"):
                continue
            dati_provinciali = archivio_regionale.read(nome_provinciale)
            with zipfile.ZipFile(io.BytesIO(dati_provinciali), "r") as archivio_provinciale:
                for nome_comunale in archivio_provinciale.namelist():
                    base = os.path.basename(nome_comunale)
                    if not base.lower().endswith(".zip"):
                        continue
                    if not base.upper().startswith(codice_comune.upper() + "_"):
                        continue
                    dati_comunali = archivio_provinciale.read(nome_comunale)
                    archivio_comunale = zipfile.ZipFile(io.BytesIO(dati_comunali), "r")
                    for nome_gml in archivio_comunale.namelist():
                        if nome_gml.lower().endswith("_ple.gml"):
                            return archivio_regionale, archivio_comunale, archivio_comunale.open(nome_gml)
                    archivio_comunale.close()
        archivio_regionale.close()
        raise FileNotFoundError("Archivio GML delle particelle non trovato per il comune selezionato.")
    except Exception:
        archivio_regionale.close()
        raise


def cerca_particella(percorso_zip, codice_comune, foglio, mappale, progress):
    risultati = []
    archivio_regionale = archivio_comunale = file_gml = None
    try:
        archivio_regionale, archivio_comunale, file_gml = apri_gml_comunale(percorso_zip, codice_comune)
        conteggio = 0
        for evento, elemento in ET.iterparse(file_gml, events=("end",)):
            if nome_locale(elemento.tag) != "CadastralParcel":
                continue
            conteggio += 1
            ncr = testo_figlio(elemento, "NATIONALCADASTRALREFERENCE")
            dati = analizza_ncr(ncr)
            if dati and dati["codice"].upper() == codice_comune.upper() and dati["foglio"] == foglio and dati["mappale"] == mappale:
                estensione = trova_estensione(elemento)
                if estensione:
                    xml_feature = ET.tostring(elemento, encoding="unicode")
                    risultati.append({
                        "ncr": ncr,
                        "codice": dati["codice"],
                        "zona": dati["zona"],
                        "sezione": dati["sezione"],
                        "foglio": dati["foglio"],
                        "allegato": dati["allegato"],
                        "sviluppo": dati["sviluppo"],
                        "mappale": dati["mappale"],
                        "estensione": estensione,
                        "xml": xml_feature
                    })
            elemento.clear()
            if conteggio % 500 == 0:
                progress.setLabelText("Esaminate {:,} particelle...".format(conteggio))
                progress.setValue(min(progress.value() + 1, 99))
                from qgis.PyQt.QtWidgets import QApplication
                QApplication.processEvents()
                if progress.wasCanceled():
                    raise InterruptedError("Ricerca annullata.")
        progress.setValue(100)
        return risultati, conteggio
    finally:
        if file_gml:
            file_gml.close()
        if archivio_comunale:
            archivio_comunale.close()
        if archivio_regionale:
            archivio_regionale.close()
