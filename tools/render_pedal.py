"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] [-- --desk] [-- --dry]
(Blender 5.x), after python tools/face_paint.py and python tools/desk_wood.py.

The normal MPC build uses this script's checked-in results in tools/chassis/: pedal.png (the plate, 1280 x 628, RGBA
on a transparent film with the pedal's own shadow), desk.png (--desk: the butcher-block desk alone, same lights),
anchors.json (where every live control sits on the screen) and the toggle patches (tog_<name>_<n>.png: each mini
toggle in each of its positions). All geometry, materials and lighting are original. Positions are in inches (face_geom.py).
Same route as Howlz / Junkz 0.2.0 (handbook references/pedal-3d-process.md).
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

DRAFT = "--draft" in sys.argv
DESK = "--desk" in sys.argv          # the desk alone (desk.png)
DRY = "--dry" in sys.argv            # print the framing, render nothing
OUT = TOOLS / "chassis"
OUT.mkdir(exist_ok=True)
SW, SH = 1280, 628
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 24 if DRAFT else 220
scene.cycles.use_denoising = True
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in ("OPTIX", "CUDA", "HIP", "METAL"):
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        if any(dev.type == backend for dev in prefs.devices):
            for dev in prefs.devices:
                dev.use = dev.type == backend
            scene.cycles.device = "GPU"
            break
    except (TypeError, RuntimeError):
        continue
scene.render.resolution_x, scene.render.resolution_y = SW, SH
scene.render.resolution_percentage = 100
scene.render.film_transparent = not DESK
scene.render.image_settings.color_mode = "RGB" if DESK else "RGBA"
scene.world = bpy.data.worlds.new("Dim studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.17, 0.17, 0.18, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.30
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"


def material(name, color, metal=0.0, rough=0.4, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.08
    return m


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


BASE = srgb((74, 74, 78))                                  # the powder coat (face_paint.py's BASE)
chrome = material("Chrome", (0.86, 0.86, 0.86), 1.0, 0.08)
nickel = material("Satin nickel", (0.62, 0.62, 0.61), 1.0, 0.30)
black = material("Matte black knob", (0.014, 0.014, 0.015), 0.0, 0.42, 0.18)
screwm = material("Black oxide screw", (0.05, 0.05, 0.055), 0.8, 0.35)
rubber = material("Black plastic", (0.012, 0.012, 0.012), 0.0, 0.5)
led_red = material("LED lens red", srgb((120, 8, 10)), 0.0, 0.10, 0.9)
led_blue = material("LED lens blue", srgb((14, 40, 130)), 0.0, 0.10, 0.9)

# the top: the printed powder coat. The walls are plain; the print is laid on the top face only, with its hatching as a
# shallow relief.
pc = material("Powder coat", BASE, 0.0, 0.58)
nt = pc.node_tree
bsdf = nt.nodes["Principled BSDF"]
tc = nt.nodes.new("ShaderNodeTexCoord")
mp = nt.nodes.new("ShaderNodeMapping")
mp.inputs["Location"].default_value = (0.5, 0.5, 0)
mp.inputs["Scale"].default_value = (1.0 / G.PED_W, 1.0 / G.PED_L, 1)
tex = nt.nodes.new("ShaderNodeTexImage")
tex.image = bpy.data.images.load(str(OUT / "face.png"))
tex.extension = "EXTEND"
tex.interpolation = "Cubic"
geo = nt.nodes.new("ShaderNodeNewGeometry")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
top = nt.nodes.new("ShaderNodeMapRange")
top.inputs["From Min"].default_value = 0.55
top.inputs["From Max"].default_value = 0.90
mixc = nt.nodes.new("ShaderNodeMix")
mixc.data_type = "RGBA"
mixc.inputs["A"].default_value = (*BASE, 1)
bw = nt.nodes.new("ShaderNodeRGBToBW")
bump = nt.nodes.new("ShaderNodeBump")
bump.inputs["Strength"].default_value = 0.35
bump.inputs["Distance"].default_value = 0.01
nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
nt.links.new(sep.outputs["Z"], top.inputs["Value"])
nt.links.new(top.outputs["Result"], mixc.inputs["Factor"])
nt.links.new(tex.outputs["Color"], mixc.inputs["B"])
nt.links.new(mixc.outputs["Result"], bsdf.inputs["Base Color"])
nt.links.new(tex.outputs["Color"], bw.inputs["Color"])
nt.links.new(bw.outputs["Val"], bump.inputs["Height"])
nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])


def finish(obj, name, mat, bevel=0.0, segments=4):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Rolled edge", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        normal = obj.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
        normal.keep_sharp = True
    return obj


def box(name, loc, dims, mat, bevel=0.035, segments=4):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, name, mat, bevel, segments)


