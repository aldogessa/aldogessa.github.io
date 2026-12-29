# -*- coding: utf-8 -*-

def classFactory(iface):
    from .copia_action_da_layer import CopiaActionDaLayer
    return CopiaActionDaLayer(iface)