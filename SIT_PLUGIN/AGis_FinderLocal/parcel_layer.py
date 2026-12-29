
# -*- coding: utf-8 -*-
"""
===============================================================================
AGis FinderLocal - gestione layer particelle
AGis - Aldo Gessa
Software GIS e strumenti per la gestione territoriale
===============================================================================

COPYRIGHT © 2026 Aldo Gessa - Tutti i diritti riservati.
Il presente software è proprietà intellettuale dell'autore.
È vietata la distribuzione o la modifica non autorizzata.
===============================================================================
Creazione, tematizzazione e popolamento del layer temporaneo.
"""

import os
import xml.etree.ElementTree as ET

from qgis.core import (
    QgsProject, QgsCoordinateTransform, QgsCoordinateReferenceSystem, QgsVectorLayer, QgsFeature,
    QgsField, QgsDistanceArea, QgsVectorLayerSimpleLabeling,
    QgsPalLayerSettings, QgsTextFormat, QgsTextBufferSettings,
    QgsFillSymbol, QgsSingleSymbolRenderer
)
from qgis.PyQt.QtCore import QVariant
from qgis.PyQt.QtGui import QFont, QColor
from qgis.PyQt.QtWidgets import QMessageBox

from .gml_engine import geometria_da_gml, testo_figlio

NOME_GRUPPO = "Particelle archivio local"
CRS_CATASTALE_AUTHID = "EPSG:6706"


def get_memory_layer():
    crs_project = QgsProject.instance().crs().authid()
    layer_name = "__Particelle_LOCAL__ [{}]".format(crs_project)
    layers = QgsProject.instance().mapLayersByName(layer_name)
    return layers[0] if layers else None


def get_group():
    return QgsProject.instance().layerTreeRoot().findGroup(NOME_GRUPPO)


def validate_memory_layer_structure(layer):
    expected_fields = [
        "LOCAL_ID", "NAMESPACE", "Etichetta", "NCR", "COD_COM", "SEZ",
        "FOGLIOW", "ALL", "SV", "MAPPALEW", "AREA", "FID", "FOGLIO",
        "ALLEGATO", "MAPPALE", "SUPCALC"
    ]
    layer_fields = [field.name() for field in layer.fields()]
    return all(field in layer_fields for field in expected_fields)


def protect_layer_structure(layer):
    # Manteniamo il comportamento già collaudato nel prototipo.
    # L'inserimento successivo usa direttamente il provider del layer.
    layer.setReadOnly(True)


def applica_stile_layer(layer):
    progetto = QgsProject.instance()
    percorso_progetto = progetto.fileName()
    cartella_progetto = os.path.dirname(percorso_progetto) if percorso_progetto else ""
    percorso_qml = os.path.join(cartella_progetto, "media", "stili", "__Particelle_WFS__.qml")
    if os.path.isfile(percorso_qml):
        try:
            messaggio, risultato = layer.loadNamedStyle(percorso_qml)
            if risultato:
                layer.triggerRepaint()
                return
        except Exception:
            pass
    simbolo = QgsFillSymbol.createSimple({
        "color": "255,0,0,30", "outline_color": "255,0,0,200",
        "outline_width": "0.8", "outline_width_unit": "MM"
    })
    layer.setRenderer(QgsSingleSymbolRenderer(simbolo))
    impostazioni = QgsPalLayerSettings()
    impostazioni.fieldName = "MAPPALE"
    impostazioni.isExpression = False
    formato = QgsTextFormat()
    font = QFont("Open Sans")
    font.setBold(True)
    font.setPointSize(10)
    formato.setFont(font)
    formato.setSize(10)
    buffer = QgsTextBufferSettings()
    buffer.setEnabled(True)
    buffer.setSize(1.0)
    buffer.setColor(QColor(255, 255, 255))
    formato.setBuffer(buffer)
    impostazioni.setFormat(formato)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(impostazioni))
    layer.setLabelsEnabled(True)
    layer.triggerRepaint()