def cyl(name, loc, r, h, mat, rot=(0, 0, 0), bevel=0.012, n=96):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=loc, rotation=rot)
    o = bpy.context.object
    for f in o.data.polygons:
        f.use_smooth = len(f.vertices) == 4
    return finish(o, name, mat, bevel)


def lathe(name, x, y, z0, profile, mat, knurl=0, depth=0.0, seg=240):
    """A turned part from (z, r, knurl weight) rings; knurl > 0 cuts that many flutes where the weight is 1."""
    bm = bmesh.new()
    loops = []
    for zf, rf, kw in profile:
        loop = []
        for i in range(seg):
            a = i * math.tau / seg
            rib = 1.0 - depth * kw * (0.5 - 0.5 * math.cos(knurl * a)) if knurl else 1.0
            r = rf * rib
            loop.append(bm.verts.new((r * math.cos(a), r * math.sin(a), zf)))
        loops.append(loop)
    for la, lb in zip(loops, loops[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((la[i], la[j], lb[j], lb[i]))
    cap = bm.verts.new((0, 0, profile[-1][0]))
    for i in range(seg):
        bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], cap))
    bm.faces.new(list(reversed(loops[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    scene.collection.objects.link(o)
    me.materials.append(mat)
    return o


def knob_profile(R, h):
    """The pedal's knob: a wide plain skirt with a rolled edge, a ten-flute cap stepping in from it, a flat top."""
    return [(0.00, 0.97 * R, 0.0), (0.012, R, 0.0), (0.085, R, 0.0), (0.105, 0.94 * R, 0.0), (0.125, 0.80 * R, 0.0),
            (0.14, 0.80 * R, 1.0), (h - 0.03, 0.80 * R, 1.0), (h - 0.012, 0.785 * R, 0.3), (h, 0.74 * R, 0.0), (h, 0.0001, 0.0)]


H = G.PED_H
# the desk: an oiled butcher-block top (tools/desk_wood.py draws the colour and the relief, 192 px per inch).
# Under the pedal it is the shadow catcher, so the plate carries the pedal's real shadow and the wood's warm bounce;
# with --desk it is rendered by itself, as the page background.
TABLE_W, TABLE_H, TABLE_CX = 18.0, 10.0, 4.0
wood = bpy.data.materials.new("Butcher block")
wood.use_nodes = True
wn = wood.node_tree
wb = wn.nodes["Principled BSDF"]
wtc = wn.nodes.new("ShaderNodeTexCoord")
wmp = wn.nodes.new("ShaderNodeMapping")
wmp.inputs["Location"].default_value = (0.5 - TABLE_CX / TABLE_W, 0.5, 0)
wmp.inputs["Scale"].default_value = (1.0 / TABLE_W, 1.0 / TABLE_H, 1)
wcol = wn.nodes.new("ShaderNodeTexImage")
wcol.image = bpy.data.images.load(str(OUT / "desk_albedo.png"))
wcol.interpolation = "Cubic"
whgt = wn.nodes.new("ShaderNodeTexImage")
whgt.image = bpy.data.images.load(str(OUT / "desk_height.png"))
whgt.image.colorspace_settings.name = "Non-Color"
wbump = wn.nodes.new("ShaderNodeBump")
wbump.inputs["Strength"].default_value = 0.22
wbump.inputs["Distance"].default_value = 0.012
wrough = wn.nodes.new("ShaderNodeMapRange")       # pores and seams stay matt, the sanded wood takes the oil
wrough.inputs["To Min"].default_value = 0.68
wrough.inputs["To Max"].default_value = 0.50
wn.links.new(wtc.outputs["Object"], wmp.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], wcol.inputs["Vector"])
wn.links.new(wmp.outputs["Vector"], whgt.inputs["Vector"])
wn.links.new(wcol.outputs["Color"], wb.inputs["Base Color"])
wn.links.new(whgt.outputs["Color"], wbump.inputs["Height"])
wn.links.new(wbump.outputs["Normal"], wb.inputs["Normal"])
wn.links.new(whgt.outputs["Color"], wrough.inputs["Value"])
wn.links.new(wrough.outputs["Result"], wb.inputs["Roughness"])
wb.inputs["Coat Weight"].default_value = 0.10
wb.inputs["Coat Roughness"].default_value = 0.34

bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
catcher = bpy.context.object
catcher.name = "Desk"
catcher.data.materials.append(wood)
catcher.is_shadow_catcher = not DESK
box("Die-cast box", (0, 0, H / 2), (G.PED_W, G.PED_L, H), pc, 0.10, 12)
box("Base plate", (0, 0, 0.012), (G.PED_W - 0.03, G.PED_L - 0.03, 0.05), rubber, 0.01)

anchors = {"knobs": {}}
U = G.UNIT


def knob_anchor(name, x, y, z, r):
    anchors["knobs"][name] = dict(c=(x, y, z), ex=(x + r, y, z), ey=(x, y + r, z), ez=(x, y, z - r))


R = G.KNOB_R * U
KH = 0.40
for name, (u, v) in G.KNOBS.items():
    x, y = G.model_xy(u, v)
    cyl("Pot nut", (x, y, H + 0.012), R * 0.70, 0.024, nickel, bevel=0.004, n=6)
    lathe("%s knob" % name, x, y, H + 0.03, knob_profile(R, KH), black, knurl=10, depth=0.07)
    knob_anchor(name, x, y, H + 0.03 + KH, R * 0.76)

# footswitches: washer, hex nut, threaded bushing, the plunger (a little slimmer than a stage pedal's: it stands in front of
# the print and must not hide it)
FSS = 0.86
FSP = {}
for name, (u, v) in G.FS.items():
    fx, fy = G.model_xy(u, v)
    FSP[name] = (fx, fy)
    cyl("Switch washer", (fx, fy, H + 0.010), 0.38 * FSS, 0.020, nickel, bevel=0.004)
    o = cyl("Switch nut", (fx, fy, H + 0.062), 0.355 * FSS, 0.084, chrome, bevel=0.015, n=6)
    o.rotation_euler = (0, 0, math.radians(21))
    cyl("Switch bushing", (fx, fy, H + 0.15), 0.265 * FSS, 0.12, chrome, bevel=0.013)
    cyl("Switch plunger", (fx, fy, H + 0.27), 0.215 * FSS, 0.18, chrome, bevel=0.044)

# the mini toggles' nuts and bushings (their bats are rendered per position below)
TOG = {}
for name, (u, v, orient, n) in G.TOGGLES.items():
    tx, ty = G.model_xy(u, v)
    TOG[name] = (tx, ty, orient, n)
    cyl("Toggle washer", (tx, ty, H + 0.006), 0.135, 0.012, nickel, bevel=0.003)
    cyl("Toggle nut", (tx, ty, H + 0.030), 0.118, 0.040, chrome, bevel=0.008, n=6)
    cyl("Toggle bushing", (tx, ty, H + 0.078), 0.074, 0.060, chrome, bevel=0.010)
    cyl("Toggle well", (tx, ty, H + 0.109), 0.046, 0.006, rubber, bevel=0)

# the status LEDs: frosted lenses set in the paint
for name, (u, v) in G.LEDS.items():
    lx, ly = G.model_xy(u, v)
    cyl("LED", (lx, ly, H + 0.010), G.LED_R * U, 0.028, led_red if name == "Hold" else led_blue, bevel=0.012, n=48)

# jacks on both sides
jx, jy = G.model_xy(0, G.JACK_V)
for side in (-1, 1):
    px = side * G.PED_W / 2
    rot = (0, math.pi / 2, 0)
    cyl("Jack washer", (px + side * 0.008, jy, 0.62), 0.255, 0.016, rubber, rot, bevel=0.004)
    cyl("Jack nut", (px + side * 0.045, jy, 0.62), 0.225, 0.055, nickel, rot, bevel=0.012, n=6)
    cyl("Jack sleeve", (px + side * 0.105, jy, 0.62), 0.160, 0.075, nickel, rot, bevel=0.012)
    cyl("Jack bore", (px + side * 0.144, jy, 0.62), 0.105, 0.004, rubber, rot, bevel=0)


def area(name, loc, power, color, size, height, aim=(0, 0, 1.0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.shape = "RECTANGLE"
    ob.data.size = size
    ob.data.size_y = height


area("Key softbox", (-6.5, 2.5, 10), 1500, (1.0, 0.97, 0.93), 7, 5)
area("Front fill", (1.5, -9, 6), 520, (1.0, 0.98, 0.96), 8, 3)
area("Right edge", (8, 1, 5), 520, (0.82, 0.90, 1.0), 4, 6)
area("Back strip", (0, 9, 6), 420, (1.0, 0.92, 0.82), 9, 1.2)
area("Overhead reflector", (0, 7.0, 19.0), 700, (1.0, 1.0, 1.0), 16, 12, aim=(0, 0, 0))

# camera: in front of and above the pedal, the pedal framed on the left of the screen
TILT = math.radians(15)
DIST = 22.95                          # the pedal at 95 %, wood round it (0.2.1)
target = Vector((0, -0.02, H * 0.60))
bpy.ops.object.camera_add(location=target + Vector((0, -math.sin(TILT) * DIST, math.cos(TILT) * DIST)))
cam = bpy.context.object
cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "PERSP"
cam.data.lens = 70
cam.data.shift_x = 0.3433
cam.data.shift_y = 0.0
scene.camera = cam
bpy.context.view_layer.update()


def pixel(pos):
    v = world_to_camera_view(scene, cam, Vector(pos))
    return [round(SW * v.x, 2), round(SH * (1 - v.y), 2)]


layout = {"knobs": {k: {n: pixel(p) for n, p in d.items()} for k, d in anchors["knobs"].items()}}
layout["leds"] = {}
for name, (u, v) in G.LEDS.items():
    lx, ly = G.model_xy(u, v)
    layout["leds"][name] = pixel((lx, ly, H + 0.03))
lx, ly = G.model_xy(*G.LEDS["Hold"])
layout["led_r"] = round(pixel((lx + G.LED_R * U, ly, H))[0] - pixel((lx, ly, H))[0], 2)
layout["footswitches"] = {}
for name, (fx, fy) in FSP.items():
    layout["footswitches"][name] = dict(c=pixel((fx, fy, H + 0.25)), top=pixel((fx, fy + 0.36, H + 0.38)), bottom=pixel((fx, fy - 0.36, H)),
                                        left=pixel((fx - 0.36, fy, H + 0.1)), right=pixel((fx + 0.36, fy, H + 0.1)))
corners = [pixel((sx * G.PED_W / 2, sy * G.PED_L / 2, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (0, H)]
layout["box"] = [min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners)]
PATCH = {"v": (48, 72), "h": (62, 60)}
layout["toggles"] = {}
for name, (tx, ty, orient, n) in TOG.items():
    c = pixel((tx, ty, H + 0.16))
    gx, gy = round(c[0]), round(c[1])
    pw, ph = PATCH[orient]
    layout["toggles"][name] = dict(c=c, patch=[gx - pw // 2 + {"Hold Mode": -3, "Direction": 3}.get(name, 0), gy - ph // 2, pw, ph], n=n, orient=orient)
print("BOX", layout["box"])
if DRY:
    sys.exit(0)
if DESK:
    for ob in scene.objects:
        if ob.type == "MESH" and ob is not catcher:
            ob.hide_render = True
    scene.render.filepath = str(OUT / ("desk_draft.png" if DRAFT else "desk.png"))
    bpy.ops.render.render(write_still=True)
    sys.exit(0)
(OUT / "anchors.json").write_text(json.dumps(layout, indent=1) + "\n")
scene.render.filepath = str(OUT / ("pedal_draft.png" if DRAFT else "pedal.png"))
bpy.ops.render.render(write_still=True)


def bat(tx, ty, ang, orient):
    """The toggle's bat, leaning toward the top of the pedal / the right (ang > 0) or toward the player / the left (ang < 0)."""
    pivot = Vector((tx, ty, H + 0.090))
    if orient == "v":
        d = Vector((0, math.sin(ang), math.cos(ang)))
        rot = (-ang, 0, 0)
    else:
        d = Vector((math.sin(ang), 0, math.cos(ang)))
        rot = (0, ang, 0)
    a = cyl("Toggle bat", pivot + 0.14 * d, 0.032, 0.28, chrome, rot, 0.028, 48)
    b = cyl("Toggle bat root", pivot + 0.01 * d, 0.046, 0.05, chrome, rot, 0.018, 48)
    return a, b


def angles(n):
    return (-0.42, 0.0, 0.42) if n == 3 else (-0.42, 0.42)


def slug(name):
    return name.lower().replace("/", "").replace(" ", "_")


if DRAFT:
    objs = [o for name, (tx, ty, orient, n) in TOG.items() for o in bat(tx, ty, 0.42, orient)]
    scene.render.filepath = str(OUT / "pedal_draft_bats.png")
    bpy.ops.render.render(write_still=True)
else:
    # each toggle in each position, as a patch of whole screen pixels that lines up with the plate
    scene.render.use_border = True
    scene.render.use_crop_to_border = True
    for name, (tx, ty, orient, n) in TOG.items():
        x0, y0, pw, ph = layout["toggles"][name]["patch"]
        scene.render.border_min_x = (x0 + 0.01) / SW
        scene.render.border_max_x = (x0 + pw + 0.01) / SW
        scene.render.border_min_y = (SH - y0 - ph + 0.01) / SH
        scene.render.border_max_y = (SH - y0 + 0.01) / SH
        for pos, ang in enumerate(angles(n)):
            objs = bat(tx, ty, ang, orient)
            scene.render.filepath = str(OUT / ("tog_%s_%d.png" % (slug(name), pos)))
            bpy.ops.render.render(write_still=True)
            for o in objs:
                bpy.data.objects.remove(o, do_unlink=True)
