#  Copyright (C) 2021-2026 pytest-qgis Contributors.
#
#
#  This file is part of pytest-qgis.
#
#  pytest-qgis is free software: you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation, either version 2 of the License, or
#  (at your option) any later version.
#
#  pytest-qgis is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with pytest-qgis.  If not, see <https://www.gnu.org/licenses/>.

import contextlib
import importlib
import logging
import os.path
import shutil
import sys
import warnings
from collections import namedtuple
from collections.abc import Generator
from pathlib import Path
from typing import TYPE_CHECKING
from unittest import mock

import pytest
from qgis.core import (
    Qgis,
    QgsApplication,
    QgsProject,
    QgsRectangle,
    QgsSettings,
    QgsVectorLayer,
)
from qgis.gui import QgisInterface as QgisInterfaceOrig
from qgis.gui import QgsGui, QgsLayerTreeMapCanvasBridge, QgsMapCanvas
from qgis.PyQt import QtCore, QtWidgets
from qgis.PyQt.QtCore import (
    QCoreApplication,
    QEventLoop,
    QSettings,
    Qt,
    QThreadPool,
    QTimer,
)
from qgis.PyQt.QtWidgets import QMainWindow, QMessageBox, QWidget

from pytest_qgis.mock_qgis_classes import MockMessageBar
from pytest_qgis.qgis_bot import QgisBot
from pytest_qgis.qgis_interface import QgisInterface
from pytest_qgis.utils import (
    ensure_qgis_layer_fixtures_are_cleaned,
    get_common_extent_from_all_layers,
    get_layers_with_different_crs,
    process_events,
    replace_layers_with_reprojected_clones,
    set_map_crs_based_on_layers,
)

if TYPE_CHECKING:
    from _pytest.config import Config
    from _pytest.config.argparsing import Parser
    from _pytest.fixtures import SubRequest
    from _pytest.mark import Mark

QGIS_V4_INT = 40000
QGIS_V4_3_INT = 40300

LOGGER = logging.getLogger("QGIS")

Settings = namedtuple(  # noqa: PYI024
    "Settings",
    [
        "gui_enabled",
        "qgis_init_disabled",
        "qgis_exit_disabled",
        "qgis_server",
        "canvas_width",
        "canvas_height",
    ],
)
ShowMapSettings = namedtuple(  # noqa: PYI024
    "ShowMapSettings", ["timeout", "add_basemap", "zoom_to_common_extent", "extent"]
)

GUI_DISABLE_KEY = "qgis_disable_gui"
GUI_ENABLED_KEY = "qgis_gui_enabled"
GUI_DESCRIPTION = "Set whether the graphical user interface is wanted or not."
GUI_ENABLED_DEFAULT = True

EXIT_DISABLED_KEY = "qgis_disable_exit"
EXIT_DISABLED_DEFAULT = False
EXIT_DISABLED_DESCRIPTION = "Set wether exitQgis() is called at the end of the session"

SERVER_KEY = "qgis_server"
SERVER_DEFAULT = False

CANVAS_HEIGHT_KEY = "qgis_canvas_height"
CANVAS_WIDTH_KEY = "qgis_canvas_width"
CANVAS_DESCRIPTION = "Set canvas height and width."
CANVAS_SIZE_DEFAULT = (600, 600)

DISABLE_QGIS_INIT_KEY = "qgis_disable_init"
DISABLE_QGIS_INIT_DESCRIPTION = "Prevent QGIS (QgsApplication) from initializing."

SHOW_MAP_MARKER = "qgis_show_map"
SHOW_MAP_VISIBILITY_TIMEOUT_DEFAULT = 30
SHOW_MAP_MARKER_DESCRIPTION = (
    f"{SHOW_MAP_MARKER}(timeout={SHOW_MAP_VISIBILITY_TIMEOUT_DEFAULT}, add_basemap=False, zoom_to_common_extent=True, extent=None): "  # noqa: E501
    f"Show QGIS map for a short amount of time. The first keyword, *timeout*, is the "
    f"timeout in seconds until the map closes. The second keyword *add_basemap*, "
    f"when set to True, adds Natural Earth countries layer as the basemap for the map. "
    f"The third keyword *zoom_to_common_extent*, when set to True, centers the map "
    f"around all layers in the project. Alternatively the fourth keyword *extent* "
    f"can be provided as QgsRectangle."
)

