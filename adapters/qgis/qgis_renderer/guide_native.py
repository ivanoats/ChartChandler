# SPDX-License-Identifier: GPL-3.0-only
"""Run only inside the isolated QGIS interpreter with trusted factory inputs."""
from pathlib import Path

from qgis.core import (Qgis, QgsProject, QgsVectorLayer, QgsRasterLayer,
                       QgsReferencedRectangle, QgsRectangle, QgsPrintLayout, QgsLayoutSize,
                       QgsLayoutPoint, QgsLayoutItemMap)
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtCore import QT_VERSION_STR
from osgeo import gdal

from guide_plates import render


def project(plan):
    root = QgsProject.instance()
    root.setFilePathStorage(Qgis.FilePathType.Relative)
    tree = root.layerTreeRoot()
    editing = tree.addGroup("Editable geography")
    styles = {"stops":"#ce4227","villages":"#163c35","summits":"#163c35","trail":"#ce4227",
              "buildings":"#67594d","streets":"#ffffff","roads":"#f5bc4f","streams":"#3e89ab",
              "lake":"#95c9df","contours":"#92532b","parcels":"#e0c790"}
    for name, color in styles.items():
        layer = QgsVectorLayer(f"{Path(plan['gpkg']).resolve()}|layername={name}", name, "ogr")
        if not layer.isValid() or not layer.featureCount():
            raise ValueError(name)
        symbol = layer.renderer().symbol()
        symbol.setColor(QColor(color))
        if name in ("roads","streams","trail","contours"):
            symbol.setWidth({"trail":1.2,"roads":.65,"streams":.35,"contours":.1}[name])
        root.addMapLayer(layer,False)
        editing.addLayer(layer)
    crs = layer.crs()
    root.setCrs(crs)
    dem = QgsRasterLayer(str(Path(plan["dem"]).resolve()),"Elevation in metres")
    root.addMapLayer(dem,False)
    editing.addLayer(dem)
    editing.setItemVisibilityChecked(False)
    # Six-line world files store the centre of the first cell.
    image = Path("full.png").resolve()
    with gdal.Open(str(image)) as dataset:
        a,b,c,d = plan["frames"]["full"]
        resolution = (c-a)/dataset.RasterXSize
        if abs(resolution - (d-b)/dataset.RasterYSize) > .0001:
            raise ValueError("Non-square reference pixels")
    image.with_suffix(".pgw").write_text(f"{resolution}\n0\n0\n{-resolution}\n{a+resolution/2}\n{d-resolution/2}\n")
    plate = QgsRasterLayer(str(image),plan["title"]+" · reference")
    plate.setCrs(crs)
    root.addMapLayer(plate,False)
    tree.addLayer(plate)
    root.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(dem.extent(),crs))
    for side, offset in [("west",36),("east",68)]:
        layout = QgsPrintLayout(root)
        layout.initializeDefaults()
        layout.setName(side.title()+" · reference extent")
        layout.pageCollection().pages()[0].setPageSize(QgsLayoutSize(450*25.4/72,666*25.4/72))
        item = QgsLayoutItemMap(layout)
        layout.addLayoutItem(item)
        item.attemptMove(QgsLayoutPoint(offset*25.4/72,78*25.4/72))
        item.attemptResize(QgsLayoutSize(*(v*25.4 for v in plan["frame_in"])))
        item.zoomToExtent(QgsRectangle(*plan["frames"][side]))
        if abs(item.scale()-plan["scale"]) > .1 or not root.layoutManager().addLayout(layout):
            raise ValueError("Layout scale")
    def anonymous(doc):
        for attr in ["saveUser","saveUserFull"]:
            doc.documentElement().removeAttribute(attr)
    root.writeProject.connect(anonymous)
    target = str(Path("guide.qgz").resolve())
    if not root.write(target):
        raise RuntimeError(root.error())
    root.clear()
    if (not root.read(target) or len(root.mapLayers()) != len(styles)+2 or
            not all(lyr.isValid() for lyr in root.mapLayers().values()) or
            len(root.layoutManager().layouts()) != 2):
        raise ValueError("Failed to reopen guide project")
    root.clear()


def plates(guide):
    guide.update(gpkg="larchwater.gpkg", dem="elevation.tif", background="background.png")
    render(guide)
    if guide["medium"] == "print":
        project(guide)
    return dict(qgis=Qgis.QGIS_VERSION, qt=QT_VERSION_STR, gdal=gdal.VersionInfo("RELEASE_NAME"))