def ensure_memory_layer(parent=None):
    progetto = QgsProject.instance()
    root = progetto.layerTreeRoot()
    crs_project = progetto.crs()
    authid = crs_project.authid()
    if not authid:
        raise RuntimeError("Il CRS del progetto non è definito.")
    layer = get_memory_layer()
    if layer is not None and not validate_memory_layer_structure(layer):
        raise RuntimeError("Il layer temporaneo esistente ha una struttura attributi incompatibile con FinderLocal.")
    if layer is None:
        layer_name = "__Particelle_LOCAL__ [{}]".format(authid)
        reply = QMessageBox.question(
            parent, "Creazione layer",
            "Le particelle individuate saranno raccolte nel layer temporaneo '{}', dentro il gruppo '{}'.\n\nVuoi procedere?".format(layer_name, NOME_GRUPPO),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes
        )
        if reply != QMessageBox.Yes:
            return None
        layer = QgsVectorLayer("Polygon?crs={}".format(authid), layer_name, "memory")
        if not layer.isValid():
            raise RuntimeError("Impossibile creare il layer temporaneo.")
        provider = layer.dataProvider()
        provider.addAttributes([
            QgsField("LOCAL_ID", QVariant.String), QgsField("NAMESPACE", QVariant.String),
            QgsField("Etichetta", QVariant.String), QgsField("NCR", QVariant.String),
            QgsField("COD_COM", QVariant.String), QgsField("SEZ", QVariant.String),
            QgsField("FOGLIOW", QVariant.String), QgsField("ALL", QVariant.String),
            QgsField("SV", QVariant.String), QgsField("MAPPALEW", QVariant.String),
            QgsField("AREA", QVariant.Double), QgsField("FID", QVariant.Int),
            QgsField("FOGLIO", QVariant.Int), QgsField("ALLEGATO", QVariant.String),
            QgsField("MAPPALE", QVariant.String), QgsField("SUPCALC", QVariant.Double)
        ])
        layer.updateFields()
        progetto.addMapLayer(layer, False)
    group = get_group()
    if group is None:
        group = root.insertGroup(0, NOME_GRUPPO)
    if not group.findLayer(layer.id()):
        group.insertLayer(0, layer)
    custom_order = root.customLayerOrder()
    if layer in custom_order:
        custom_order.remove(layer)
    custom_order.insert(0, layer)
    root.setCustomLayerOrder(custom_order)
    applica_stile_layer(layer)
    return layer


def add_parcel_to_layer(risultato, iface, parent=None):
    progetto = QgsProject.instance()
    layer = ensure_memory_layer(parent)
    if layer is None:
        return False
    geom = geometria_da_gml(risultato["xml"])
    trasformazione = QgsCoordinateTransform(
        QgsCoordinateReferenceSystem(CRS_CATASTALE_AUTHID),
        progetto.crs(), progetto
    )
    geom.transform(trasformazione)
    if geom.isNull() or geom.isEmpty():
        raise RuntimeError("Geometria non valida dopo la trasformazione.")
    ncr = risultato["ncr"]
    existing = [feature for feature in layer.getFeatures() if feature["NCR"] == ncr]
    if existing:
        reply = QMessageBox.question(
            parent, "Particella già presente",
            "La particella {} è già presente nel layer.\n\nVuoi aggiungerla comunque?".format(ncr),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return False
    distance = QgsDistanceArea()
    distance.setSourceCrs(layer.crs(), progetto.transformContext())
    distance.setEllipsoid(progetto.ellipsoid())
    area_mq = distance.measureArea(geom)
    feature = QgsFeature(layer.fields())
    feature.setGeometry(geom)
    dati = risultato
    xml_element = ET.fromstring(dati["xml"])
    feature["LOCAL_ID"] = testo_figlio(xml_element, "INSPIREID_LOCALID")
    feature["NAMESPACE"] = testo_figlio(xml_element, "INSPIREID_NAMESPACE")
    feature["Etichetta"] = testo_figlio(xml_element, "LABEL")
    feature["NCR"] = ncr
    feature["COD_COM"] = dati["codice"]
    feature["SEZ"] = dati.get("sezione") or "_"
    feature["FOGLIOW"] = dati["foglio"]
    feature["ALL"] = dati["allegato"]
    feature["SV"] = dati["sviluppo"]
    feature["MAPPALEW"] = dati["mappale"]
    feature["AREA"] = area_mq
    existing_fids = [f["FID"] for f in layer.getFeatures() if f["FID"] is not None]
    feature["FID"] = max(existing_fids, default=0) + 1
    try:
        feature["FOGLIO"] = int(dati["foglio"])
    except (TypeError, ValueError):
        feature["FOGLIO"] = None
    feature["ALLEGATO"] = "-" if dati["allegato"] == "0" else dati["allegato"]
    feature["MAPPALE"] = dati["mappale"]
    feature["SUPCALC"] = area_mq
    success, features = layer.dataProvider().addFeatures([feature])
    if not success:
        raise RuntimeError("Il provider non è riuscito ad aggiungere la particella.")
    selezione_precedente = layer.selectedFeatureIds()
    layer.dataProvider().forceReload()
    layer.selectByIds([features[0].id()])
    layer.removeSelection()
    layer.selectByIds(selezione_precedente)
    layer.updateExtents()
    layer.triggerRepaint()
    iface.layerTreeView().refreshLayerSymbology(layer.id())
    iface.mapCanvas().refresh()
    protect_layer_structure(layer)
    return True
