# SPDX-License-Identifier: GPL-3.0-only
"""The QGIS app's Python owns all Qt, GDAL and QGIS objects in this process."""
import sys
from pathlib import Path

from osgeo import ogr, osr, gdal
from qgis.PyQt.QtCore import QSize, QT_VERSION_STR
from qgis.PyQt.QtGui import QColor, QFont, QFontDatabase
from qgis.core import (
    Qgis, QgsLayoutExporter, QgsLayoutItemLabel, QgsLayoutItemMap,
    QgsLayoutPoint, QgsLayoutSize, QgsLineSymbol, QgsMarkerSymbol, QgsPrintLayout,
    QgsProject, QgsRectangle, QgsTextFormat, QgsVectorLayer,
)

from typefaces import SANS, SERIF


def project_geometry(spec, geometry):
    crs = osr.SpatialReference()
    if spec["geography"]["crs"] == "LOCAL_TEST_METRES":
        crs.SetLocalCS("LOCAL_TEST_METRES")
        crs.SetLinearUnits("metre", 1)
        return crs, dict(geometry, extent=spec["geography"]["extent"]), 10000

    # This very small fixture straddles a UTM zone boundary and lies at
    # World Mercator's equator of true scale. Do not extrapolate to other sites.
    source = osr.SpatialReference()
    source.ImportFromEPSG(4326)
    source.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    crs.ImportFromEPSG(3395)
    transform = osr.CoordinateTransformation(source, crs)

    def xy(point):
        return transform.TransformPoint(*point)[:2]

    west, south, east, north = spec["geography"]["extent"]
    x0, y0 = xy((west, south))
    x1, y1 = xy((east, north))
    seam = xy(((west + east) / 2, south))[0]
    shapes = {f["id"]: f["geometry"]["coordinates"] for f in geometry["features"]}
    route = [xy(point) for point in shapes.pop("route")]
    return crs, {
        "route": route,
        "required_features": {name: xy(point) for name, point in shapes.items()},
        "extent": [x0, y0, x1, y1],
        "adjacent_extent_a": [x0, y0, seam, y1],
        "adjacent_extent_b": [seam, y0, x1, y1],
    }, 12500


def write_geopackage(geometry, crs):
    with ogr.GetDriverByName("GPKG").CreateDataSource("map.gpkg") as data:
        for name, kind, records in [
            ("route", ogr.wkbLineString, {"route": geometry["route"]}),
            ("points", ogr.wkbPoint, geometry["required_features"]),
        ]:
            layer = data.CreateLayer(name, crs, kind)
            layer.CreateField(ogr.FieldDefn("id", ogr.OFTString))
            for identifier, coords in records.items():
                feature = ogr.Feature(layer.GetLayerDefn())
                feature.SetField("id", identifier)
                shape = ogr.Geometry(kind)
                for x, y in ([coords] if kind == ogr.wkbPoint else coords):
                    shape.AddPoint_2D(x, y)
                feature.SetGeometry(shape)
                layer.CreateFeature(feature)


