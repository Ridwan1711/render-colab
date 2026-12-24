"""Film contoh yang dibikin sepenuhnya pakai Python: bola mantul di lantai kayu.

  python3 bola.py OUTDIR [bagian jumlah]     # 48 gambar
  python3 bola.py --simpan bola.blend        # adegan yang sama, disimpan jadi .blend
"""
import math
import os
import sys

import bpy

ARG = sys.argv[1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
r = sc.render
r.engine = 'CYCLES'
r.resolution_x, r.resolution_y = 1080, 1920
sc.cycles.samples = 8
sc.cycles.use_denoising = True
sc.frame_start, sc.frame_end = 0, 47


def bahan(nama, warna, kasar, logam=0.):
    m = bpy.data.materials.new(nama)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = warna
    b.inputs['Roughness'].default_value = kasar
    b.inputs['Metallic'].default_value = logam
    return m


bpy.ops.mesh.primitive_plane_add(size=40)
bpy.context.object.data.materials.append(bahan('lantai', (.32, .16, .07, 1), .45))
bola = []
for i in range(5):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=.5, segments=64, ring_count=32)
    o = bpy.context.object
    bpy.ops.object.shade_smooth()
    o.data.materials.append(bahan(f'bola{i}', ((.9, .25, .1, 1), (.95, .65, .1, 1), (.1, .5, .45, 1), (.2, .25, .7, 1), (.8, .8, .8, 1))[i], .25, i == 4))
    bola.append(o)
l = bpy.data.lights.new('matahari', 'SUN')
l.energy, l.angle = 4, .05
lo = bpy.data.objects.new('matahari', l)
lo.rotation_euler = (.7, .3, .6)
sc.collection.objects.link(lo)
sc.world = bpy.data.worlds.new('langit')
sc.world.use_nodes = True
sc.world.node_tree.nodes['Background'].inputs[0].default_value = (.35, .5, .8, 1)
c = bpy.data.cameras.new('kamera')
co = bpy.data.objects.new('kamera', c)
co.location, co.rotation_euler, c.lens = (0, -11, 2.6), (1.45, 0, 0), 40
sc.collection.objects.link(co)
sc.camera = co


def pose(f):
    for i, o in enumerate(bola):
        t = (f / 24 * 1.25 + i * .2) % 1
        o.location = ((i - 2) * .95, .4 * math.sin(i * 2), .5 + 2.6 * 4 * t * (1 - t))


if ARG and ARG[0] == '--simpan':
    for f in range(sc.frame_start, sc.frame_end + 1):
        pose(f)
        for o in bola:
            o.keyframe_insert('location', frame=f)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(ARG[1]))
    sys.exit()

out = ARG[0]
bagian, jumlah = (int(ARG[1]), int(ARG[2])) if len(ARG) > 2 else (0, 1)
os.makedirs(out, exist_ok=True)
for f in list(range(sc.frame_start, sc.frame_end + 1))[bagian::jumlah]:
    nama = f'{out}/{f:05d}.png'
    if os.path.exists(nama):
        continue
    pose(f)
    r.filepath = nama + '.t.png'
    bpy.ops.render.render(write_still=True)
    os.replace(r.filepath, nama)
