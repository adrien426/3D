"""Faithful still previews. Run with Blender --background --python ... -- --jobs jobs.json."""
import argparse
import json
import math
import pathlib
import re
import sys

import bpy
from mathutils import Vector


def material(name, color, metallic=0):
    result = bpy.data.materials.new(name)
    result.use_nodes = True
    shader = result.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*color, 1)
    shader.inputs['Roughness'].default_value = .48
    shader.inputs['Metallic'].default_value = metallic
    return result


def sphere(point, radius, mat):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=radius, location=point)
    obj = bpy.context.object
    obj.data.materials.append(mat)
    for polygon in obj.data.polygons:
        polygon.use_smooth = True
    return obj


def segment(a, b, radius, mat):
    delta = b - a
    if delta.length < 1e-6:
        return
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=radius, depth=delta.length, location=(a + b) / 2)
    obj = bpy.context.object
    obj.rotation_euler = delta.to_track_quat('Z', 'Y').to_euler()
    obj.data.materials.append(mat)
    for polygon in obj.data.polygons:
        polygon.use_smooth = True


def mannequin(rig):
    """Use actual posed joint positions, with deliberately neutral display geometry."""
    joints = {b.name.split(':')[-1].lower(): rig.matrix_world @ b.head for b in rig.pose.bones}
    if 'hips' not in joints and 'leftupleg' in joints and 'rightupleg' in joints:
        joints['hips'] = (joints['leftupleg'] + joints['rightupleg']) / 2
    positions = list(joints.values())
    span = max((a - b).length for a in positions for b in positions)
    scale = max(span, .001)
    mat = material('Neutral animation mannequin', (.44, .68, .87), .12)
    if 'pelvis' in joints:
        chains = [['pelvis','spine_01','spine_02','spine_03','spine_04','spine_05','neck_01','neck_02','head']]
        for side in ['l', 'r']:
            chains += [[f'spine_05',f'clavicle_{side}',f'upperarm_{side}',f'lowerarm_{side}',f'hand_{side}'],['pelvis',f'thigh_{side}',f'calf_{side}',f'foot_{side}',f'ball_{side}']]
    else:
        chains = [['hips','spine','spine1','spine2','chest','neck','neck1','neck2','head']]
        for side in ['left','right']:
            chains += [['spine2',f'{side}shoulder',f'{side}arm',f'{side}forearm',f'{side}hand'],['hips',f'{side}upleg',f'{side}leg',f'{side}foot',f'{side}toebase']]
    drawn = set()
    for chain in chains:
        available = [x for x in chain if x in joints]
        for a, b in zip(available, available[1:]):
            segment(joints[a], joints[b], scale * (.026 if 'spine' in a or a in {'hips','pelvis'} else .018), mat)
            drawn.update([a, b])
    for name in drawn:
        sphere(joints[name], scale * (.064 if name == 'head' else .025), mat)


def import_model(path, use_animation=True):
    if path.suffix.lower() == '.fbx':
        bpy.ops.import_scene.fbx(filepath=str(path), use_anim=use_animation)
    elif path.suffix.lower() in {'.glb', '.gltf'}:
        bpy.ops.import_scene.gltf(filepath=str(path))
    elif path.suffix.lower() == '.obj':
        bpy.ops.wm.obj_import(filepath=str(path))
    elif path.suffix.lower() in {'.usd', '.usda', '.usdc', '.usdz'}:
        bpy.ops.wm.usd_import(filepath=str(path))
    else:
        raise ValueError('Unsupported preview format: ' + path.suffix)


