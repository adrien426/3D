"""Extract USD geometry/materials for Blender builds lacking native USD support.

Run with Pixar's usd-core installed. The original USDZ is never modified.
"""
import argparse
import json
import pathlib
import zipfile
from pxr import Usd, UsdGeom, UsdShade, Gf


def prepare(source, output):
    source, output = pathlib.Path(source).resolve(), pathlib.Path(output).resolve()
    folder = output.parent / (output.stem + '-source')
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(source) as archive:
        names = archive.namelist()
        for name in names:
            path = pathlib.PurePosixPath(name)
            if path.is_absolute() or '..' in path.parts:
                raise ValueError('Unsafe USDZ member')
        archive.extractall(folder)
    scene = next(folder / n for n in names if n.lower().endswith(('.usd', '.usdc', '.usda')))
    stage = Usd.Stage.Open(str(scene))
    cache = UsdGeom.XformCache(Usd.TimeCode.Default())
    up = UsdGeom.GetStageUpAxis(stage)
    def axes(v):
        return [float(v[0]), float(-v[2]), float(v[1])] if up == 'Y' else [float(x) for x in v]
    materials = {}
    def mat_data(material):
        key = str(material.GetPath())
        if key in materials:
            return key
        shader = material.ComputeSurfaceSource()[0]
        if not shader:
            materials[key] = {}
            return key
        result = {}
        for name in ['diffuseColor', 'metallic', 'roughness', 'opacity', 'normal']:
            attr = shader.GetInput(name)
            if not attr:
                continue
            value = attr.Get()
            if value is not None:
                result[name] = list(value) if hasattr(value, '__len__') else float(value)
            connection = attr.GetConnectedSource()
            if connection:
                texture = UsdShade.Shader(connection[0].GetPrim())
                asset = texture.GetInput('file').Get() if texture.GetInput('file') else None
                if asset:
                    path = pathlib.Path(asset.resolvedPath) if asset.resolvedPath else scene.parent / asset.path
                    result[name + 'Texture'] = {'path':str(path.resolve()), 'channel':str(connection[1])}
        materials[key] = result
        return key
    meshes = []
    for prim in Usd.PrimRange.Stage(stage, Usd.TraverseInstanceProxies()):
        if not prim.IsA(UsdGeom.Mesh):
            continue
        mesh = UsdGeom.Mesh(prim)
        if UsdGeom.Imageable(prim).ComputeVisibility() == 'invisible':
            continue
        points = mesh.GetPointsAttr().Get()
        if not points:
            continue
        matrix = cache.GetLocalToWorldTransform(prim)
        counts, indices = list(mesh.GetFaceVertexCountsAttr().Get()), list(mesh.GetFaceVertexIndicesAttr().Get())
        vertices = [axes(matrix.Transform(Gf.Vec3d(*p))) for p in points]
        faces, cursor = [], 0
        for count in counts:
            faces.append(indices[cursor:cursor + count]); cursor += count
        data = {'name':str(prim.GetPath()),'vertices':vertices,'faces':faces}
        material = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]
        if material:
            data['material'] = mat_data(material)
        uv = UsdGeom.PrimvarsAPI(prim).GetPrimvar('st')
        if uv and uv.HasValue():
            data['uv'] = [[float(v[0]),float(v[1])] for v in uv.ComputeFlattened()]
            data['uvInterpolation'] = str(uv.GetInterpolation())
        normals = mesh.GetNormalsAttr().Get()
        if normals:
            inverse = matrix.GetInverse().GetTranspose()
            data['normals'] = [axes(inverse.TransformDir(Gf.Vec3d(*v)).GetNormalized()) for v in normals]
            data['normalsInterpolation'] = str(mesh.GetNormalsInterpolation())
        if mesh.GetOrientationAttr().Get() == 'leftHanded':
            data['faces'] = [list(reversed(f)) for f in faces]
            for key in ['uv','normals']:
                if data.get(key + 'Interpolation') == 'faceVarying':
                    values, cursor = [], 0
                    for count in counts:
                        values += list(reversed(data[key][cursor:cursor + count]));cursor += count
                    data[key] = values
        meshes.append(data)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({'sourceName':source.name,'meshes':meshes,'materials':materials}))
    return {'meshes':len(meshes),'materials':len(materials)}


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('source')
    p.add_argument('output')
    a = p.parse_args()
    print(json.dumps(prepare(a.source, a.output)))
