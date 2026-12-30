# SPDX-License-Identifier: GPL-3.0-only
"""Portable engineering-grid sources. There is intentionally no geographic anchor."""
from pathlib import Path

from osgeo import gdal, ogr, osr
from shapely.affinity import affine_transform
from shapely.geometry import Point
from qgis.core import QgsProject,QgsVectorLayer,QgsRasterLayer,Qgis,QgsReferencedRectangle

from landscape import FRAME, W, H, VILLAGES, PEAKS


def export(z,lake,streams,routes,trail,streets,buildings,fields,contours):
    crs=osr.SpatialReference()
    crs.SetLocalCS("Larchwater invented metre grid")
    crs.SetLinearUnits("metre",1)
    with gdal.GetDriverByName("GTiff").Create("elevation.tif",W,H,1,gdal.GDT_Float32,
                                              options=["COMPRESS=DEFLATE","PREDICTOR=3"]) as tif:
        tif.SetProjection(crs.ExportToWkt())
        tif.SetGeoTransform((0,10,0,H*10,0,-10))
        band=tif.GetRasterBand(1)
        band.SetUnitType("m")
        band.WriteArray(z)
    counts={}
    with ogr.GetDriverByName("GPKG").CreateDataSource("larchwater.gpkg") as db:
        def write(name,kind,features):
            layer=db.CreateLayer(name,crs,kind)
            for field,typ in (("name",ogr.OFTString),("height_m",ogr.OFTInteger)):
                layer.CreateField(ogr.FieldDefn(field,typ))
            layer.StartTransaction()
            for geom,label,height in features:
                if not FRAME.covers(geom):
                    geom=geom.intersection(FRAME)
                for part in getattr(geom,"geoms",[geom]):
                    if part.is_empty:continue
                    projected=affine_transform(part,[10,0,0,-10,0,10*H])
                    feature=ogr.Feature(layer.GetLayerDefn())
                    feature.SetGeometry(ogr.CreateGeometryFromWkb(projected.wkb))
                    if label:feature.SetField("name",label)
                    if height is not None:feature.SetField("height_m",int(height))
                    layer.CreateFeature(feature)
            layer.CommitTransaction()
            counts[name]=layer.GetFeatureCount()
        write("trail",ogr.wkbLineString,[(trail,"Larchwater Trail",None)])
        write("summits",ogr.wkbPoint,[(Point(x,y),name,round(z[y,x])) for name,x,y in PEAKS])
        write("villages",ogr.wkbPoint,[(Point(x,y),name,None) for name,x,y in VILLAGES])
        write("stops",ogr.wkbPoint,[(Point(591,531),"West Narrows",None),(Point(836,283),"Fern Bridge",None)])
        write("buildings",ogr.wkbPolygon,[(item,None,None) for item in buildings])
        write("roads",ogr.wkbLineString,[(line,name,None) for name,line in routes])
        write("streets",ogr.wkbLineString,[(item,None,None) for item in streets])
        write("streams",ogr.wkbLineString,[(line,name,None) for name,(line,*_) in streams])
        write("lake",ogr.wkbPolygon,[(lake,"Larchwater",384)])
        write("parcels",ogr.wkbPolygon,[(item,None,None) for item in fields])
        write("contours",ogr.wkbLineString,[(line,None,h) for h,lines in contours.items() for line in lines])
    return counts


def project(counts, styles):
    """Use world files for the three reference plates, plus editable feature layers."""
    project=QgsProject.instance()
    project.setFilePathStorage(Qgis.FilePathType.Relative)
    tree=project.layerTreeRoot()
    group=tree.addGroup("Editable sources · local metres")
    for name, count in counts.items():
        layer=QgsVectorLayer(f"{Path('larchwater.gpkg').resolve()}|layername={name}",name,"ogr")
        if not layer.isValid() or layer.featureCount()!=count:
            raise RuntimeError(name)
        project.addMapLayer(layer,False)
        group.addLayer(layer)
    crs=layer.crs()
    project.setCrs(crs)
    terrain=QgsRasterLayer(str(Path("elevation.tif").resolve()),"Elevation · m")
    project.addMapLayer(terrain,False)
    group.addLayer(terrain)
    group.setItemVisibilityChecked(False)
    for key, style in styles.items():
        Path(f"{key}.pgw").write_text("5\n0\n0\n-5\n2.5\n9997.5\n")
        raster=QgsRasterLayer(str(Path(f"{key}.png").resolve()),style["title"])
        raster.setCrs(crs)
        project.addMapLayer(raster,False)
        tree.addLayer(raster).setItemVisibilityChecked(key=="survey")
    project.viewSettings().setDefaultViewExtent(
        QgsReferencedRectangle(terrain.extent(),crs))
    def anonymize(doc):
        for attr in ["saveUser","saveUserFull"]:
            doc.documentElement().removeAttribute(attr)
    project.writeProject.connect(anonymize)
    filename=str(Path("Larchwater.qgz").resolve())
    if not project.write(filename):
        raise RuntimeError(project.error())
    project.clear()
    if not project.read(filename) or len(project.mapLayers())!=len(counts)+4 or not all(
            layer.isValid() for layer in project.mapLayers().values()):
        raise RuntimeError("Project reopen failed")
    project.clear()
