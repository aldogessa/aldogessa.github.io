# -*- coding: utf-8 -*-
"""
AGis Catasto Finder – Plugin QGIS
Autore: Aldo Gessa (AGis)
"""

def classFactory(iface):
    from .CatastoFinder import CatastoFinderPlugin
    return CatastoFinderPlugin(iface)