_APP: QgsApplication | None = None
_CANVAS: QgsMapCanvas | None = None
_IFACE: QgisInterface | None = None
_PARENT: QtWidgets.QWidget | None = None
_AUTOUSE_QGIS: bool | None = None

_QGIS_SERVER: bool = False
_LEGEND_LAYERS_CONNECTED: bool = False

try:
    _QGIS_VERSION = Qgis.versionInt()
except AttributeError:
    _QGIS_VERSION = Qgis.QGIS_VERSION_INT


@pytest.hookimpl()
def pytest_addoption(parser: "Parser") -> None:
    """Add pytest-qgis command line options and ini values."""
    group = parser.getgroup(
        "qgis",
        "Utilities for testing QGIS plugins",
    )
    group.addoption(f"--{GUI_DISABLE_KEY}", action="store_true", help=GUI_DESCRIPTION)
    group.addoption(
        f"--{DISABLE_QGIS_INIT_KEY}",
        action="store_true",
        help=DISABLE_QGIS_INIT_DESCRIPTION,
    )
    group.addoption(
        f"--{EXIT_DISABLED_KEY}",
        action="store_true",
        help=EXIT_DISABLED_DESCRIPTION,
    )

    parser.addini(
        GUI_ENABLED_KEY, GUI_DESCRIPTION, type="bool", default=GUI_ENABLED_DEFAULT
    )
    parser.addini(
        EXIT_DISABLED_KEY,
        EXIT_DISABLED_DESCRIPTION,
        type="bool",
        default=EXIT_DISABLED_DEFAULT,
    )
    parser.addini(
        SERVER_KEY,
        "QGIS Server session",
        type="bool",
        default=SERVER_DEFAULT,
    )

    parser.addini(
        CANVAS_WIDTH_KEY,
        CANVAS_DESCRIPTION,
        type="string",
        default=CANVAS_SIZE_DEFAULT[0],
    )
    parser.addini(
        CANVAS_HEIGHT_KEY,
        CANVAS_DESCRIPTION,
        type="string",
        default=CANVAS_SIZE_DEFAULT[1],
    )


@pytest.hookimpl(tryfirst=True)
def pytest_load_initial_conftests(early_config: "Config") -> None:
    """Initialize qgis session before the initial conftest files are imported.

    This way modules importing qgis.utils.iface in conftest files get the stub iface.
    """
    _configure_qgis(early_config)


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config: "Config") -> None:
    """Configure and initialize qgis session for all tests."""
    config.addinivalue_line("markers", SHOW_MAP_MARKER_DESCRIPTION)

    # The plugin was registered after the initial conftests were loaded
    if not hasattr(config, "_plugin_settings"):
        _configure_qgis(config)


def _configure_qgis(config: "Config") -> None:
    settings = _parse_settings(config)
    config._plugin_settings = settings  # noqa: SLF001

    if _is_xdist_controller(config):
        # The controller runs no tests; each worker gets its own app
        return

    if not settings.gui_enabled:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"

    _start_and_configure_qgis_app(config)


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_teardown(
    item: pytest.Item,
    nextitem: pytest.Item | None,
) -> Generator[None, None, None]:
    """Clean layer fixtures and flush queued events after each test."""
    request = item.funcargs.get("request")
    if request:
        ensure_qgis_layer_fixtures_are_cleaned(request)

    try:
        yield
    finally:
        # Flush queued events after fixture finalizers have run so they
        # cannot fire during the next test. This must happen after the
        # finalizers since pytest-qt has already called deleteLater() on
        # qtbot-added widgets, and delivering DeferredDelete any earlier
        # would destroy widgets that finalizers may still touch.
        if nextitem is not None and QCoreApplication.instance() is not None:
            process_events()


