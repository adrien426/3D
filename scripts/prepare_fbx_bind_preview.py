"""Make a temporary unskinned geometry copy for an FBX reference-pose preview.

Run inside Blender. Input archives and model originals stay unchanged.
"""
import argparse
import pathlib
import sys
from io_scene_fbx import parse_fbx, encode_bin


def prepare(source, output):
    tree, version = parse_fbx.parse(str(source))
    names = {'B':'bool','C':'char','Z':'int8','Y':'int16','I':'int32','L':'int64','F':'float32','D':'float64','R':'bytes','S':'string','i':'int32_array','l':'int64_array','f':'float32_array','d':'float64_array','b':'bool_array','c':'byte_array'}
    def convert(element):
        result = encode_bin.FBXElem(element.id)
        for kind, value in zip(element.props_type, element.props):
            getattr(result, 'add_' + names[chr(kind)])(value)
        result.elems = [convert(child) for child in element.elems]
        return result
    objects = next(e for e in tree.elems if e.id == b'Objects')
    removed = {e.props[0] for e in objects.elems if e.id == b'Deformer'}
    objects.elems[:] = [e for e in objects.elems if e.id != b'Deformer']
    connections = next(e for e in tree.elems if e.id == b'Connections')
    connections.elems[:] = [e for e in connections.elems if not any(value in removed for value in e.props[1:3])]
    pathlib.Path(output).parent.mkdir(parents=True, exist_ok=True)
    encode_bin.write(str(output), convert(tree), version)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('source')
    p.add_argument('output')
    a = p.parse_args(sys.argv[sys.argv.index('--') + 1:])
    prepare(a.source, a.output)
