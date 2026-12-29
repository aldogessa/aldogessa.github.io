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
MOTORE UNICO E GENERICO DI INTERSEZIONE PARTICELLE E LAYER TEMATICI
(Necessita della struttura predefinita dei layer)
29.12.2026
===============================================================================
AGis - Aldo Gessa
AGis_IntersectionEngine.py

Motore autonomo per:
- Intersezione particelle × layer tematici
- Ricerca spaziale delle geometrie pertinenti
- Riproiezione dei tematismi nel CRS delle particelle
- Normalizzazione geometrie Z/M
- Merge dei layer tematici pertinenti
- Calcolo delle percentuali di intersezione

Il modulo non gestisce:
- Selezione delle particelle
- Individuazione dei layer tematici nel progetto
- Interfaccia grafica
- Produzione di record o documenti

INPUT:
    parcels_layer
        Layer contenente esclusivamente le particelle da analizzare.

    thematic_layers
        Lista dei layer tematici da verificare.

OUTPUT:
    QgsVectorLayer
        Layer completo delle intersezioni.

    None
        Se nessun tematismo interseca le particelle.

Versione: 1.0
Novembre 2026
==========================================================================
"""

# ============================================================
# IMPORT
# ============================================================

import processing

from qgis.core import (
    QgsProject,
    QgsVectorLayer,
    QgsFeature,
    QgsField,
    QgsWkbTypes,
    QgsGeometry,
    QgsFeatureRequest,
    QgsCoordinateTransform,
    QgsSpatialIndex
)

from qgis.PyQt.QtCore import QVariant


# ============================================================
# FUNZIONI DI SUPPORTO
# ============================================================

def _create_memory_layer(source_layer, name, target_crs=None):

    geometry_type = QgsWkbTypes.displayString(
        source_layer.wkbType()
    )

    memory_layer = QgsVectorLayer(
        geometry_type,
        name,
        "memory"
    )

    if target_crs is None:
        target_crs = source_layer.crs()

    memory_layer.setCrs(target_crs)

    provider = memory_layer.dataProvider()

    provider.addAttributes(
        list(source_layer.fields())
    )

    memory_layer.updateFields()

    return memory_layer


# ============================================================
# PREPARAZIONE PARTICELLE
# ============================================================

def _prepare_parcels(parcels_layer):

    """
    Crea una copia temporanea delle particelle ricevute.

    Aggiunge FK_SRC se assente, utilizzando il campo fid
    per mantenere il riferimento alla particella originale.
    """

    source_fields = list(parcels_layer.fields())

    field_names = [
        field.name().upper()
        for field in source_fields
    ]

    fk_src_exists = "FK_SRC" in field_names

    fid_index = next(
        (
            i for i, field in enumerate(source_fields)
            if field.name().lower() == "fid"
        ),
        -1
    )

    fk_src_field = None

    if not fk_src_exists:

        if fid_index >= 0:

            original_field = source_fields[fid_index]

            fk_src_field = QgsField(
                "FK_SRC",
                original_field.type(),
                original_field.typeName(),
                original_field.length(),
                original_field.precision()
            )

        else:

            fk_src_field = QgsField(
                "FK_SRC",
                QVariant.Int
            )

    memory_layer = QgsVectorLayer(
        QgsWkbTypes.displayString(
            parcels_layer.wkbType()
        ),
        "AGis_Particelle_Input",
        "memory"
    )

    memory_layer.setCrs(
        parcels_layer.crs()
    )

    provider = memory_layer.dataProvider()

    fields = list(source_fields)

    if fk_src_field is not None:
        fields.append(fk_src_field)

    provider.addAttributes(fields)

    memory_layer.updateFields()

    features = []

    for source_feature in parcels_layer.getFeatures():

        geometry = QgsGeometry(
            source_feature.geometry()
        )

        if geometry.isNull() or geometry.isEmpty():
            continue

        feature = QgsFeature(
            memory_layer.fields()
        )

        feature.setGeometry(geometry)

        attributes = source_feature.attributes()

        if not fk_src_exists:

            if fid_index >= 0:
                fk_value = attributes[fid_index]
            else:
                fk_value = source_feature.id()

            attributes.append(fk_value)

        feature.setAttributes(attributes)

        features.append(feature)

    if features:
        provider.addFeatures(features)

    memory_layer.updateExtents()

    if memory_layer.featureCount() == 0:

        raise ValueError(
            "Il layer delle particelle non contiene geometrie valide."
        )

    return memory_layer


# ============================================================
# INDICE SPAZIALE DELLE PARTICELLE
# ============================================================

def _build_parcel_index(parcels_layer):

    """
    Costruisce l'indice spaziale delle particelle.

    L'indice viene utilizzato per individuare rapidamente
    le particelle potenzialmente interessate da ogni
    geometria tematica.
    """

    spatial_index = QgsSpatialIndex()

    parcel_geometries = {}

    for feature in parcels_layer.getFeatures():

        geometry = feature.geometry()

        if geometry.isNull() or geometry.isEmpty():
            continue

        spatial_index.addFeature(feature)

        parcel_geometries[feature.id()] = QgsGeometry(
            geometry
        )

    return spatial_index, parcel_geometries


# ============================================================
# FILTRAGGIO LAYER TEMATICI
# ============================================================

def _filter_thematic_layer(
    thematic_layer,
    parcels_layer,
    parcel_index,
    parcel_geometries
):

    """
    Estrae dal layer tematico esclusivamente le geometrie
    che intersecano almeno una delle particelle.

    Le geometrie tematiche vengono riproiettate nel CRS
    delle particelle.

    L'indice spaziale delle particelle limita i controlli
    geometrici alle sole particelle candidate.
    """

    project = QgsProject.instance()

    parcel_crs = parcels_layer.crs()
    thematic_crs = thematic_layer.crs()

    # --------------------------------------------------------
    # TRASFORMAZIONI CRS
    # --------------------------------------------------------

    same_crs = (
        parcel_crs == thematic_crs
    )

    if not same_crs:

        thematic_to_parcel = QgsCoordinateTransform(
            thematic_crs,
            parcel_crs,
            project
        )

        parcel_to_thematic = QgsCoordinateTransform(
            parcel_crs,
            thematic_crs,
            project
        )

        # Trasformazione del solo rettangolo d'ingombro,
        # necessaria per interrogare il provider tematico.
        filter_rect = parcel_to_thematic.transformBoundingBox(
            parcels_layer.extent()
        )

    else:

        thematic_to_parcel = None

        filter_rect = parcels_layer.extent()

    # --------------------------------------------------------
    # RICERCA CANDIDATI NEL PROVIDER TEMATICO
    # --------------------------------------------------------

    request = QgsFeatureRequest()

    request.setFilterRect(filter_rect)

    memory_layer = QgsVectorLayer(
        QgsWkbTypes.displayString(
            thematic_layer.wkbType()
        ),
        thematic_layer.name() + "_AGis_Filtered",
        "memory"
    )

    memory_layer.setCrs(parcel_crs)

    provider = memory_layer.dataProvider()

    provider.addAttributes(
        list(thematic_layer.fields())
    )

    memory_layer.updateFields()

    relevant_features = []

    for thematic_feature in thematic_layer.getFeatures(request):

        source_geometry = thematic_feature.geometry()

        if source_geometry.isNull() or source_geometry.isEmpty():
            continue

        # ----------------------------------------------------
        # RPROIEZIONE DELLA GEOMETRIA TEMATICA
        # ----------------------------------------------------

        geometry = QgsGeometry(
            source_geometry
        )

        if not same_crs:

            geometry.transform(
                thematic_to_parcel
            )

        # ----------------------------------------------------
        # RICERCA PARTICELLE CANDIDATE
        # ----------------------------------------------------

        candidate_ids = parcel_index.intersects(
            geometry.boundingBox()
        )

        if not candidate_ids:
            continue

        intersects_parcel = False

        # ----------------------------------------------------
        # CONTROLLO GEOMETRICO ESATTO
        # ----------------------------------------------------

        for parcel_id in candidate_ids:

            parcel_geometry = parcel_geometries.get(
                parcel_id
            )

            if parcel_geometry is None:
                continue

            if geometry.intersects(parcel_geometry):

                intersects_parcel = True
                break

        if not intersects_parcel:
            continue

        # ----------------------------------------------------
        # CONSERVAZIONE FEATURE TEMATICA
        # ----------------------------------------------------

        feature = QgsFeature(
            memory_layer.fields()
        )

        feature.setGeometry(geometry)

        feature.setAttributes(
            thematic_feature.attributes()
        )

        relevant_features.append(feature)

    # --------------------------------------------------------
    # NESSUNA GEOMETRIA PERTINENTE
    # --------------------------------------------------------

    if not relevant_features:
        return None

    provider.addFeatures(
        relevant_features
    )

    memory_layer.updateExtents()

    return memory_layer


# ============================================================
# NORMALIZZAZIONE GEOMETRIE Z/M
# ============================================================

def _normalize_geometry(layer):

    """
    Rimuove le dimensioni Z e M quando presenti.
    """

    wkb_type = layer.wkbType()

    has_z = QgsWkbTypes.hasZ(wkb_type)
    has_m = QgsWkbTypes.hasM(wkb_type)

    if not has_z and not has_m:
        return layer

    result = processing.run(
        "native:dropmzvalues",
        {
            "INPUT": layer,
            "DROP_M_VALUES": True,
            "DROP_Z_VALUES": True,
            "OUTPUT": "TEMPORARY_OUTPUT"
        }
    )

    return result["OUTPUT"]


# ============================================================
# CALCOLO PERCENTUALI
# ============================================================

def _calculate_percentages(intersection_layer):

    """
    Aggiunge e valorizza:

        PERCENT
        PERCENT_V

    La superficie di riferimento è SUPCALC.
    """

    field_names = [
        field.name()
        for field in intersection_layer.fields()
    ]

    upper_names = [
        name.upper()
        for name in field_names
    ]

    # --------------------------------------------------------
    # INDIVIDUAZIONE SUPCALC
    # --------------------------------------------------------

    supcalc_index = next(
        (
            i for i, name in enumerate(upper_names)
            if name == "SUPCALC"
        ),
        -1
    )

    if supcalc_index < 0:

        supcalc_index = next(
            (
                i for i, name in enumerate(upper_names)
                if name.startswith("SUPCALC")
            ),
            -1
        )

    if supcalc_index < 0:

        raise ValueError(
            "Campo SUPCALC non trovato nel layer di intersezione."
        )

    # --------------------------------------------------------
    # VERIFICA CAMPI TECNICI
    # --------------------------------------------------------

    if "PERCENT" in upper_names or "PERCENT_V" in upper_names:

        raise ValueError(
            "Il layer di intersezione contiene già "
            "uno o più campi PERCENT/PERCENT_V."
        )

    # --------------------------------------------------------
    # AGGIUNTA CAMPI
    # --------------------------------------------------------

    provider = intersection_layer.dataProvider()

    provider.addAttributes([
        QgsField("PERCENT", QVariant.Int),
        QgsField("PERCENT_V", QVariant.String)
    ])

    intersection_layer.updateFields()

    percent_index = intersection_layer.fields().indexFromName(
        "PERCENT"
    )

    percent_v_index = intersection_layer.fields().indexFromName(
        "PERCENT_V"
    )

    # --------------------------------------------------------
    # POPOLAMENTO
    # --------------------------------------------------------

    if not intersection_layer.startEditing():

        raise RuntimeError(
            "Impossibile avviare la modifica del layer di intersezione."
        )

    for feature in intersection_layer.getFeatures():

        geometry = feature.geometry()

        if geometry.isNull() or geometry.isEmpty():
            continue

        area = geometry.area()

        value = feature.attribute(
            supcalc_index
        )

        try:

            supcalc = float(
                str(value).replace(",", ".")
            )

        except (TypeError, ValueError):

            supcalc = 0.0

        if supcalc > 0:

            percentage = (
                area / supcalc
            ) * 100.0

        else:

            percentage = 0.0

        rounded_percentage = int(
            round(percentage)
        )

        if percentage > 0 and rounded_percentage == 0:

            percentage_display = "<1"

        else:

            percentage_display = str(
                rounded_percentage
            )

        intersection_layer.changeAttributeValue(
            feature.id(),
            percent_index,
            rounded_percentage
        )

        intersection_layer.changeAttributeValue(
            feature.id(),
            percent_v_index,
            percentage_display
        )

    # --------------------------------------------------------
    # SALVATAGGIO MODIFICHE
    # --------------------------------------------------------

    if not intersection_layer.commitChanges():

        errors = intersection_layer.commitErrors()

        raise RuntimeError(
            "Errore nel salvataggio dei campi percentuali: "
            + "; ".join(errors)
        )

    return intersection_layer


# ============================================================
# MOTORE PRINCIPALE
# ============================================================

def run_intersections(
    parcels_layer,
    thematic_layers
):

    """
    Esegue l'intero processo di intersezione.

    Parametri
    ---------
    parcels_layer:
        Layer contenente esclusivamente le particelle
        da analizzare.

    thematic_layers:
        Lista dei layer tematici da verificare.

    Restituisce
    -----------
    QgsVectorLayer:
        Layer completo delle intersezioni.

    None:
        Se nessun layer tematico contiene geometrie
        che intersecano le particelle.
    """

    # ========================================================
    # VERIFICA INPUT
    # ========================================================

    if parcels_layer is None or not parcels_layer.isValid():

        raise ValueError(
            "Layer delle particelle non valido."
        )

    if not thematic_layers:

        raise ValueError(
            "La lista dei layer tematici è vuota."
        )

    if QgsWkbTypes.geometryType(
        parcels_layer.wkbType()
    ) != QgsWkbTypes.PolygonGeometry:

        raise ValueError(
            "Il layer delle particelle deve essere poligonale."
        )

    for layer in thematic_layers:

        if layer is None or not layer.isValid():

            raise ValueError(
                "Uno dei layer tematici non è valido."
            )

        if QgsWkbTypes.geometryType(
            layer.wkbType()
        ) != QgsWkbTypes.PolygonGeometry:

            raise ValueError(
                "Il layer tematico '"
                + layer.name()
                + "' non è poligonale."
            )

    # ========================================================
    # PREPARAZIONE PARTICELLE
    # ========================================================

    parcels_work = _prepare_parcels(
        parcels_layer
    )

    # ========================================================
    # INDICE SPAZIALE PARTICELLE
    # ========================================================

    parcel_index, parcel_geometries = _build_parcel_index(
        parcels_work
    )

    # ========================================================
    # FILTRAGGIO TEMATISMI
    # ========================================================

    filtered_layers = []

    for thematic_layer in thematic_layers:

        filtered_layer = _filter_thematic_layer(
            thematic_layer,
            parcels_work,
            parcel_index,
            parcel_geometries
        )

        # Si includono nel merge soltanto i layer
        # che contengono almeno una geometria pertinente.

        if filtered_layer is not None:

            filtered_layers.append(
                filtered_layer
            )

    # ========================================================
    # NESSUN TEMATISMO INTERESSATO
    # ========================================================

    if not filtered_layers:
        return None

    # ========================================================
    # NORMALIZZAZIONE Z/M
    # ========================================================

    normalized_layers = []

    for layer in filtered_layers:

        normalized_layer = _normalize_geometry(
            layer
        )

        normalized_layers.append(
            normalized_layer
        )

    # ========================================================
    # MERGE TEMATISMI
    # ========================================================

    target_crs = (
        parcels_work.crs().authid()
        or parcels_work.crs().toWkt()
    )

    merge_result = processing.run(
        "native:mergevectorlayers",
        {
            "LAYERS": normalized_layers,
            "CRS": target_crs,
            "OUTPUT": "TEMPORARY_OUTPUT"
        }
    )

    merged_layer = merge_result["OUTPUT"]

    # ========================================================
    # INTERSECTION
    # ========================================================

    intersection_result = processing.run(
        "native:intersection",
        {
            "INPUT": parcels_work,
            "OVERLAY": merged_layer,
            "INPUT_FIELDS": [],
            "OVERLAY_FIELDS": [],
            "OUTPUT": "TEMPORARY_OUTPUT"
        }
    )

    intersection_layer = intersection_result["OUTPUT"]

    # ========================================================
    # CALCOLO PERCENTUALI
    # ========================================================

    intersection_layer = _calculate_percentages(
        intersection_layer
    )

    # ========================================================
    # RESTITUZIONE RISULTATO
    # ========================================================

    return intersection_layer