@pytest.fixture(autouse=True, scope="session")
def qgis_app(request: "SubRequest") -> QgsApplication:
    """Initialize QgsApplication for the test session."""
    yield _APP if not request.config._plugin_settings.qgis_init_disabled else None  # noqa: SLF001

    if not request.config._plugin_settings.qgis_init_disabled:  # noqa: SLF001
        global _LEGEND_LAYERS_CONNECTED  # noqa: PLW0603
        assert _APP  # noqa: S101

        if not request.config._plugin_settings.qgis_server:  # noqa: SLF001
            if _LEGEND_LAYERS_CONNECTED:
                with contextlib.suppress(TypeError):
                    QgsProject.instance().legendLayersAdded.disconnect(process_events)
                _LEGEND_LAYERS_CONNECTED = False
            # Render jobs deleted after exitQgis crash. Delete all canvases
            # and let cancelled render jobs finish and get deleted
            for widget in QtWidgets.QApplication.allWidgets():
                if isinstance(widget, QgsMapCanvas):
                    widget.deleteLater()
            process_events()
            QThreadPool.globalInstance().waitForDone()
            # Jobs are deleted with deleteLater when their finished signal is handled
            process_events()
            process_events()

        if not request.config._plugin_settings.qgis_exit_disabled:  # noqa: SLF001
            LOGGER.debug("EXITING QGIS")
            _APP.exitQgis()


@pytest.fixture(scope="session")
def qgis_parent(qgis_app: QgsApplication) -> QWidget:  # noqa: ARG001
    """Parent widget of the QGIS main window."""
    return _PARENT


@pytest.fixture(scope="session")
def qgis_canvas() -> QgsMapCanvas:
    """QgsMapCanvas instance."""
    assert _CANVAS  # noqa: S101
    return _CANVAS


@pytest.fixture(scope="session")
def qgis_version() -> int:
    """QGIS version number as integer."""
    return _QGIS_VERSION


@pytest.fixture(scope="session")
def qgis_iface() -> QgisInterfaceOrig:
    """Stubbed QgisInterface instance."""
    # This is needed because qgis_iface
    # is required in autouse=True fixture qgis_show_map
    if not _QGIS_SERVER:
        assert _IFACE  # noqa: S101
    return _IFACE


@pytest.fixture(scope="session")
def qgis_processing(qgis_app: QgsApplication) -> None:
    """Initialize QGIS processing framework."""
    _initialize_processing(qgis_app)


@pytest.fixture
def qgis_new_project(qgis_iface: QgisInterface, request: "SubRequest") -> QgsProject:  # noqa: QGS105
    """Initialize new QGIS project by removing layers and relations etc.

    :return: QgsProject instance
    """
    qgis_iface.newProject()  # noqa: QGS201

    # Clear the project properly if qgis_show_map marker is not used
    show_map_marker = request.node.get_closest_marker(SHOW_MAP_MARKER)
    if not show_map_marker:
        QgsProject.instance().clear()
    return QgsProject.instance()


@pytest.fixture
def qgis_world_map_geopackage(tmp_path: Path) -> Path:
    """Path to natural world map geopackage containing Natural Earth data.

    This geopackage can be modified in any way.

    Layers:
    * countries
    * disputed_borders
    * states_provinces
    """
    return _get_world_map_geopackage(tmp_path)


@pytest.fixture
def qgis_countries_layer(qgis_world_map_geopackage: Path) -> QgsVectorLayer:
    """Natural Earth countries as a QgsVectorLayer."""
    return _get_countries_layer(qgis_world_map_geopackage)


@pytest.fixture(scope="session")
def qgis_bot(qgis_iface: QgisInterface) -> QgisBot:  # noqa: QGS105
    """Object that holds common utility methods for interacting with QGIS."""
    return QgisBot(qgis_iface)


