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

from typing import TYPE_CHECKING

import pytest
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsProcessing,
    QgsProject,
    QgsVectorLayer,
)
from qgis.utils import iface

if TYPE_CHECKING:
    from qgis.core import QgsApplication
    from qgis.gui import QgisInterface, QgsMapCanvas

# DO not use this directly, this is only meant to be used with
# replace_iface_with_qgis_iface fixture
__iface = None


@pytest.fixture
def replace_iface_with_qgis_iface(qgis_iface: "QgisInterface"):
    global __iface  # noqa: PLW0603
    __iface = qgis_iface


@pytest.mark.usefixtures("replace_iface_with_qgis_iface")
def test_a_teardown():
    """
    When replacing imported or passed QgisInterface inside a fixture,
    it might cause problems with pytest_qgis.qgis_interface.removeAllLayers
    when qgis_app is exiting.
    """


@pytest.mark.usefixtures("qgis_new_project")
def test_qgis_new_project():
    assert QgsProject.instance().mapLayers() == {}


@pytest.mark.usefixtures("qgis_processing")
def test_processing_providers(qgis_app: "QgsApplication"):
    assert "qgis" in [
        provider.id() for provider in qgis_app.processingRegistry().providers()
    ]


@pytest.mark.usefixtures("qgis_processing")
def test_processing_run():
    from qgis import processing  # noqa: PLC0415

    # Use any algo that is available on all test platforms
    result = processing.run(  # noqa: QGS110
        "qgis:regularpoints",
        {
            "EXTENT": "0,1,0,1",
            "CRS": "EPSG:4326",
            "OUTPUT": QgsProcessing.TEMPORARY_OUTPUT,
        },
    )

    assert "OUTPUT" in result
    assert isinstance(result["OUTPUT"], QgsVectorLayer)
    assert result["OUTPUT"].isValid()
    assert len(list(result["OUTPUT"].getFeatures())) > 0


def test_setup_qgis_iface(qgis_iface: "QgisInterface"):
    assert iface == qgis_iface


def test_canvas_should_be_released(
    qgis_canvas: "QgsMapCanvas",
    layer_polygon: QgsVectorLayer,
    layer_points: QgsVectorLayer,
):
    """
    This test will not assert anything but calling zoom methods of qgis_canvas
    will cause segmentation faults after test session if
    the canvas is not released properly.
    """
    assert QgsProject.instance().addMapLayer(layer_polygon)
    assert QgsProject.instance().addMapLayer(layer_points)
    qgis_canvas.zoomToFullExtent()


def test_crs_is_not_constructed_before_application():
    wkt_4326 = 'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563,AUTHORITY["EPSG","7030"]],AUTHORITY["EPSG","6326"]],PRIMEM["Greenwich",0,AUTHORITY["EPSG","8901"]],UNIT["degree",0.0174532925199433,AUTHORITY["EPSG","9122"]],AUTHORITY["EPSG","4326"]]'
    crs = QgsCoordinateReferenceSystem.fromWkt(wkt_4326)
    assert crs.isValid()


def test_application_has_program_name(qgis_app: "QgsApplication"):
    """QtWebEngine aborts with Qt6 if the application has no program name."""
    assert qgis_app.arguments()
    assert qgis_app.arguments()[0]
