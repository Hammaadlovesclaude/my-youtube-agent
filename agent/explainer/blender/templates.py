"""Procedural 3D shots, built inside Blender's Python (Blender 5.x; older APIs are tried as fallbacks).
Run through run.py. Every template takes {accent, variant, seed} (see registry.py); a shot is 150 frames
at 30 fps. The first six come from the hand-made Nvidia video, the rest were added for the daily explainers.
"""
import math
import random

import bpy
from mathutils import Matrix, Vector

try:
    from .registry import ACCENTS, FRAMES, RENDER_SIZE, SAMPLES
except ImportError:  # loaded by path inside Blender
    from registry import ACCENTS, FRAMES, RENDER_SIZE, SAMPLES

INK = (0.012, 0.014, 0.017, 1)
WHITE = (0.85, 0.83, 0.79, 1)
S = {}   # per-render state: accent colour, variant, seed, preview flag


def F(n):
    """A frame number written for 150 frames, moved to the shot length in use."""
    return max(2, round(n * FRAMES / 150))


def rgba(c, a=1.0):
    return (c[0], c[1], c[2], a)


def acc(scale=1.0):
    c = S["accent"]
    return (c[0] * scale, c[1] * scale, c[2] * scale, 1)


def reset(preview, frames, frame):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            sc.render.engine = eng
            break
        except TypeError:
            pass
    sc.render.resolution_x, sc.render.resolution_y = (960, 540) if preview else RENDER_SIZE
    sc.render.fps = 30
    sc.frame_start, sc.frame_end = 1, frames
    if frame is not None:
        sc.frame_start = sc.frame_end = frame
    sc.render.image_settings.file_format = "PNG"
    try:
        sc.eevee.taa_render_samples = 16 if preview else SAMPLES
    except AttributeError:
        pass
    sc.view_settings.view_transform = "Standard"
    try:
        sc.view_settings.look = "Medium High Contrast"
    except TypeError:
        pass
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = INK
    w.node_tree.nodes["Background"].inputs[1].default_value = 1.0
    glow(sc)
    return sc


def glow(sc):
    """Compositor glare. Blender 5 moved the compositor to scene.compositing_node_group."""
    try:
        ng = bpy.data.node_groups.new("comp", "CompositorNodeTree")
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        rl = ng.nodes.new("CompositorNodeRLayers")
        gl = ng.nodes.new("CompositorNodeGlare")
        out = ng.nodes.new("NodeGroupOutput")
        gl.inputs["Type"].default_value = "Fog Glow"
        gl.inputs["Quality"].default_value = "High"
        gl.inputs["Threshold"].default_value = 0.8
        ng.links.new(rl.outputs["Image"], gl.inputs["Image"])
        ng.links.new(gl.outputs["Image"], out.inputs[0])
        sc.compositing_node_group = ng
        return
    except Exception as e:  # noqa: BLE001 - not Blender 5: try the old node tree
        old = e
    try:
        sc.use_nodes = True
        nt = sc.node_tree
        rl, comp = nt.nodes.get("Render Layers"), nt.nodes.get("Composite")
        g = nt.nodes.new("CompositorNodeGlare")
        g.glare_type = "FOG_GLOW"
        g.quality = "HIGH"
        g.threshold = 0.8
        nt.links.new(rl.outputs[0], g.inputs[0])
        nt.links.new(g.outputs[0], comp.inputs[0])
    except Exception as e:  # noqa: BLE001
        print("glare skipped", old, e)