def fix_textures(directory):
    bpy.ops.file.find_missing_files(directory=str(directory))
    images = [p for p in directory.rglob('*') if p.is_file() and p.suffix.lower() in {'.png','.jpg','.jpeg'}]
    base = [p for p in images if any(term in p.stem.lower().replace('_','') for term in ['basecolor', 'bcolor'])]
    if not base:
        base = [p for p in images if 'diffuse' in p.stem.lower() or 'albedo' in p.stem.lower()]
    missing = []
    for mat in bpy.data.materials:
        mat.use_nodes = True
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        shader = nodes.get('Principled BSDF')
        if not shader:
            continue
        textures = [n for n in nodes if n.type == 'TEX_IMAGE' and n.image]
        valid = [n for n in textures if n.image.packed_file or pathlib.Path(bpy.path.abspath(n.image.filepath)).is_file()]
        for node in textures:
            if node not in valid:
                missing.append(pathlib.Path(node.image.filepath).name)
                # Missing emission/roughness maps must not tint the preview pink.
                for output in node.outputs:
                    for link in list(output.links):
                        links.remove(link)
        if valid:
            continue
        has_uv = any(o.type == 'MESH' and o.data.uv_layers and mat.name in o.data.materials for o in bpy.context.scene.objects)
        if len(base) == 1 and has_uv:
            def texture(path, noncolor=False):
                node = nodes.new('ShaderNodeTexImage')
                node.image = bpy.data.images.load(str(path), check_existing=True)
                if noncolor:
                    node.image.colorspace_settings.name = 'Non-Color'
                return node
            links.new(texture(base[0]).outputs['Color'], shader.inputs['Base Color'])
            for terms, socket in [(['roughness','_rough'],'Roughness'),(['metalness','metallic','_matal'],'Metallic')]:
                matches = [p for p in images if any(term in p.stem.lower() for term in terms)]
                if len(matches) == 1:
                    links.new(texture(matches[0], True).outputs['Color'], shader.inputs[socket])
            packed = [p for p in images if 'orm' in p.stem.lower() and 'normal' not in p.stem.lower() or 'occlusionroughnessmetallic' in p.stem.lower()]
            if len(packed) == 1:
                separate = nodes.new('ShaderNodeSeparateColor')
                links.new(texture(packed[0], True).outputs['Color'], separate.inputs['Color'])
                links.new(separate.outputs['Green'], shader.inputs['Roughness'])
                links.new(separate.outputs['Blue'], shader.inputs['Metallic'])
            normal = [p for p in images if 'normal' in p.stem.lower() or '_norm' in p.stem.lower()]
            if len(normal) == 1:
                normal_node = nodes.new('ShaderNodeNormalMap')
                links.new(texture(normal[0], True).outputs['Color'], normal_node.inputs['Color'])
                links.new(normal_node.outputs['Normal'], shader.inputs['Normal'])
        elif textures:
            for socket in ['Base Color','Normal']:
                for link in list(shader.inputs[socket].links):
                    links.remove(link)
            shader.inputs['Base Color'].default_value = (.5,.55,.61,1)
    return sorted(set(missing))


