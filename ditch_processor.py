import os
from qgis.PyQt.QtWidgets import QAction
from qgis.PyQt.QtGui import QIcon


class DitchesProcessor:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dialog = None

    def initGui(self):
        icon_path = os.path.join(os.path.dirname(__file__), "icon.png")
        icon = QIcon(icon_path) if os.path.exists(icon_path) else QIcon()
        self.action = QAction(icon, "Ditches Processor", self.iface.mainWindow())
        self.action.triggered.connect(self.run)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToMenu("&Ditches Tools", self.action)

    def unload(self):
        self.iface.removePluginMenu("&Ditches Tools", self.action)
        self.iface.removeToolBarIcon(self.action)
        del self.action

    def run(self):
        from .dialog import DitchesProcessorDialog
        if self.dialog is None:
            self.dialog = DitchesProcessorDialog(self.iface, self.iface.mainWindow())
        self.dialog.show()
        self.dialog.raise_()
        self.dialog.activateWindow()