@pytest.fixture(autouse=True)
def qgis_show_map(
    qgis_app: QgsApplication,
    qgis_iface: QgisInterface | None,
    qgis_parent: QWidget | None,
    tmp_path: Path,
    request: "SubRequest",
) -> Generator[None, None, None]:
    """Show QGIS map if qgis_show_map marker is used."""
    # Noop if server session
    if _QGIS_SERVER:
        yield
        return

    assert qgis_iface is not None  # noqa: S101

    show_map_marker = request.node.get_closest_marker(SHOW_MAP_MARKER)
    common_settings: Settings = request.config._plugin_settings  # noqa: SLF001

    if show_map_marker:
        # Assign the bridge to have correct layer order and visibilities
        bridge = QgsLayerTreeMapCanvasBridge(  # noqa: F841, this needs to be assigned
            QgsProject.instance().layerTreeRoot(), qgis_iface.mapCanvas()
        )
        _show_qgis_dlg(common_settings, qgis_parent)

    yield

    if (
        show_map_marker
        and common_settings.gui_enabled
        and not common_settings.qgis_init_disabled
    ):
        _configure_qgis_map(
            qgis_app,
            qgis_iface,
            qgis_parent,
            _parse_show_map_marker(show_map_marker),
            tmp_path,
        )


def _get_xdist_worker_id(config: "Config") -> str | None:
    """Worker id, or None outside xdist workers. Avoids importing xdist."""
    workerinput = getattr(config, "workerinput", None)
    if workerinput is not None:
        return workerinput.get("workerid")
    return os.environ.get("PYTEST_XDIST_WORKER")


def _is_xdist_controller(config: "Config") -> bool:
    """Check if this is the pytest-xdist controller process."""
    if _get_xdist_worker_id(config) is not None:
        return False
    # xdist sets dist based on numprocesses only after the initial conftests are loaded
    return _getoption(config, "dist", "no") not in ("no", None) or bool(
        _getoption(config, "numprocesses", None)
    )


def _getoption(config: "Config", name: str, default: object = None) -> object:
    """Get command line option value, also before the command line is fully parsed."""
    return getattr(config.known_args_namespace, name, default)


def _load_qgis_settings(config: "Config") -> None:
    rootdir = config.rootpath
    path = rootdir.joinpath(".qgis-settings")

    # Separate settings directory per xdist worker
    worker_id = _get_xdist_worker_id(config)
    if worker_id is not None:
        path = path.joinpath(worker_id)

    os.environ["QGIS_CUSTOM_CONFIG_PATH"] = str(path)
    os.environ["QGIS_OPTIONS_PATH"] = str(path)

    qgis_ini_file = "QGIS3.ini" if _QGIS_VERSION < QGIS_V4_INT else "QGIS4.ini"

    settings_path = path.joinpath("profiles", "default")
    # Copy the ini file at correct location
    settings_file = settings_path.joinpath(
        QgsApplication.QGIS_ORGANIZATION_NAME,
        qgis_ini_file,
    )
    settings_file.parent.mkdir(parents=True, exist_ok=True)

    # Copy the ini file
    settings = rootdir.joinpath("qgis_settings.ini")
    if settings.exists():
        shutil.copyfile(settings, settings_file)

    if _QGIS_VERSION < QGIS_V4_INT:
        settings_format = QSettings.IniFormat
        settings_scope = QSettings.UserScope
    else:
        settings_format = QSettings.Format.IniFormat
        settings_scope = QSettings.Scope.UserScope

    QSettings.setDefaultFormat(settings_format)
    QSettings.setPath(settings_format, settings_scope, str(settings_path))

    qgssettings = QgsSettings()
    LOGGER.info("QGIS Settings loaded from %s", qgssettings.fileName())


def _application_argv() -> list[bytes]:
    """Arguments given to QgsApplication.

    The program name must be passed: with Qt6, QtWebEngine aborts the process
    when the application was created with an empty argument list.
    The QgsApplication bindings expect bytes.
    """
    program = sys.argv[0] if sys.argv and sys.argv[0] else "pytest"
    return [os.fsencode(program)]