def import_usd_meshes(path):
    """Read the source USD mesh bridge produced by prepare_usd_preview.py."""
    data = json.loads(path.read_text())
    materials = {}
    for name, definition in data['materials'].items():
        mat = material(name, definition.get('diffuseColor', [.5,.5,.5]), definition.get('metallic', 0))
        shader = mat.node_tree.nodes.get('Principled BSDF')
        shader.inputs['Roughness'].default_value = definition.get('roughness', .5)
        shader.inputs['Alpha'].default_value = definition.get('opacity', 1)
        for key, socket in [('diffuseColor','Base Color'),('metallic','Metallic'),('roughness','Roughness'),('opacity','Alpha'),('normal','Normal')]:
            texture = definition.get(key + 'Texture')
            if not texture or not pathlib.Path(texture['path']).is_file():
                continue
            node = mat.node_tree.nodes.new('ShaderNodeTexImage')
            node.image = bpy.data.images.load(texture['path'], check_existing=True)
            if key != 'diffuseColor':
                node.image.colorspace_settings.name = 'Non-Color'
            color = node.outputs['Color']
            if key == 'normal':
                normal = mat.node_tree.nodes.new('ShaderNodeNormalMap')
                mat.node_tree.links.new(color, normal.inputs['Color'])
                color = normal.outputs['Normal']
            elif texture['channel'] in ['r','g','b']:
                separate = mat.node_tree.nodes.new('ShaderNodeSeparateColor')
                mat.node_tree.links.new(color, separate.inputs['Color'])
                color = separate.outputs[{'r':'Red','g':'Green','b':'Blue'}[texture['channel']]]
            mat.node_tree.links.new(color, shader.inputs[socket])
        materials[name] = mat
    for definition in data['meshes']:
        mesh = bpy.data.meshes.new(definition['name'])
        mesh.from_pydata(definition['vertices'], [], definition['faces'])
        mesh.update()
        obj = bpy.data.objects.new(definition['name'], mesh)
        bpy.context.scene.collection.objects.link(obj)
        if definition.get('material') in materials:
            mesh.materials.append(materials[definition['material']])
        if definition.get('uv'):
            layer = mesh.uv_layers.new(name='st')
            for i, loop in enumerate(mesh.loops):
                index = loop.vertex_index if definition['uvInterpolation'] in ['vertex','varying'] else i
                if index < len(definition['uv']):
                    layer.data[i].uv = definition['uv'][index]
        if definition.get('normals'):
            normals = []
            for i, loop in enumerate(mesh.loops):
                index = loop.vertex_index if definition['normalsInterpolation'] in ['vertex','varying'] else i
                normals.append(definition['normals'][index] if index < len(definition['normals']) else (0,0,0))
            mesh.normals_split_custom_set(normals)


