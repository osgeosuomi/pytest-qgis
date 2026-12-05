# Changelog

## Unreleased

## 5.0.3 - 2026-12-05

### Fixes

* Pass the program name to `QgsApplication`, `QtWebEngine` aborted with Qt6 when creating a web view

## 5.0.2 - 2026-10-22

### Fixes

* Add support for log messages submitted py pushSuccess, pushInfo and pushCritical

## 5.0.1 - 2026-10-11

### Fixes

* Configure QGIS early so conftests can now import `qgis.utils.iface`
* Find QGIS data and plugins (e.g. processing) when running in a venv with Qt >= 6.12 on Linux
* Fix random crashes at test suite exit

## 5.0.0 - 2026-10-01

### API Breaks
* The pytest plugin now lives in `pytest_qgis.plugin`. This might break some imports.
* Drop support for Python 3.10 and 3.11

### New features

* Add support for processing plugins with QGIS >=4.3
* Add `QgisBot.open_project` for opening QGIS project files
* Add `addProject` to the stubbed `QgisInterface`

### Fixes

* Map canvas shows only visible layers in the layer tree order after a project is read
* `qgis_show_map` no longer fails with non-file rasters such as XYZ layers
* `qgis_show_map` keeps hidden layers hidden when reprojecting layers

### Maintenance tasks

* Adopt qgis-plugin-copier-template


## Version 4.1.1 (04-08-2026)

### Fixes

* Flush events only after fixture finalizers

## Version 4.1.0 (04-08-2026)

### New Features

* Ensure each worker process to get its own `QgsApplication` and settings directory
* Add `process_events` utility function that delivers all pending queued
  events and deferred deletions
* Add `wait_until` utility function that runs an event loop until a condition
  becomes true or a timeout is reached

### Changes

* `utils.wait` now runs a real event loop instead of busy-waiting with
  `processEvents`, and delivers deferred deletions (`deleteLater`) at the end.
  `wait(0)` used to be a no-op; it now flushes all pending events immediately.
* Pending queued events and deferred deletions are flushed automatically after
  each test, so events from one test can no longer fire during a later test

### Fixes

* Fix unreliable `legendLayersAdded` signal disconnection in session teardown
  by tracking the connection state
* Fix `QgisBot.get_qgs_attribute_dialog_widgets_by_name` returning an empty
  dict on QGIS 4.1+

## Version 4.0.1 (01-04-2026)

### Fixes