def _start_and_configure_qgis_app(config: "Config") -> None:
    global _APP, _CANVAS, _IFACE, _PARENT, _LEGEND_LAYERS_CONNECTED  # noqa: PLW0603
    settings: Settings = config._plugin_settings  # noqa: SLF001

    # From qgis server
    # Will enable us to read qgis setting file
    QCoreApplication.setOrganizationName(QgsApplication.QGIS_ORGANIZATION_NAME)
    QCoreApplication.setOrganizationDomain(QgsApplication.QGIS_ORGANIZATION_DOMAIN)
    QCoreApplication.setApplicationName(QgsApplication.QGIS_APPLICATION_NAME)

    QCoreApplication.setAttribute(
        Qt.ApplicationAttribute.AA_ShareOpenGLContexts,
        True,  # noqa: FBT003
    )

    _load_qgis_settings(config)

    platform = "server" if settings.qgis_server else None

    # Reuse the singleton app if pytest_configure runs again (pytester)
    if not settings.qgis_init_disabled and _APP is None:
        _APP = QgsApplication(
            _application_argv(),
            GUIenabled=settings.gui_enabled,  # noqa: SC200
            platformName=platform,
        )
        _fix_qgis_prefix_path()
        # Do not initialize QGIS app in qgis server mode
        # Since this is done in QgsServer() initialization
        if not settings.qgis_server:
            _APP.initQgis()
            QgsGui.editorWidgetRegistry().initEditors()

    if not settings.qgis_server:
        _PARENT = QMainWindow()
        _CANVAS = QgsMapCanvas(_PARENT)
        _PARENT.resize(QtCore.QSize(settings.canvas_width, settings.canvas_height))
        _CANVAS.resize(QtCore.QSize(settings.canvas_width, settings.canvas_height))

        # QgisInterface is a stub implementation of the QGIS plugin interface
        _IFACE = QgisInterface(_CANVAS, MockMessageBar(), _PARENT)

        # Patching imported iface (evaluated as None in tests) with iface
        mock.patch("qgis.utils.iface", _IFACE).start()

        if _APP is not None:
            # QGIS zooms to the layer's extent if it
            # is the first layer added to the map.
            # If the qgis_show_map marker is used, this zooming might occur
            # at some later time when events are processed (e.g. at qtbot.wait call)
            # and this might change the extent unexpectedly.
            # It is better to process events right after adding the
            # layer to avoid these kind of problems.
            QgsProject.instance().legendLayersAdded.connect(process_events)
            _LEGEND_LAYERS_CONNECTED = True

    if _APP is not None:
        # Initialize plugin_path is all cases
        _init_qgis_plugins_path(_APP)


def _fix_qgis_prefix_path() -> None:
    """Fix QGIS prefix derived from the venv instead of real python with Qt>=6.12."""
    prefix_path = Path(sys.executable).resolve().parent.parent
    if (
        "QGIS_PREFIX_PATH" not in os.environ
        and not Path(QgsApplication.pkgDataPath(), "resources").is_dir()
        and prefix_path.joinpath("share", "qgis", "resources").is_dir()
    ):
        # Env variable is respected also if QGIS is initialized again (QgsServer)
        os.environ["QGIS_PREFIX_PATH"] = str(prefix_path)
        QgsApplication.setPrefixPath(str(prefix_path), True)  # noqa: FBT003


def _init_qgis_plugins_path(qgis_app: QgsApplication) -> None:
    # Give access to python QGIS plugins
    python_plugins_path = os.path.join(qgis_app.pkgDataPath(), "python", "plugins")  # noqa: PTH118
    if python_plugins_path not in sys.path:
        LOGGER.info("QGIS plugins path: %s", python_plugins_path)
        sys.path.append(python_plugins_path)