def render(job):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    source = pathlib.Path(job['input'])
    if job.get('usdScene'):
        import_usd_meshes(pathlib.Path(job['usdScene']))
    else:
        import_model(pathlib.Path(job.get('bindMesh', source)), use_animation=not job.get('bindMesh'))
    scene = bpy.context.scene
    for obj in list(scene.objects):
        if obj.name in job.get('excludeObjects', []):
            bpy.data.objects.remove(obj, do_unlink=True)
    rigs = [o for o in scene.objects if o.type == 'ARMATURE']
    rig = rigs[0] if rigs else None
    action = rig.animation_data.action if rig and rig.animation_data else None
    limits = list(action.frame_range) if action else [1, 1]
    frame = round(limits[0] + (limits[1] - limits[0]) * job.get('fraction', .5))
    scene.frame_set(frame)
    representation = 'source-bind-mesh' if job.get('bindMesh') else 'provided-mesh'
    source_meshes = [o for o in scene.objects if o.type == 'MESH' and len(o.data.polygons)]
    if rig and source_meshes and all(o.name.startswith('Stickman') for o in source_meshes):
        for obj in source_meshes:
            bpy.data.objects.remove(obj, do_unlink=True)
    if rig and not [o for o in scene.objects if o.type == 'MESH' and len(o.data.polygons)]:
        if job.get('character'):
            original = set(scene.objects)
            import_model(pathlib.Path(job['character']))
            added = set(scene.objects) - original
            candidate = next((o for o in added if o.type == 'ARMATURE'), None)
            if candidate and set(rig.pose.bones.keys()) == set(candidate.pose.bones.keys()):
                candidate.animation_data_create()
                candidate.animation_data.action = action
                scene.frame_set(frame)
                bpy.context.view_layer.update()
                error = max((rig.matrix_world @ b.head - candidate.matrix_world @ candidate.pose.bones[b.name].head).length for b in rig.pose.bones)
                if error < .01:
                    representation = 'included-character-on-source-animation'
                else:
                    for obj in list(added): bpy.data.objects.remove(obj, do_unlink=True)
            else:
                for obj in list(added): bpy.data.objects.remove(obj, do_unlink=True)
        if not [o for o in scene.objects if o.type == 'MESH' and len(o.data.polygons)]:
            mannequin(rig)
            representation = 'source-skeleton-mannequin'
    for extra in job.get('extraInputs', []):
        import_model(pathlib.Path(extra))
    missing = fix_textures(pathlib.Path(job.get('textureDirectory', source.parent)))
    bpy.context.view_layer.update()
    meshes = [o for o in scene.objects if o.type == 'MESH' and len(o.data.polygons) and not o.hide_render]
    if not meshes:
        raise ValueError('No renderable geometry')
    graph = bpy.context.evaluated_depsgraph_get()
    focused = [o for o in meshes if re.search(job['focusObjects'], o.name, re.I)] if job.get('focusObjects') else meshes
    if not focused:
        raise ValueError('No mesh matched the requested framing')
    points = [o.matrix_world @ Vector(corner) for o in focused for corner in o.evaluated_get(graph).bound_box]
    minimum = Vector(tuple(min(p[i] for p in points) for i in range(3)))
    maximum = Vector(tuple(max(p[i] for p in points) for i in range(3)))
    factor = 2.4 / max(maximum - minimum)
    wrapper = bpy.data.objects.new('Preview normalization', None)
    scene.collection.objects.link(wrapper)
    for obj in list(scene.objects):
        if obj != wrapper and obj.parent is None:
            old = obj.matrix_world.copy()
            obj.parent = wrapper
            obj.matrix_world = old
    wrapper.scale = (factor,) * 3
    center = (minimum + maximum) / 2
    wrapper.location = (-center.x * factor, -center.y * factor, -minimum.z * factor + .04)
    bpy.context.view_layer.update()
    points = [o.matrix_world @ Vector(c) for o in focused for c in o.evaluated_get(graph).bound_box]
    minimum = Vector(tuple(min(p[i] for p in points) for i in range(3)))
    maximum = Vector(tuple(max(p[i] for p in points) for i in range(3)))
    center = (minimum + maximum) / 2
    bpy.ops.mesh.primitive_plane_add(size=200, location=(0,0,0))
    bpy.context.object.data.materials.append(material('Preview floor', (.075,.095,.13)))
    world = bpy.data.worlds.new('Preview world')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (.17,.21,.29,1)
    world.node_tree.nodes['Background'].inputs['Strength'].default_value = .5
    scene.world = world
    for location, power, size in [((3,-4,5),1100,4),((-4,-1,3),850,3),((1,3,4),1000,3)]:
        bpy.ops.object.light_add(type='AREA', location=location)
        lamp = bpy.context.object
        lamp.data.energy, lamp.data.shape, lamp.data.size = power, 'DISK', size
        lamp.rotation_euler = (center - lamp.location).to_track_quat('-Z','Y').to_euler()
    bpy.ops.object.camera_add(location=center + Vector((3,-5,3.1)))
    camera = bpy.context.object
    camera.rotation_euler = (center - camera.location).to_track_quat('-Z','Y').to_euler()
    camera.data.type = 'ORTHO'
    inverse = camera.rotation_euler.to_matrix().transposed()
    projected = [inverse @ (p - center) for p in points]
    camera.data.ortho_scale = max(max(p[i] for p in projected) - min(p[i] for p in projected) for i in [0,1]) * job.get('padding', 1.22)
    scene.camera = camera
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 32
    scene.cycles.use_denoising = False
    scene.render.resolution_x = scene.render.resolution_y = job.get('resolution', 512)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = job['output']
    scene.view_settings.view_transform = 'AgX'
    pathlib.Path(job['output']).parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.render.render(write_still=True)
    return {'input':str(source),'output':job['output'],'frame':frame,'frameRange':limits,'representation':representation,'missingTextures':missing}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--jobs', required=True)
    parser.add_argument('--report', required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    results=[]
    for job in json.loads(pathlib.Path(args.jobs).read_text()):
        try:
            result=render(job)
            results.append(result)
            print('PREVIEW_DONE', pathlib.Path(job['output']).name, flush=True)
        except Exception as error:
            results.append({'input':job['input'],'output':job['output'],'error':repr(error)})
            print('PREVIEW_FAILED', repr(error), flush=True)
        pathlib.Path(args.report).write_text(json.dumps(results,ensure_ascii=False,indent=2))