def mat(name, color, metal=0.0, rough=0.4, emit=None, strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = color
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = emit
        b.inputs["Emission Strength"].default_value = strength
    return m


def glow_mat(name="glow", strength=3.0, scale=1.0):
    return mat(name, (0, 0, 0, 1), emit=acc(scale), strength=strength)


def box(name, loc, size, m, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = (size[0] / 2, size[1] / 2, size[2] / 2)
    bpy.ops.object.transform_apply(scale=True)
    if bevel:
        mod = o.modifiers.new("b", "BEVEL")
        mod.width = bevel
        mod.segments = 3
    o.data.materials.append(m)
    return o


def sphere(loc, r, m, seg=24, rings=16):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=rings, radius=r, location=loc)
    o = bpy.context.object
    o.data.materials.append(m)
    bpy.ops.object.shade_smooth()
    return o


def cylinder(loc, r, depth, m, verts=32, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth, location=loc, rotation=rot)
    o = bpy.context.object
    o.data.materials.append(m)
    return o


def plane(size, loc, m):
    bpy.ops.mesh.primitive_plane_add(size=size, location=loc)
    o = bpy.context.object
    o.data.materials.append(m)
    return o


def camera(loc, target, lens=50, dof=None):
    bpy.ops.object.camera_add(location=loc)
    cam = bpy.context.object
    bpy.context.scene.camera = cam
    cam.data.lens = lens
    bpy.ops.object.empty_add(location=target)
    tgt = bpy.context.object
    c = cam.constraints.new("TRACK_TO")
    c.target = tgt
    if dof:
        cam.data.dof.use_dof = True
        cam.data.dof.focus_object = tgt
        cam.data.dof.aperture_fstop = dof
    return cam, tgt


def key(obj, attr, frames_values):
    for f, v in frames_values:
        setattr(obj, attr, v)
        obj.keyframe_insert(attr, frame=f)


def area_light(loc, energy, size=4, color=(1, 1, 1), target=(0, 0, 0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    lt = bpy.context.object
    lt.data.energy = energy
    lt.data.size = size
    lt.data.color = tuple(color[:3])
    lt.rotation_euler = (Vector(target) - lt.location).to_track_quat("-Z", "Y").to_euler()
    return lt


def spin(p, deg):
    """Rotate a point about the vertical axis by `deg` degrees."""
    a = math.radians(deg)
    return (p[0] * math.cos(a) - p[1] * math.sin(a), p[0] * math.sin(a) + p[1] * math.cos(a), p[2])


def swing(p):
    """Camera position for the chosen variant: variant 0 as written, 1 and 2 swung round the target."""
    return spin(p, (0, 38, -38)[S["variant"]])


def text(body, loc, size=0.35, color=WHITE):
    bpy.ops.object.text_add(location=loc)
    t = bpy.context.object
    t.data.body = body
    t.data.size = size
    t.data.align_x = "CENTER"
    t.rotation_euler = (math.radians(90), 0, 0)
    t.data.materials.append(mat("t" + body, (0, 0, 0, 1), emit=color, strength=2.5))
    return t


def floor(z=0.0, rough=0.25, size=120):
    return plane(size, (0, 0, z), mat("floor", (0.01, 0.011, 0.013, 1), rough=rough))


# ------------------------------------------------------------------ chips --

def core_material():
    """Emissive cores that flicker on with an animated noise wave."""
    m = bpy.data.materials.new("cores")
    m.use_nodes = True
    nt = m.node_tree
    n, L = nt.nodes, nt.links
    b = n["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.02, 0.03, 0.02, 1)
    b.inputs["Roughness"].default_value = 0.3
    tc = n.new("ShaderNodeTexCoord")
    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 5.0
    noise.noise_dimensions = "4D"
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.50
    ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
    ramp.color_ramp.elements[1].position = 0.56
    ramp.color_ramp.elements[1].color = acc()
    L.new(tc.outputs["Object"], noise.inputs["Vector"])
    noise.inputs["W"].default_value = 0.0
    noise.inputs["W"].keyframe_insert("default_value", frame=1)
    noise.inputs["W"].default_value = 3.0
    noise.inputs["W"].keyframe_insert("default_value", frame=FRAMES)
    L.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    L.new(ramp.outputs["Color"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = 3.0
    return m


def gpu_chip(cores_x=48, cores_y=32):
    sub = mat("substrate", (0.03, 0.05, 0.035, 1), rough=0.55)
    metal = mat("lid", (0.5, 0.5, 0.52, 1), metal=1, rough=0.25)
    die_m = mat("die", (0.02, 0.02, 0.025, 1), metal=0.6, rough=0.15)
    box("substrate", (0, 0, -0.06), (6.0, 6.0, 0.12), sub, bevel=0.02)
    box("die", (0, 0, 0.03), (3.6, 2.6, 0.06), die_m, bevel=0.005)
    for i, x in enumerate((-2.45, 2.45)):
        for y in (-0.9, 0.9):
            box(f"hbm{i}{y}", (x, y, 0.06), (0.8, 1.1, 0.12), metal, bevel=0.01)
    cm = core_material()
    w, h = 3.4 / cores_x, 2.4 / cores_y
    o = box("core", (-1.7 + w / 2, -1.2 + h / 2, 0.07), (w * 0.72, h * 0.72, 0.02), cm)
    a1 = o.modifiers.new("ax", "ARRAY")
    a1.count = cores_x
    a1.relative_offset_displace = (1 / 0.72, 0, 0)
    a2 = o.modifiers.new("ay", "ARRAY")
    a2.count = cores_y
    a2.relative_offset_displace = (0, 1 / 0.72, 0)
    rnd = random.Random(S["seed"] + 4)
    capm = mat("cap", (0.35, 0.28, 0.18, 1), metal=0.8, rough=0.3)
    for _ in range(70):
        x, y = rnd.uniform(-2.9, 2.9), rnd.uniform(-2.9, 2.9)
        if abs(x) < 3.0 and abs(y) < 1.6 or (abs(x) < 1.9 and abs(y) < 1.4):
            continue
        box("cap", (x, y, 0.02), (0.12, 0.06, 0.05), capm)
    plane(80, (0, 0, -0.121), mat("floor", (0.01, 0.011, 0.013, 1), rough=0.25))


def chip_hero(alt=False):
    gpu_chip()
    area_light((5, -4, 6), 900, 5)
    area_light((-6, 3, 4), 300, 6, (0.8, 0.9, 1.0))
    if not alt:
        cam, tgt = camera(swing((7.5, -7.5, 3.2)), (0, 0, 0), lens=55, dof=2.2)
        key(cam, "location", [(1, swing((7.5, -7.5, 3.2))), (FRAMES, swing((3.0, -6.2, 1.6)))])
    else:
        cam, tgt = camera(swing((-1.5, -2.6, 5.5)), (0, 0, 0), lens=40, dof=3.5)
        key(cam, "location", [(1, swing((-2.2, -3.0, 5.0))), (FRAMES, swing((2.4, -1.4, 3.2)))])
        key(tgt, "location", [(1, (-0.6, 0, 0)), (FRAMES, (0.8, 0.2, 0))])


def chip_moat():
    gpu_chip(32, 22)
    water = glow_mat("ring", 2.5)
    for i, r in enumerate((5.0, 6.2, 7.4)):
        bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=0.03, location=(0, 0, -0.08))
        o = bpy.context.object
        o.data.materials.append(water)
        key(o, "scale", [(1, (0.2, 0.2, 1)), (F(20 + i * 12), (1, 1, 1)), (FRAMES, (1.03, 1.03, 1))])
    area_light((5, -4, 6), 700, 5)
    cam, _ = camera(swing((0, -12, 7)), (0, 0, 0), lens=40)
    key(cam, "location", [(1, swing((0, -12, 7))), (FRAMES, swing((5, -9, 5)))])


def server_racks():
    body = mat("rack", (0.02, 0.022, 0.026, 1), metal=0.7, rough=0.35)
    led_on = glow_mat("led", 4)
    led_w = mat("ledw", (0, 0, 0, 1), emit=(0.6, 0.75, 1, 1), strength=6)
    plane(200, (0, 20, 0), mat("floor", (0.015, 0.016, 0.018, 1), metal=0.3, rough=0.12))
    rnd = random.Random(S["seed"] + 7)
    for side in (-1, 1):
        for i in range(16):
            y = i * 1.3
            box("rack", (side * 1.6, y, 1.25), (1.0, 1.2, 2.5), body, bevel=0.01)
            for k in range(14):
                z = 0.25 + k * 0.16
                m = led_on if rnd.random() > 0.35 else led_w
                box("led", (side * 1.09, y + rnd.uniform(-0.45, 0.45), z), (0.02, 0.12 + rnd.random() * 0.25, 0.018), m)
    for i in range(0, 16, 2):
        area_light((0, i * 1.3, 3.3), 120, 1.0, (0.8, 0.9, 1), target=(0, i * 1.3, 0))
    dx = (0.0, 0.35, -0.35)[S["variant"]]
    dz = (0.0, 0.5, -0.1)[S["variant"]]
    cam, tgt = camera((dx, -3, 1.4 + dz), (0, 10, 1.3), lens=28)
    key(cam, "location", [(1, (dx, -3.0, 1.3 + dz)), (FRAMES, (dx * 0.5 + 0.2, 4.5, 1.6 + dz))])
    key(tgt, "location", [(1, (0, 10, 1.2)), (FRAMES, (0.4, 16, 1.4))])
    bpy.context.scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.004, 0.005, 0.006, 1)


def wire_obj(o, thick=0.012, color=None):
    m = o.modifiers.new("w", "WIREFRAME")
    m.thickness = thick
    m.use_replace = True
    o.data.materials.append(color or glow_mat("wire", 2.2))


def wireframe():
    v = S["variant"]
    if v == 0:
        bpy.ops.mesh.primitive_monkey_add(location=(0, 0, 0))
        o = bpy.context.object
        o.modifiers.new("s", "SUBSURF").levels = 1
        bpy.ops.object.modifier_apply(modifier="s")
    elif v == 1:
        bpy.ops.mesh.primitive_torus_add(major_radius=1.2, minor_radius=0.5, major_segments=48, minor_segments=24)
        o = bpy.context.object
    else:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1.4)
        o = bpy.context.object
    wire_obj(o, 0.008)
    key(o, "rotation_euler", [(1, (math.radians(-10), 0, math.radians(-40))),
                              (FRAMES, (math.radians(-10), 0, math.radians(50)))])
    camera((0, -5.6, 0.5), (0, 0, 0), lens=55)
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=40, y_subdivisions=40, size=24, location=(0, 0, -1.2))
    g = bpy.context.object
    m = g.modifiers.new("w", "WIREFRAME")
    m.thickness = 0.01
    m.use_replace = True
    g.data.materials.append(mat("gridw", (0, 0, 0, 1), emit=(0.25, 0.3, 0.33, 1), strength=0.8))


def quads_vs_tris(left="QUADS", right="TRIANGLES"):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=12, radius=1.0, location=(-1.45, 0, 0.15))
    q = bpy.context.object
    wire_obj(q, 0.014)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0, location=(1.45, 0, 0.15))
    t = bpy.context.object
    wire_obj(t, 0.014)
    for o, sgn in ((q, 1), (t, -1)):
        key(o, "rotation_euler", [(1, (0.3, 0, 0)), (FRAMES, (0.3, 0, sgn * math.radians(70)))])
    text(left, (-1.45, 0, -1.35), color=(0.55, 0.57, 0.6, 1))
    text(right, (1.45, 0, -1.35), color=acc())
    camera((0, -7.4, 0.2), (0, 0, -0.35), lens=45)