def _initialize_processing(_qgis_app: QgsApplication) -> None:
    # Keep the unused arguments explicit because in will require
    # QgsApplication to be initialized instead of assuming it
    # implicitely.
    from processing.core.Processing import Processing  # noqa: PLC0415

    Processing.initialize()

    # In QGIS versions >=4.3 the QGIS and GDAL providers live in separate core plugins
    registry = QgsApplication.processingRegistry()
    for module_name, class_name in (
        ("qgisprovider.qgis_provider", "QgisAlgorithmProvider"),
        ("gdalprovider.gdal_algorithm_provider", "GdalAlgorithmProvider"),
    ):
        try:
            module = importlib.import_module(module_name)
        except ImportError:
            if _QGIS_VERSION >= QGIS_V4_3_INT:
                msg = f"Cannot import {module_name} with QGIS version {_QGIS_VERSION}"
                raise ImportError(msg) from None
            continue
        provider = getattr(module, class_name)()
        if registry.providerById(provider.id()) is None and registry.addProvider(
            provider
        ):
            Processing.BASIC_PROVIDERS.append(provider)


def _show_qgis_dlg(common_settings: Settings, qgis_parent: QWidget) -> None:
    if not common_settings.qgis_init_disabled:
        qgis_parent.setWindowTitle("Test QGIS dialog opened by Pytest-qgis")
        qgis_parent.show()
    elif common_settings.qgis_init_disabled:
        warnings.warn(
            "Cannot show QGIS map because QGIS is not initialized. "
            "Run the tests without --qgis_disable_init to enable QGIS map.",
            stacklevel=1,
        )
    if not common_settings.gui_enabled:
        warnings.warn(
            "QGIS map is not visible because the GUI is not enabled. "
            "Set qgis_gui_enabled=True in pytest.ini to see the window.",
            stacklevel=1,
        )


def _configure_qgis_map(  # noqa: QGS105
    qgis_app: QgsApplication,
    qgis_iface: QgisInterface,
    qgis_parent: QWidget,
    settings: ShowMapSettings,
    tmp_path: Path,
) -> None:
    if settings.timeout == 0:
        qgis_parent.close()
        return

    message_box = QMessageBox(qgis_parent)

    try:
        # Change project CRS to most common CRS if it is not set
        if not QgsProject.instance().crs().isValid():
            set_map_crs_based_on_layers()

        extent = settings.extent
        if settings.zoom_to_common_extent and extent is None:
            extent = get_common_extent_from_all_layers()
        if extent is not None:
            qgis_iface.mapCanvas().setExtent(extent)

        # Replace layers with different CRS
        layers_with_different_crs = get_layers_with_different_crs()
        if layers_with_different_crs:
            _initialize_processing(qgis_app)
            replace_layers_with_reprojected_clones(layers_with_different_crs, tmp_path)

        if settings.add_basemap:
            # Add Natural Earth Countries
            countries_layer = _get_countries_layer(_get_world_map_geopackage(tmp_path))
            if not QgsProject.instance().addMapLayer(countries_layer):
                msg = f"Failed to add countries layer: {countries_layer.name()}"
                raise AssertionError(msg)
            if countries_layer.crs() != QgsProject.instance().crs():
                _initialize_processing(qgis_app)
                replace_layers_with_reprojected_clones([countries_layer], tmp_path)

        QgsProject.instance().reloadAllLayers()
        qgis_iface.mapCanvas().refreshAllLayers()

        message_box.setWindowTitle("pytest-qgis")
        message_box.setText(
            "Click close to close the map and to end the test.\n"
            f"It will close automatically in {settings.timeout} seconds."
        )
        message_box.addButton(QMessageBox.StandardButton.Close)
        message_box.move(QgsApplication.instance().primaryScreen().geometry().topLeft())
        message_box.setWindowModality(QtCore.Qt.WindowModality.NonModal)
        message_box.show()

        loop = QEventLoop()
        QTimer.singleShot(round(settings.timeout * 1000), loop.quit)
        message_box.finished.connect(loop.quit)
        loop.exec()
    finally:
        message_box.close()
        qgis_parent.close()


