# -*- coding: utf-8 -*-

def classFactory(iface):
    from .agis_tutorial import AgisTutorial
    return AgisTutorial(iface)