# ----------------------------------------------------------- new templates --

def screen_material(name, strength=2.0):
    """A glowing 'UI': accent gradient with a few brighter window blocks."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    n, L = nt.nodes, nt.links
    b = n["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0, 0, 0, 1)
    tc = n.new("ShaderNodeTexCoord")
    sep = n.new("ShaderNodeSeparateXYZ")
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.01, 0.015, 0.02, 1)
    ramp.color_ramp.elements[1].color = acc(0.9)
    ramp.color_ramp.elements[1].position = 0.9
    brick = n.new("ShaderNodeTexBrick")
    brick.inputs["Scale"].default_value = 7.0
    brick.inputs["Mortar Size"].default_value = 0.08
    brick.inputs["Color1"].default_value = (1, 1, 1, 1)
    brick.inputs["Color2"].default_value = (0.35, 0.35, 0.35, 1)
    mix = n.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 0.8
    comb = n.new("ShaderNodeCombineXYZ")
    L.new(tc.outputs["Generated"], sep.inputs[0])
    L.new(sep.outputs["Z"], ramp.inputs["Fac"])
    L.new(sep.outputs["X"], comb.inputs["X"])
    L.new(sep.outputs["Z"], comb.inputs["Y"])
    L.new(comb.outputs["Vector"], brick.inputs["Vector"])
    L.new(ramp.outputs["Color"], mix.inputs[6])
    L.new(brick.outputs["Color"], mix.inputs[7])
    L.new(mix.outputs[2], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = strength
    return m


def phone_slab():
    body = mat("phone", (0.05, 0.055, 0.06, 1), metal=0.9, rough=0.22)
    root = bpy.data.objects.new("phone_root", None)
    bpy.context.collection.objects.link(root)
    parts = [box("body", (0, 0, 0), (1.15, 0.1, 2.4), body, bevel=0.09)]
    scr = plane(1.0, (0, -0.056, 0), screen_material("screen"))
    scr.scale = (1.0, 1.0, 2.2)
    scr.rotation_euler = (math.radians(90), 0, 0)
    bpy.ops.object.transform_apply(scale=True)
    parts.append(scr)
    for dx, dz in ((-0.28, 0.9), (0.28, 0.9), (0.0, 0.62)):
        parts.append(cylinder((dx, 0.07, dz), 0.14, 0.05, mat("lens", (0.01, 0.01, 0.012, 1), metal=1, rough=0.1),
                              rot=(math.radians(90), 0, 0)))
    for p in parts:
        p.parent = root
    root.rotation_euler = (math.radians(-8), 0, math.radians(-30))
    spin_to = (200, 320, 100)[S["variant"]]
    key(root, "rotation_euler", [(1, (math.radians(-8), 0, math.radians(-30))),
                                 (FRAMES, (math.radians(-18), math.radians(10), math.radians(spin_to - 30)))])
    key(root, "location", [(1, (0, 0, 0)), (FRAMES, (0, 0, 0.35))])
    floor(-1.4)
    area_light((3, -4, 4), 700, 4)
    area_light((-4, -2, 2), 400, 5, (0.8, 0.9, 1))
    area_light((0, 3, 2), 500, 3, acc())
    camera((0, -8.8, 0.4), (0, 0, 0.1), lens=60, dof=3)


def laptop_open():
    metal = mat("lap", (0.5, 0.5, 0.52, 1), metal=1, rough=0.3)
    dark = mat("keys", (0.02, 0.02, 0.024, 1), metal=0.5, rough=0.4)
    box("base", (0, 0, 0.06), (3.4, 2.3, 0.12), metal, bevel=0.03)
    k = box("key", (-1.4, -0.45, 0.14), (0.17, 0.17, 0.04), dark)
    a1 = k.modifiers.new("ax", "ARRAY")
    a1.count = 15
    a1.relative_offset_displace = (1.25, 0, 0)
    a2 = k.modifiers.new("ay", "ARRAY")
    a2.count = 5
    a2.relative_offset_displace = (0, 1.3, 0)
    box("pad", (0, -0.9, 0.125), (1.2, 0.6, 0.01), mat("pad", (0.35, 0.35, 0.37, 1), metal=1, rough=0.2))
    hinge = bpy.data.objects.new("hinge", None)
    hinge.location = (0, 1.15, 0.12)
    bpy.context.collection.objects.link(hinge)
    lid = box("lid", (0, 0, 1.0), (3.4, 0.07, 2.0), metal, bevel=0.03)
    scr_m = screen_material("lscreen", 0.0)
    scr = plane(1.0, (0, -0.04, 1.0), scr_m)
    scr.scale = (3.2, 1.0, 1.8)
    scr.rotation_euler = (math.radians(90), 0, 0)
    bpy.ops.object.transform_apply(scale=True)
    lid.parent = hinge
    scr.parent = hinge
    key(hinge, "rotation_euler", [(1, (math.radians(89), 0, 0)), (F(75), (math.radians(-14), 0, 0)),
                                  (FRAMES, (math.radians(-18), 0, 0))])
    b = scr_m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
    b.default_value = 0.0
    b.keyframe_insert("default_value", frame=F(40))
    b.default_value = 2.2
    b.keyframe_insert("default_value", frame=F(80))
    floor(0.0)
    area_light((3, -5, 5), 800, 5)
    area_light((-5, 2, 3), 300, 5, (0.8, 0.9, 1))
    p0, p1 = swing((6.5, -8.5, 4.2)), swing((4.2, -7.5, 3.0))
    cam, tgt = camera(p0, (0, 0.3, 1.1), lens=50, dof=4)
    key(cam, "location", [(1, p0), (FRAMES, p1)])


def globe_network():
    rnd = random.Random(S["seed"] + 11)
    R = 2.0
    root = bpy.data.objects.new("globe", None)
    bpy.context.collection.objects.link(root)
    g = sphere((0, 0, 0), R, mat("globe", (0.012, 0.016, 0.02, 1), rough=0.7), 64, 32)
    w = sphere((0, 0, 0), R * 1.003, glow_mat("grid", 0.7, 0.55), 36, 18)
    wm = w.modifiers.new("w", "WIREFRAME")
    wm.thickness = 0.006
    wm.use_replace = True
    g.parent = root
    w.parent = root

    def point(lat, lon, r=R):
        la, lo = math.radians(lat), math.radians(lon)
        return Vector((r * math.cos(la) * math.cos(lo), r * math.cos(la) * math.sin(lo), r * math.sin(la)))

    cities = [(rnd.uniform(-45, 60), rnd.uniform(-180, 180)) for _ in range(12)]
    dot = glow_mat("city", 6)
    for lat, lon in cities:
        s = sphere(point(lat, lon, R * 1.005), 0.045, dot, 12, 8)
        s.parent = root
    arc_m = glow_mat("arc", 3.5)
    for i in range(14):
        a, b = rnd.sample(cities, 2)
        p0, p2 = point(*a), point(*b)
        mid = (p0 + p2).normalized() * R * (1.25 + 0.25 * rnd.random())
        cu = bpy.data.curves.new(f"arc{i}", "CURVE")
        cu.dimensions = "3D"
        sp = cu.splines.new("BEZIER")
        sp.bezier_points.add(2)
        for bp, co in zip(sp.bezier_points, (p0, mid, p2)):
            bp.co = co
            bp.handle_left_type = bp.handle_right_type = "AUTO"
        cu.bevel_depth = 0.009
        cu.bevel_resolution = 2
        cu.use_fill_caps = True
        cu.materials.append(arc_m)
        o = bpy.data.objects.new(f"arc{i}", cu)
        bpy.context.collection.objects.link(o)
        o.parent = root
        t0 = F(8 + i * 6)
        cu.bevel_factor_end = 0.0
        cu.keyframe_insert("bevel_factor_end", frame=t0)
        cu.bevel_factor_end = 1.0
        cu.keyframe_insert("bevel_factor_end", frame=t0 + F(35))
    key(root, "rotation_euler", [(1, (math.radians(-12), 0, math.radians(-30))),
                                 (FRAMES, (math.radians(-12), 0, math.radians(30 + 20 * S["variant"])))])
    area_light((6, -5, 4), 600, 6)
    area_light((-5, 4, 2), 600, 6, acc())
    camera((0, -10.5, 1.0), (0, 0, 0), lens=55)


def stars(n, spread, rnd):
    m = mat("star", (0, 0, 0, 1), emit=(0.9, 0.95, 1, 1), strength=5)
    for _ in range(n):
        p = Vector((rnd.uniform(-1, 1), rnd.uniform(0.3, 1), rnd.uniform(-1, 1))) * spread
        sphere(p, 0.03 + 0.05 * rnd.random() ** 3, m, 6, 4)


def planet(loc, r):
    m = bpy.data.materials.new("planet")
    m.use_nodes = True
    n, L = m.node_tree.nodes, m.node_tree.links
    b = n["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.015, 0.02, 0.03, 1)
    b.inputs["Roughness"].default_value = 0.6
    lw = n.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.3
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.55
    ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
    ramp.color_ramp.elements[1].position = 0.97
    ramp.color_ramp.elements[1].color = acc(0.8)
    L.new(lw.outputs["Fresnel"], ramp.inputs["Fac"])
    L.new(ramp.outputs["Color"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = 3.0
    return sphere(loc, r, m, 96, 48)


def rocket_obj(scale=1.0):
    root = bpy.data.objects.new("rocket", None)
    bpy.context.collection.objects.link(root)
    white = mat("hull", (0.75, 0.76, 0.78, 1), metal=0.4, rough=0.3)
    dark = mat("fin", (0.03, 0.03, 0.035, 1), metal=0.6, rough=0.4)
    parts = [cylinder((0, 0, 0), 0.22, 1.5, white)]
    bpy.ops.mesh.primitive_cone_add(vertices=32, radius1=0.22, radius2=0.0, depth=0.6, location=(0, 0, 1.05))
    nose = bpy.context.object
    nose.data.materials.append(dark)
    parts.append(nose)
    for a in (0, 120, 240):
        x, y = 0.3 * math.cos(math.radians(a)), 0.3 * math.sin(math.radians(a))
        f = box("fin", (x, y, -0.6), (0.04, 0.34, 0.5), dark)
        f.rotation_euler = (0, 0, math.radians(a))
        parts.append(f)
    bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.17, radius2=0.0, depth=1.3, location=(0, 0, -1.4))
    fl = bpy.context.object
    fl.rotation_euler = (math.pi, 0, 0)
    fl.data.materials.append(mat("flame", (0, 0, 0, 1), emit=(1, 0.7, 0.3, 1), strength=7))
    parts.append(fl)
    for p in parts:
        p.parent = root
    root.scale = (scale,) * 3
    return root


def satellite_obj():
    root = bpy.data.objects.new("sat", None)
    bpy.context.collection.objects.link(root)
    gold = mat("foil", (0.6, 0.45, 0.12, 1), metal=1, rough=0.25)
    panel = mat("panel", (0.02, 0.05, 0.14, 1), metal=0.6, rough=0.2, emit=(0.0, 0.08, 0.3, 1), strength=0.8)
    parts = [box("bus", (0, 0, 0), (0.7, 0.7, 0.8), gold, bevel=0.02)]
    for sx in (-1, 1):
        parts.append(box("arm", (sx * 0.65, 0, 0), (0.6, 0.06, 0.06), mat("arm", (0.5, 0.5, 0.5, 1), metal=1)))
        parts.append(box("panel", (sx * 1.7, 0, 0), (1.5, 0.02, 0.8), panel))
    dish = cylinder((0, -0.45, 0.2), 0.3, 0.04, mat("dish", (0.8, 0.8, 0.8, 1), metal=1, rough=0.2),
                    rot=(math.radians(90), 0, 0))
    parts.append(dish)
    for p in parts:
        p.parent = root
    return root


def rocket_orbit():
    rnd = random.Random(S["seed"] + 3)
    stars(220, 60, rnd)
    planet((-2.5, 14, -9.0), 9.0)
    if S["variant"] == 1:
        obj = satellite_obj()
        obj.rotation_euler = (0.3, 0, 0.5)
        key(obj, "location", [(1, (-5, 4, 0.8)), (FRAMES, (5, 4, 1.4))])
        key(obj, "rotation_euler", [(1, (0.3, 0, 0.2)), (FRAMES, (0.3, 0.9, 0.9))])
        cam, tgt = camera((0, -4, 0.3), (0, 4, 1.0), lens=45)
    else:
        obj = rocket_obj()
        tilt = math.radians(60 if S["variant"] == 0 else 100)
        obj.rotation_euler = (0, tilt, 0)
        if S["variant"] == 0:
            key(obj, "location", [(1, (-5, 4, -1.0)), (FRAMES, (5, 4, 2.2))])
        else:
            key(obj, "location", [(1, (6, 4, 0.5)), (FRAMES, (-6, 4, 1.8))])
        cam, tgt = camera((0, -5, 0.3), (0, 4, 0.8), lens=42)
    area_light((-4, -4, 5), 900, 6)
    area_light((6, -2, 1), 400, 6, acc())


def bar_towers():
    vals = S["params"].get("values") or [2.0, 3.2, 3.9, 5.5, 7.4]
    vals = [float(v) for v in vals]
    top = max(vals)
    n = len(vals)
    m = bpy.data.materials.new("tower")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.02, 0.025, 0.03, 1)
    b.inputs["Metallic"].default_value = 0.5
    b.inputs["Roughness"].default_value = 0.3
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = 1.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.75
    ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
    ramp.color_ramp.elements[1].color = acc()
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], b.inputs["Emission Color"])
    b.inputs["Emission Strength"].default_value = 3.0
    gap = 1.5
    x0 = -(n - 1) * gap / 2
    for i, v in enumerate(vals):
        h = 0.4 + 5.0 * v / top
        o = box(f"tower{i}", (x0 + i * gap, 0, 0), (1.0, 1.0, h), m, bevel=0.04)
        o.data.transform(Matrix.Translation((0, 0, h / 2)))
        o.location = (x0 + i * gap, 0, 0)
        t0 = F(6 + i * 9)
        key(o, "scale", [(1, (1, 1, 0.02)), (t0, (1, 1, 0.02)), (t0 + F(45), (1, 1, 1))])
    floor(0.0, rough=0.12)
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=30, y_subdivisions=30, size=30, location=(0, 0, 0.002))
    g = bpy.context.object
    gm = g.modifiers.new("w", "WIREFRAME")
    gm.thickness = 0.008
    gm.use_replace = True
    g.data.materials.append(glow_mat("gridl", 0.5, 0.4))
    area_light((4, -6, 7), 700, 6)
    area_light((-6, -2, 3), 250, 6, (0.8, 0.9, 1))
    p0, p1 = swing((6.5 + n * 0.6, -9.5, 3.4)), swing((3.5 + n * 0.5, -8.5, 2.8))
    cam, tgt = camera(p0, (0, 0, 2.2), lens=45, dof=5)
    key(cam, "location", [(1, p0), (FRAMES, p1)])


def circuit_traces():
    rnd = random.Random(S["seed"] + 21)
    plane(40, (0, 0, 0), mat("pcb", (0.012, 0.03, 0.022, 1), metal=0.2, rough=0.45))
    trace_m = glow_mat("trace", 1.6, 0.55)
    pulse_m = glow_mat("pulse", 12, 1.0)
    pad_m = mat("pad", (0.5, 0.4, 0.2, 1), metal=1, rough=0.3)
    box("cpu", (0, 0, 0.2), (3.0, 3.0, 0.4), mat("cpu", (0.03, 0.03, 0.035, 1), metal=0.8, rough=0.2), bevel=0.05)
    box("cpu_top", (0, 0, 0.405), (2.2, 2.2, 0.02), glow_mat("cputop", 0.5, 0.5))
    pulses = []
    for i in range(46):
        a = rnd.uniform(0, 2 * math.pi)
        side = rnd.choice((-1, 1))
        p = Vector((1.55 * math.cos(a), 1.55 * math.sin(a), 0.02))
        pts = [p]
        ang = round(a / (math.pi / 4)) * (math.pi / 4)
        d = Vector((math.cos(ang), math.sin(ang), 0))
        cur = p
        for seg in range(rnd.randint(2, 4)):
            cur = cur + d * rnd.uniform(1.2, 4.0)
            pts.append(cur.copy())
            ang += side * (math.pi / 4) * rnd.choice((0, 1, 1, 2))
            d = Vector((math.cos(ang), math.sin(ang), 0))
        cu = bpy.data.curves.new(f"tr{i}", "CURVE")
        cu.dimensions = "3D"
        sp = cu.splines.new("POLY")
        sp.points.add(len(pts) - 1)
        for pt, co in zip(sp.points, pts):
            pt.co = (co.x, co.y, co.z, 1)
        cu.bevel_depth = 0.022
        cu.materials.append(trace_m)
        o = bpy.data.objects.new(f"tr{i}", cu)
        bpy.context.collection.objects.link(o)
        cylinder(pts[-1], 0.09, 0.03, pad_m, 12)
        if i % 2 == 0:
            pulses.append(o)
    for i, tr in enumerate(pulses):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.07, location=(0, 0, 0))
        s = bpy.context.object
        s.data.materials.append(pulse_m)
        c = s.constraints.new("FOLLOW_PATH")
        c.target = tr
        c.use_fixed_location = True
        c.use_curve_follow = False
        c.offset_factor = 0.0
        t0 = round(rnd.randint(-40, 60) * FRAMES / 150)
        c.keyframe_insert("offset_factor", frame=t0)
        c.offset_factor = 1.0
        c.keyframe_insert("offset_factor", frame=t0 + round(rnd.randint(50, 90) * FRAMES / 150))
    area_light((4, -5, 7), 500, 6)
    cam, tgt = camera(swing((5.5, -8.5, 7.5)), (0, 0, 0), lens=40, dof=6)
    key(cam, "location", [(1, swing((5.5, -8.5, 7.5))), (FRAMES, swing((1.0, -7.5, 5.8)))])


def neural_net():
    rnd = random.Random(S["seed"] + 5)
    layers = [4, 6, 6, 3] if S["variant"] != 1 else [3, 5, 7, 5, 2]
    gap_x, gap_z = 2.6, 1.0
    pos = []
    for li, n in enumerate(layers):
        x = (li - (len(layers) - 1) / 2) * gap_x
        col = []
        for k in range(n):
            z = (k - (n - 1) / 2) * gap_z
            col.append((x, rnd.uniform(-0.45, 0.45), z))
        pos.append(col)
    cu = bpy.data.curves.new("links", "CURVE")
    cu.dimensions = "3D"
    for li in range(len(layers) - 1):
        for p in pos[li]:
            for q in pos[li + 1]:
                sp = cu.splines.new("POLY")
                sp.points.add(1)
                sp.points[0].co = (*p, 1)
                sp.points[1].co = (*q, 1)
    cu.bevel_depth = 0.012
    cu.materials.append(glow_mat("link", 0.9, 0.5))
    bpy.context.collection.objects.link(bpy.data.objects.new("links", cu))
    for li, col in enumerate(pos):
        m = mat(f"layer{li}", (0.02, 0.02, 0.024, 1), emit=acc(), strength=0.4)
        em = m.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
        t = F(10 + li * 24)
        for f, v in ((1, 0.4), (t - F(8), 0.4), (t, 7.0), (t + F(18), 1.2), (FRAMES, 1.2)):
            em.default_value = v
            em.keyframe_insert("default_value", frame=f)
        for p in col:
            sphere(p, 0.22, m, 24, 16)
    area_light((4, -6, 5), 500, 6)
    p0, p1 = swing((-2.0, -16.5, 2.4)), swing((2.5, -14.0, 1.2))
    cam, tgt = camera(p0, (0, 0, 0), lens=45)
    key(cam, "location", [(1, p0), (FRAMES, p1)])


def robot_arm():
    rnd = random.Random(S["seed"] + 9)
    body = mat("arm", (0.82, 0.82, 0.8, 1), metal=0.5, rough=0.28)
    dark = mat("joint", (0.03, 0.03, 0.035, 1), metal=0.8, rough=0.3)
    ring = glow_mat("ring", 4)

    def link(parent, loc, length, r=0.2):
        j = bpy.data.objects.new("j", None)
        bpy.context.collection.objects.link(j)
        j.parent = parent
        j.location = loc
        cyl = cylinder((0, 0, 0), r * 1.15, r * 2.1, dark, 24, rot=(0, math.radians(90), 0))
        cyl.parent = j
        band = cylinder((0, 0, 0), r * 1.18, r * 0.35, ring, 24, rot=(0, math.radians(90), 0))
        band.parent = j
        seg = box("seg", (0, 0, length / 2), (r * 1.6, r * 1.6, length), body, bevel=0.05)
        seg.parent = j
        return j

    cylinder((0, 0, 0.2), 1.0, 0.4, dark)
    cylinder((0, 0, 0.42), 1.02, 0.06, ring)
    turret = bpy.data.objects.new("turret", None)
    bpy.context.collection.objects.link(turret)
    turret.location = (0, 0, 0.4)
    shoulder = link(turret, (0, 0, 0.35), 2.4, 0.3)
    elbow = link(shoulder, (0, 0, 2.4), 2.0, 0.24)
    wrist = link(elbow, (0, 0, 2.0), 0.8, 0.17)
    for sx in (-1, 1):
        g = box("grip", (sx * 0.2, 0, 1.0), (0.07, 0.12, 0.45), dark)
        g.parent = wrist
        key(g, "location", [(1, (sx * 0.34, 0, 1.0)), (F(70), (sx * 0.12, 0, 1.0)), (F(110), (sx * 0.12, 0, 1.0)),
                            (FRAMES, (sx * 0.34, 0, 1.0))])
    box("payload", (3.0, 0.0, 0.18), (0.36, 0.36, 0.36), glow_mat("payload", 3, 0.7), bevel=0.02)
    s0, e0 = rnd.uniform(35, 55), rnd.uniform(60, 75)
    key(turret, "rotation_euler", [(1, (0, 0, math.radians(-70))), (F(70), (0, 0, math.radians(-8))),
                                   (F(110), (0, 0, math.radians(-8))), (FRAMES, (0, 0, math.radians(55)))])
    key(shoulder, "rotation_euler", [(1, (math.radians(-s0), 0, 0)), (F(70), (math.radians(s0 + 20), 0, 0)),
                                     (F(110), (math.radians(s0 + 20), 0, 0)), (FRAMES, (math.radians(10), 0, 0))])
    key(elbow, "rotation_euler", [(1, (math.radians(e0), 0, 0)), (F(70), (math.radians(-e0 - 10), 0, 0)),
                                  (F(110), (math.radians(-e0 - 10), 0, 0)), (FRAMES, (math.radians(30), 0, 0))])
    key(wrist, "rotation_euler", [(1, (math.radians(-20), 0, 0)), (F(70), (math.radians(35), 0, 0)),
                                  (FRAMES, (math.radians(-10), 0, 0))])
    floor(0.0, rough=0.2)
    area_light((5, -6, 7), 900, 6)
    area_light((-6, 3, 3), 300, 6, (0.8, 0.9, 1))
    p0, p1 = swing((10.5, -11.5, 4.8)), swing((9.0, -11.8, 4.2))
    cam, tgt = camera(p0, (0.5, 0, 2.6), lens=48)
    key(cam, "location", [(1, p0), (FRAMES, p1)])


BUILDERS = {
    "chip_hero": lambda: chip_hero(False), "chip_hero_alt": lambda: chip_hero(True), "chip_moat": chip_moat,
    "server_racks": server_racks, "wireframe": wireframe,
    "quads_vs_tris": lambda: quads_vs_tris(S["params"].get("left", "QUADS").upper(),
                                           S["params"].get("right", "TRIANGLES").upper()),
    "phone_slab": phone_slab, "laptop_open": laptop_open, "globe_network": globe_network,
    "rocket_orbit": rocket_orbit, "bar_towers": bar_towers, "circuit_traces": circuit_traces,
    "neural_net": neural_net, "robot_arm": robot_arm,
}


def build(template, params, preview=False, frames=FRAMES, frame=None):
    S.clear()
    S.update(accent=ACCENTS.get(params.get("accent", "lime"), ACCENTS["lime"]),
             variant=int(params.get("variant", 0)), seed=int(params.get("seed", 0)), params=params)
    reset(preview, frames, frame)
    BUILDERS[template]()
    return bpy.context.scene


def render(template, outdir, params, preview=False, frame=None, frames=FRAMES):
    sc = build(template, params, preview, frames, frame)
    sc.render.filepath = f"{outdir}/f_"
    bpy.ops.render.render(animation=True)
