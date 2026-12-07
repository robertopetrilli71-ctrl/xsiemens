import os
import socket
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt, QTimer, QUrl
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QLabel,
    QPushButton,
    QToolButton,
)
from s7 import Server as SimulatedPLC
from s7 import SrvArea, util

from monitor_s7.dialogs import BlockDialog, InfoDialog, ServerDialog, VariableDialog
from monitor_s7.grid import OFFLINE_BACKGROUND, STATUS, VALUE
from monitor_s7.project import Block, Endpoint, Project, Server, load_project
from monitor_s7.style import EXAMPLE, install_style
from monitor_s7.types import Variable
from monitor_s7.window import MainWindow


class MonitorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        install_style(cls.app)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        settings = QSettings(str(self.folder / "test.ini"), QSettings.Format.IniFormat)
        # Older installations may still have the path of a valid last-opened project.
        settings.setValue("file/ultimo", str(EXAMPLE))
        self.window = MainWindow(settings=settings)
        self.window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.window.show()
        self.app.processEvents()
        self.grid = self.window.grid

    def wait_for(self, condition, timeout=6):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.app.processEvents()
            if condition():
                return
            time.sleep(.005)
        self.fail("Condizione non soddisfatta nel tempo previsto")

    def tearDown(self):
        self.window.engine.stop()
        self.wait_for(lambda: not self.window.engine.draining)
        self.window.dirty = False
        self.window.close()
        self.app.processEvents()

    def test_info_menu_logo_and_portal(self):
        menu_button = self.window.findChild(QToolButton, "infoMenu")
        self.assertEqual(menu_button.text(), "Info")
        with patch("monitor_s7.dialogs.QDesktopServices.openUrl", return_value=True) as launch:
            menu_button.menu().actions()[0].trigger()
            self.app.processEvents()
            dialog = QApplication.activeModalWidget()
            self.assertIsInstance(dialog, InfoDialog)
            labels = dialog.findChildren(QLabel)
            logo = next(widget for widget in labels if widget.accessibleName() == "Logo Hicks")
            self.assertFalse(logo.pixmap().isNull())
            link = next(widget for widget in labels if "https://www.xhicks.com/" in widget.text())
            launch.assert_not_called()
            QTest.mouseClick(link, Qt.MouseButton.LeftButton, pos=link.rect().center())
            launch.assert_called_once_with(QUrl("https://www.xhicks.com/"))
            dialog.findChild(QPushButton, "primary").click()
            self.app.processEvents()
            self.assertIsNone(QApplication.activeModalWidget())

    def test_file_navigation_and_mapping_dialogs(self):
        w = self.window
        self.assertIsNone(w.path)
        self.assertEqual(w.grid.proxy.rowCount(), 0)
        self.assertEqual(w.sidebar.tree.topLevelItemCount(), 0)
        self.assertFalse(w.sync.isEnabled())
        self.assertFalse(w.dirty)
        self.assertTrue(w.open_path(EXAMPLE))
        self.assertEqual(w.grid.proxy.rowCount(), 11)
        w.sidebar.tree.setCurrentItem(w.sidebar.tree.topLevelItem(0).child(1))
        self.assertEqual(w.sidebar.variables.count(), 2)
        w.sidebar.variables.setCurrentRow(0)
        self.assertEqual(self.grid.binding_at(self.grid.table.currentIndex()).var.name, "Codice ordine")
        self.grid.search.setText("DB250")
        self.assertEqual(self.grid.proxy.rowCount(), 5)
        w.file_actions["Nuovo progetto"].trigger()
        self.assertEqual(w.grid.model.rowCount(), 0)
        self.assertFalse(w.sync.isEnabled())

        def fill_server():
            dialog = QApplication.activeModalWidget()
            self.assertIsInstance(dialog, ServerDialog)
            dialog.ip.setText("127.0.0.1")
            dialog.name_input.setText("Prova")
            dialog.ok.click()
        QTimer.singleShot(0, fill_server)
        w.sidebar.add_server.click()

        def fill_db():
            dialog = QApplication.activeModalWidget()
            self.assertIsInstance(dialog, BlockDialog)
            dialog.number.setValue(999)
            dialog.ok.click()
        QTimer.singleShot(0, fill_db)
        w.sidebar.add_db.click()

        def fill_var():
            dialog = QApplication.activeModalWidget()
            self.assertIsInstance(dialog, VariableDialog)
            dialog.name_input.setText("Lotto")
            dialog.kind.setCurrentText("BOOL")
            self.assertTrue(dialog.bit_field.isVisible())
            dialog.kind.setCurrentText("STRING")
            self.assertFalse(dialog.bit_field.isVisible())
            self.assertTrue(dialog.length_field.isVisible())
            dialog.length.setValue(18)
            dialog.offset.setValue(80)
            dialog.ok.click()
        QTimer.singleShot(0, fill_var)
        w.sidebar.add_var.click()
        self.assertEqual(w.grid.model.rows[0].var.type_label, "STRING[18]")
        self.assertTrue(w.dirty)
        path = self.folder / "Linea prova.yaml"
        with patch.object(QFileDialog, "exec", return_value=True), \
             patch.object(QFileDialog, "selectedFiles", return_value=[str(path)]):
            w.file_actions["Salva con nome…"].trigger()
        self.assertEqual(path.name, w.filename)
        self.assertFalse(w.dirty)
        self.assertEqual(load_project(path), w.project)
        w.interval.setValue(250)
        w.file_actions["Salva"].trigger()
        self.assertEqual(load_project(path).interval, 250)
        w.new_project()
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
            w.file_actions["Apri…"].trigger()
        self.assertEqual(w.grid.model.rowCount(), 1)
        self.assertEqual(w.project.servers[0].blocks[0].variables[0].offset, 80)

    def test_poll_edit_commit_cancel_and_stop(self):
        plc = SimulatedPLC()
        data = bytearray(80)
        util.set_int(data, 0, 1200)
        util.set_string(data, 4, "OF-1", 18)
        plc.register_area(SrvArea.DB, 999, data)
        plc.start_to("127.0.0.1", 0)
        self.addCleanup(plc.stop)
        port = plc.server_socket.getsockname()[1]
        ep = Endpoint("127.0.0.1", port)
        fields = [Variable("Target", "INT", 0, "lettura_scrittura"),
                  Variable("Ordine", "STRING", 4, "scrittura", length=18),
                  Variable("Contatore", "UDINT", 30)]
        offline = socket.socket()
        offline.bind(("127.0.0.1", 0))
        self.addCleanup(offline.close)
        other = Endpoint("127.0.0.1", offline.getsockname()[1])
        w = self.window
        w._replace(Project(65, [Server(ep, "Prova", [Block(999, "Dati", fields)]),
                                Server(other, "Scollegato", [Block(10, "Stati", [Variable("Stato", "INT", 0)]),
                                                            Block(11, "Ordini", [Variable("Ordine", "INT", 0)])])]), None)
        w.sync.click()
        model = self.grid.model
        target, order = model.rows[:2]
        state = model.states[target]
        self.wait_for(lambda: state.value == "1200")
        self.assertIsNone(model.states[order].value)
        idx = self.grid.proxy.index(0, VALUE)
        self.grid.table.setCurrentIndex(idx)
        self.grid.table.edit_value.emit()
        self.grid.editor.input.setText("1250")
        util.set_int(data, 0, 1190)
        self.wait_for(lambda: state.value == "1190")
        self.assertEqual(self.grid.editor.text(), "1250")
        self.assertEqual(util.get_int(data, 0), 1190)
        QTest.keyClick(self.grid.editor.input, Qt.Key.Key_Escape)
        self.wait_for(lambda: self.grid.editor is None)
        self.assertEqual(util.get_int(data, 0), 1190)

        self.grid.begin_edit(target)
        self.grid.editor.input.setText("40000")
        self.grid.confirm_edit()
        self.assertIsNotNone(self.grid.editor)
        self.assertIsNone(state.pending)
        self.grid.editor.input.setText("1250")
        QTest.keyClick(self.grid.editor.input, Qt.Key.Key_Return)
        self.wait_for(lambda: self.grid.editor is None)
        self.wait_for(lambda: state.pending is None and state.value == "1250")
        self.assertEqual(util.get_int(data, 0), 1250)

        self.grid.begin_edit(order)
        self.grid.confirm_edit()
        self.assertIsNone(self.grid.editor)
        self.assertIsNone(model.states[order].pending)
        self.assertEqual(util.get_string(data, 4), "OF-1")
        self.grid.begin_edit(order)
        self.grid.editor.input.setText("OF-2")
        self.grid.confirm_edit()
        self.wait_for(lambda: model.states[order].value == "OF-2")
        util.set_string(data, 4, "PLC", 18)
        self.wait_for(lambda: model.links[other][0] == "offline")
        for i, binding in enumerate(model.rows):
            for col in range(model.columnCount()):
                self.assertEqual(model.index(i, col).data(Qt.ItemDataRole.BackgroundRole),
                                 OFFLINE_BACKGROUND if binding.endpoint == other else None)
        self.assertEqual(model.states[order].value, "OF-2")
        self.assertEqual(model.links[ep][0], "online")
        self.grid.table.setCurrentIndex(self.grid.proxy.index(2, VALUE))
        self.grid.table.edit_value.emit()
        self.assertIsNone(self.grid.editor)

        # A stopped session must not replay writes when a project is reopened.
        w.interval.setValue(60_000)
        self.grid.begin_edit(target)
        self.grid.editor.input.setText("1400")
        self.grid.confirm_edit()
        self.assertEqual(state.pending, "1400")
        w.sync.click()
        self.wait_for(lambda: not w.engine.draining)
        self.assertIsNone(state.pending)
        self.assertIsNone(model.index(3, 0).data(Qt.ItemDataRole.BackgroundRole))
        w.sync.click()
        self.wait_for(lambda: state.value == "1250")
        self.assertEqual(util.get_int(data, 0), 1250)

    def test_denied_write_reconnect_and_switch_project(self):
        plc = SimulatedPLC()
        data = bytearray(8)
        util.set_int(data, 0, 7)
        plc.register_area(SrvArea.DB, 100, data, read_only=True)
        plc.start_to("127.0.0.1", 0)
        self.addCleanup(plc.stop)
        port = plc.server_socket.getsockname()[1]
        ep = Endpoint("127.0.0.1", port)
        var = Variable("Prova", "INT", 0, "lettura_scrittura")
        w = self.window
        w._replace(Project(50, [Server(ep, "Prova", [Block(100, "Dati", [var])])]), None)
        w.sync.click()
        model = self.grid.model
        row = model.rows[0]
        state = model.states[row]
        self.wait_for(lambda: state.value == "7")
        self.grid.begin_edit(row)
        self.grid.editor.input.setText("12")
        self.grid.confirm_edit()
        self.wait_for(lambda: bool(state.write_error))
        self.assertIsNone(model.index(0, 0).data(Qt.ItemDataRole.BackgroundRole))
        self.assertIsNone(state.pending)
        self.assertEqual(data[:2], b"\x00\x07")
        self.grid.begin_edit(row)
        self.grid.editor.input.setText("15")
        plc.stop()
        self.wait_for(lambda: model.links[ep][0] == "offline")
        self.assertEqual(model.index(0, 0).data(Qt.ItemDataRole.BackgroundRole), OFFLINE_BACKGROUND)
        self.assertEqual(model.index(0, STATUS).data(), "Offline")
        self.assertEqual(self.grid.editor.text(), "15")
        # A previously rejected write must stay rejected even if the PLC later accepts writes.
        plc.register_area(SrvArea.DB, 100, data)
        util.set_int(data, 0, 9)
        plc.start_to("127.0.0.1", port)
        self.wait_for(lambda: model.links[ep][0] == "online" and state.value == "9")
        self.assertIsNone(model.index(0, 0).data(Qt.ItemDataRole.BackgroundRole))
        self.assertEqual(model.index(0, STATUS).data(), "In modifica")
        self.assertEqual(self.grid.editor.text(), "15")
        self.assertEqual(util.get_int(data, 0), 9)
        w.new_project()
        self.wait_for(lambda: not w.engine.draining)
        self.assertEqual(model.rowCount(), 0)
        self.assertFalse(w.engine.running)
        self.assertFalse(model.links)
        self.assertIsNone(model.last_cycle)

