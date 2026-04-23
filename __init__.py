def classFactory(iface):
    from .ditch_processor import DitchesProcessor
    return DitchesProcessor(iface)