* Fix QGIS 4 ini file name [#83](https://github.com/osgeosuomi/pytest-qgis/pull/83)

## Version 4.0.0 (25-03-2026)

### New Features

* Add support for testing QGIS server plugins [#81](https://github.com/osgeosuomi/pytest-qgis/pull/81)
* Add cli and ini option to prevent QGIS from exiting in teardown [#81](https://github.com/osgeosuomi/pytest-qgis/pull/81)

### API Breaks

* Fix typo in ini config: qgis_disable_qui -> qgis_disable_gui

## Version 3.0.1 (24-03-2026)

### Fixes

* Use correct modality enum in qgis_show_map marker

## Version 3.0.0 (18-03-2026)

### Fixes

* [#74](https://github.com/osgeosuomi/pytest-qgis/pull/74) Process events before creating new feature with QgisBot.create_feature_with_attribute_dialog
* [#76](https://github.com/osgeosuomi/pytest-qgis/pull/76) Improve stub classes QgisInterface and QgsMessageBar

### Maintenance tasks

* Add Qt6 and QGIS>=4 support for the plugin

### API Breaks

* Drop Python 3.7–3.9 support
* Dop QGIS <3.34 support

## Version 2.1.0 (14-06-2024)

### New Features

* Add `clean_qgis_layer` decorator back alongside with automatic cleaning [#64](https://github.com/osgeosuomi/pytest-qgis/pull/64)

### Fixes

* [#53](https://github.com/osgeosuomi/pytest-qgis/pull/53) Allow using MagicMocks to mock layers without problems
* [#60](https://github.com/osgeosuomi/pytest-qgis/pull/60) Allows using CRS properly again
* [#62](https://github.com/osgeosuomi/pytest-qgis/pull/62) Map does no longer zoom to the first added layer upon processing the events when using `qgis_show_map` marker

## Version 2.0.0 (29-11-2023)

### New Features

* [#45](https://github.com/osgeosuomi/pytest-qgis/pull/45) Clean map layers automatically.
* [#48](https://github.com/osgeosuomi/pytest-qgis/pull/48) Add possibility to raise errors if there are warnings or errors in attribute form when adding feature.

### Fixes

* [#45](https://github.com/osgeosuomi/pytest-qgis/pull/45) Ensure that the projection is set when replacing layers with projected ones.

### Maintenance tasks

* [#51](https://github.com/osgeosuomi/pytest-qgis/pull/51) Change linting to use Ruff.
* [#50](https://github.com/osgeosuomi/pytest-qgis/pull/50) Migrate to pyproject.toml and upgrade development dependencies.

### API Breaks

* [#47](https://github.com/osgeosuomi/pytest-qgis/pull/48) Remove deprecated functionality:
  * `new_project()` fixture
  * `module_qgis_bot()` fixture
  * `clean_qgis_layer()` function
* [#46](https://github.com/osgeosuomi/pytest-qgis/pull/46) Use session scope in qgis_bot fixture
* [#48](https://github.com/osgeosuomi/pytest-qgis/pull/48) The `create_feature_with_attribute_dialog()` function now, by default, raises a ValueError when a created feature violates enforced attribute constraints.

## Version 1.3.5 (30-06-2023)
* [#34](https://github.com/osgeosuomi/pytest-qgis/pull/34) Use tempfile instead of protected TempPathFactory in QGIS config path creation
* [#39](https://github.com/osgeosuomi/pytest-qgis/pull/39) Improve code style and CI
* [#40](https://github.com/osgeosuomi/pytest-qgis/pull/40) Improve showing map
* [#42](https://github.com/osgeosuomi/pytest-qgis/pull/42) Suppress errors when deleting temp dir

## Version: 1.3.4 (31-05-2023)

* [#34](https://github.com/osgeosuomi/pytest-qgis/pull/34): Use tempfile instead of protected TempPathFactory in QGIS config path creation

## Version: 1.3.3 (31-05-2023)

* [#29](https://github.com/osgeosuomi/pytest-qgis/pull/29): Release map canvas properly

## Version: 1.3.2 (26-06-2022)

* [#23](https://github.com/osgeosuomi/pytest-qgis/pull/23): Support QToolBar as an arg in iface.addToolBar

## Version: 1.3.1 (17-03-2022)

* [#21](https://github.com/osgeosuomi/pytest-qgis/pull/21): Add a newProjectCreated signal to QgisInterface mock class


## Version: 1.3.0 (18-01-2022)

* [#17](https://github.com/osgeosuomi/pytest-qgis/pull/17): Add QgisBot to make it easier to access utility functions
* [#14](https://github.com/osgeosuomi/pytest-qgis/pull/14): Use QMainWindow with parent and store toolbars with iface.addToolBar

## Version: 1.2.0 (17-01-2022)

* [#10](https://github.com/osgeosuomi/pytest-qgis/pull/10): Allow showing attribute dialog
* [#9](https://github.com/osgeosuomi/pytest-qgis/pull/9): Use QgsLayerTreeMapCanvasBridge to keep the layer order correct


## Version: 1.1.2 (12-16-2021)

* [#8](https://github.com/osgeosuomi/pytest-qgis/pull/8): Add stub iface.activeLayer logic

## Version: 1.1.1 (12-07-2021)

* Reduce test time by getting basemap only when needed

## Version: 1.1.0 (11-25-2021)

* [#5](https://github.com/osgeosuomi/pytest-qgis/pull/5): Add configurable options
* [#5](https://github.com/osgeosuomi/pytest-qgis/pull/5): Add clean_qgis_layer decorator
* [#5](https://github.com/osgeosuomi/pytest-qgis/pull/5): Deprecate new_project in favour of qgis_new_project
* [#5](https://github.com/osgeosuomi/pytest-qgis/pull/5): Add qgis_show_map marker and functionality

## Version: 1.0.3 (11-22-2021)

* [#4](https://github.com/osgeosuomi/pytest-qgis/pull/4): Use hook to patch the imported iface

## Version: 1.0.2 (10-08-2021)

* Check if canvas is deleted before setting layers

## Version: 1.0.1 (10-07-2021)

* Include py.typed

## Version: 1.0.0 (10-07-2021)

* [#1](https://github.com/osgeosuomi/pytest-qgis/pull/1) Add processing framework initialization fixture and test
* [#3](https://github.com/osgeosuomi/pytest-qgis/pull/3): Add type hints
* [#10](https://github.com/osgeosuomi/pytest-qgis/pull/2): Use empty configuration path in tests

## Version: 0.1.0

* Initial plugin
