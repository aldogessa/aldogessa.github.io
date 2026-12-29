# -*- coding: utf-8 -*-
"""AGis FinderLocal - plugin QGIS."""


def classFactory(iface):
    from .plugin import AGisFinderLocal
    return AGisFinderLocal(iface)