def _parse_settings(config: "Config") -> Settings:
    global _QGIS_SERVER  # noqa: PLW0603

    qgis_server = config.getini(SERVER_KEY)
    if qgis_server:
        gui_enabled = False
        _QGIS_SERVER = True
    else:
        gui_disabled = _getoption(config, GUI_DISABLE_KEY)
        if not gui_disabled:
            gui_enabled = config.getini(GUI_ENABLED_KEY)
        else:
            gui_enabled = not gui_disabled

    qgis_init_disabled = _getoption(config, DISABLE_QGIS_INIT_KEY)

    qgis_exit_disabled = _getoption(config, EXIT_DISABLED_KEY)
    if not qgis_exit_disabled:
        qgis_exit_disabled = config.getini(EXIT_DISABLED_KEY)

    canvas_width = int(config.getini(CANVAS_WIDTH_KEY))
    canvas_height = int(config.getini(CANVAS_HEIGHT_KEY))

    return Settings(
        gui_enabled,
        qgis_init_disabled,
        qgis_exit_disabled,
        qgis_server,
        canvas_width,
        canvas_height,
    )


def _parse_show_map_marker(marker: "Mark") -> ShowMapSettings:  # noqa: C901, PLR0912 TODO: Fix complexity
    timeout = add_basemap = zoom_to_common_extent = extent = notset = object()

    for kwarg, value in marker.kwargs.items():
        if kwarg == "timeout":
            timeout = value
        elif kwarg == "add_basemap":
            add_basemap = value
        elif kwarg == "zoom_to_common_extent":
            zoom_to_common_extent = value
        elif kwarg == "extent":
            extent = value
        else:
            msg = f"Invalid keyword argument for qgis_show_map marker: {kwarg}"
            raise TypeError(msg)

    if len(marker.args) >= 1 and timeout is not notset:
        msg = "Multiple values for timeout argument of qgis_show_map marker"
        raise TypeError(msg)
    if len(marker.args) >= 1:
        timeout = marker.args[0]
    if len(marker.args) >= 2 and add_basemap is not notset:  # noqa: PLR2004
        msg = "Multiple values for add_basemap argument of qgis_show_map marker"
        raise TypeError(msg)
    if len(marker.args) >= 2:  # noqa: PLR2004
        add_basemap = marker.args[1]
    if len(marker.args) >= 3 and zoom_to_common_extent is not notset:  # noqa: PLR2004
        msg = (
            "Multiple values for zoom_to_common_extent argument of qgis_show_map marker"
        )
        raise TypeError(msg)
    if len(marker.args) >= 3:  # noqa: PLR2004
        zoom_to_common_extent = marker.args[2]
    if len(marker.args) >= 4 and extent is not notset:  # noqa: PLR2004
        msg = "Multiple values for extent argument of qgis_show_map marker"
        raise TypeError(msg)
    if len(marker.args) >= 4:  # noqa: PLR2004
        extent = marker.args[3]
    if len(marker.args) > 4:  # noqa: PLR2004
        msg = "Too many arguments for qgis_show_map marker"
        raise TypeError(msg)

    if timeout is notset:
        timeout = SHOW_MAP_VISIBILITY_TIMEOUT_DEFAULT
    if add_basemap is notset:
        add_basemap = False
    if zoom_to_common_extent is notset:
        zoom_to_common_extent = True
    if extent is notset:
        extent = None
    elif not isinstance(extent, QgsRectangle):
        msg = "Extent has to be of type QgsRectangle"
        raise TypeError(msg)
    return ShowMapSettings(timeout, add_basemap, zoom_to_common_extent, extent)


def _get_world_map_geopackage(tmp_path: Path) -> Path:
    """Copy geopackage to the temporary directory and return the copy."""
    world_map_gpkg = Path(
        QgsApplication.pkgDataPath(), "resources", "data", "world_map.gpkg"
    )
    assert world_map_gpkg.exists(), world_map_gpkg  # noqa: S101

    # Copy the geopackage to allow modifications
    return Path(shutil.copy(world_map_gpkg, tmp_path))


def _get_countries_layer(geopackage: Path) -> QgsVectorLayer:
    countries_layer = QgsVectorLayer(
        f"{geopackage}|layername=countries",
        "Natural Earth Countries",
        "ogr",
    )
    assert countries_layer.isValid(), geopackage  # noqa: S101
    return countries_layer