def compose(project, spec, geometry, sheet, scale):
    palette = spec["style"]["palette"]
    forest, ink = palette["forest"], palette["charcoal"]
    layers = []
    for name, symbol in [
        ("points", QgsMarkerSymbol.createSimple({
            "name": "circle", "size": "4", "color": "white",
            "outline_color": forest, "outline_width": "1",
        })),
        ("route", QgsLineSymbol.createSimple({"line_color": forest, "line_width": "1.7"})),
    ]:
        layer = QgsVectorLayer(f"{Path('map.gpkg').resolve()}|layername={name}", name, "ogr")
        if not layer.isValid() or not layer.crs().isValid() or layer.crs().mapUnits() != Qgis.DistanceUnit.Meters:
            raise RuntimeError(f"Invalid {name} layer or metre grid")
        layer.renderer().setSymbol(symbol)
        project.addMapLayer(layer, False)
        project.layerTreeRoot().addLayer(layer)
        layers.append(layer)
    project.setCrs(layers[0].crs())
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    layout = QgsPrintLayout(project)
    layout.initializeDefaults()
    layout.setName("River route")
    p = spec["print"]
    width = (p["trim_width_in"] + 2 * p["bleed_in"]) * 25.4
    height = (p["trim_height_in"] + 2 * p["bleed_in"]) * 25.4
    layout.pageCollection().pages()[0].setPageSize(QgsLayoutSize(width, height))
    layout.renderContext().setDpi(p["dpi"])
    shift = (p["binding_safe_in"] - p["other_safe_in"]) * 25.4 / 2
    binding = {"left": "right", "right": "left"}.get(sheet, p["binding_side"])
    extent = {"left": geometry["adjacent_extent_a"], "right": geometry["adjacent_extent_b"]}.get(
        sheet, geometry["extent"])
    metres_per_mm = scale / 1000
    frame_width = (extent[2] - extent[0]) / metres_per_mm
    frame_height = (extent[3] - extent[1]) / metres_per_mm
    frame_y = (100 - frame_height) / 2
    frame_x = (100 - frame_width) / 2
    left = width / 2 + (shift if binding == "left" else -shift) - 50
    top = height / 2 - 50

    def place(item, x, y, w, h):
        layout.addLayoutItem(item)
        item.attemptResize(QgsLayoutSize(w, h))
        item.attemptMove(QgsLayoutPoint(left + x, top + y))

    frame = QgsLayoutItemMap(layout)
    frame.setCrs(project.crs())
    frame.setBackgroundEnabled(True)
    frame.setBackgroundColor(QColor(palette["sage"]))
    frame.setFrameEnabled(True)
    frame.setFrameStrokeColor(QColor(forest))
    place(frame, frame_x, frame_y, frame_width, frame_height)
    frame.zoomToExtent(QgsRectangle(*extent))
    if abs(frame.scale() - scale) > 0.01:
        raise RuntimeError(f"Unexpected scale {frame.scale()}")
    grid = frame.grid()
    grid.setEnabled(True)
    grid.setIntervalX(250)
    grid.setIntervalY(250)
    grid.setLineSymbol(QgsLineSymbol.createSimple({"line_color": "41,78,61,95", "line_width": "0.14"}))

    def label(text, x, y, size=10, font=SANS, bold=False, color=ink, width=103):
        if font not in QFontDatabase.families():
            raise RuntimeError(f"Missing required font {font}")
        item = QgsLayoutItemLabel(layout)
        text_format = QgsTextFormat()
        face = QFont(font)
        face.setBold(bold)
        text_format.setFont(face)
        text_format.setSize(size)
        text_format.setColor(QColor(color))
        item.setTextFormat(text_format)
        item.setText(text)
        place(item, x, y, width, size * 0.6)

    folio = {"left": "01 A", "right": "01 B"}.get(sheet, "01")
    label(f"CHART CHANDLER     /     FIELD TEST   {folio}", 0, -33, 9, bold=True, color=forest)
    label(spec["title"], 0, -25, 23, font=SERIF, color=forest)
    grid_name = "World Mercator" if scale == 12500 else "Local metre grid"
    label(f"Fictional route   ·   {grid_name}", 0, -10)
    for name, (x, y) in geometry["required_features"].items():
        if x < extent[0] or x > extent[2]:
            continue
        start = name == "route-start"
        label_x = frame_x + (x - extent[0]) / metres_per_mm
        label_y = frame_y + (extent[3] - y) / metres_per_mm
        label("Start" if start else "End", label_x - 4, label_y + (4 if start else -10),
              10, bold=True, color=forest, width=14)
    label(f"1:{scale}", 0, 104, 11, bold=True, color=forest, width=28)
    label("Each grid square spans 250 m", 29, 104, width=75)
    label("Chart Chandler · Synthetic test data", 0, 122, 10, bold=True, color=forest)
    label("For testing only. Do not use for navigation.", 0, 129)
    project.layoutManager().addLayout(layout)
    return layout


def export(layout, dpi):
    exporter = QgsLayoutExporter(layout)
    pdf = QgsLayoutExporter.PdfExportSettings()
    pdf.dpi = dpi
    pdf.forceVectorOutput = True
    pdf.textRenderFormat = Qgis.TextRenderFormat.AlwaysText
    pdf.simplifyGeometries = False
    pdf.appendGeoreference = False
    pdf.exportMetadata = False
    if exporter.exportToPdf("map.pdf", pdf) != QgsLayoutExporter.ExportResult.Success:
        raise RuntimeError("QGIS failed exporting PDF")
    # A planar engineering grid has no geographic reference to embed in a PNG.
    image = exporter.renderPageToImage(0, QSize(1875, 2775), dpi)
    if image.isNull() or not image.save("map.png"):
        raise RuntimeError("QGIS failed exporting PNG")


def anonymize(document):
    for field in ("saveUser", "saveUserFull"):
        document.documentElement().removeAttribute(field)


def render(spec, geometry, sheet):
    ogr.UseExceptions()
    osr.UseExceptions()
    crs, geometry, scale = project_geometry(spec, geometry)
    write_geopackage(geometry, crs)
    project = QgsProject.instance()
    layout = compose(project, spec, geometry, sheet, scale)
    export(layout, spec["print"]["dpi"])
    metadata = project.metadata()
    metadata.setAuthor("Chart Chandler")
    project.setMetadata(metadata)
    project.writeProject.connect(anonymize)
    path = str(Path("map.qgz").resolve())
    if not project.write(path):
        raise RuntimeError(project.error())
    project.clear()
    if not project.read(path) or len(project.mapLayers()) != 2 or not all(
            layer.isValid() for layer in project.mapLayers().values()):
        raise RuntimeError("Cannot reopen packaged GIS layers")
    return {"qgis": Qgis.QGIS_VERSION, "python": sys.version.split()[0],
            "gdal": gdal.VersionInfo("RELEASE_NAME"), "qt": QT_VERSION_STR,
            "proj": f"{osr.GetPROJVersionMajor()}.{osr.GetPROJVersionMinor()}.{osr.GetPROJVersionMicro()}"}
