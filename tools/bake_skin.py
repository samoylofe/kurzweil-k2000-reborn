#!/usr/bin/env python3
"""Bakes design/interface.blend, lit, into the app's skin (app/resources/skin) and prints the panel's layout.

    pip install bpy numpy pillow      (and the Liberation fonts: metric copies of the Arial Narrow the model names)
    python3 tools/bake_skin.py [--samples N] [--only chassis,down,wheel,volume,led,glass,layout]

The model is not changed on disk. The lit scene, as rendered, is written to design/interface_studio.blend.
"""
import argparse, math, tempfile
from pathlib import Path

import bpy, mathutils
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
SKIN = ROOT / "app/resources/skin"
FONTS = Path("/usr/share/fonts/truetype/liberation")
keyboard = []                       # the objects that build_keyboard() makes

LEFT, WIDE = -12.0, 21.263          # the rack, ears and all, in model units
W, H = 2400, 800                    # the art: two pixels to a panel unit
KH = 444                            # the keyboard's, under it: panel units 400 to 622
UNIT = 1200 / WIDE                  # panel units to a model unit
TOP = WIDE * H / W / 2
CX = LEFT + WIDE / 2

# The panel's names -> the model's objects.
BUTTONS = {
    "edit": "SoftKey1", **{f"soft{i}": f"SoftKey{i + 1}" for i in range(1, 7)}, "exit": "SoftKey8.001",
    "program": "Program", "setup": "Setup", "quickaccess": "Q Access", "effects": "Effects", "midi": "MIDI",
    "master": "Master", "song": "Song", "disk": "Disk", "chan+": "BankUp", "chan-": "BankDown",
    "up": "NavUp", "left": "NavLeft", "right": "NavRight", "down": "NavDown", "minus": "ValueMinus", "plus": "ValuePlus",
    **{str(i): f"Key{i}" for i in range(10)}, "plusminus": "Key+_-", "clear": "KeyCLR",
    "cancel": "Cancel.001", "enter": "Enter", "settings": "Cancel", "hideKeyboard": "Cancel.002",
}
DRIVES = (("floppy", "Floppy", -1.0), ("scsi0", "SCSI 0", -1.55), ("scsi1", "SCSI 1", -2.1))
SLOT_X, SLOT_W, SLOT_H = 2.15, 3.2, .4
VOLUME = (-9.75, -1.0)


def obj(name):
    return bpy.data.objects[name]


def centre(name):
    o = obj(name)
    return tuple((sum((o.matrix_world @ mathutils.Vector(c) for c in o.bound_box), mathutils.Vector()) / 8)[:2])


def px(x, y):
    return (x - LEFT) * W / WIDE, (TOP - y) * W / WIDE


def text(body, x, y, size, material, font="Italic", align="CENTER"):
    curve = bpy.data.curves.new(body, "FONT")
    curve.body, curve.size, curve.align_x = body, size, align
    curve.font = bpy.data.fonts.load(str(FONTS / f"LiberationSansNarrow-{font}.ttf"), check_existing=True)
    curve.materials.append(material)
    o = bpy.data.objects.new(body, curve)
    bpy.context.scene.collection.objects.link(o)
    o.location = (x, y, .012)
    return o


def wordmark():
    """The model lays a bold and a plain text over each other, which collide with these fonts: set it as one line."""
    green = obj("V.A.S.T. Player.002").material_slots[0].material
    white = obj("K2000R.001").material_slots[0].material
    for name in ("V.A.S.T. Player.002", "K2000R.001", "K2000R.002"):
        obj(name).hide_render = True
    body = "R. A. S. T.   Reborn  Architecture  Synthesis  Technology"
    o = text(body, -.64, -3.08, .31, green, "Regular")
    curve = o.data
    curve.materials.append(white)
    curve.font_bold = bpy.data.fonts.load(str(FONTS / "LiberationSansNarrow-Bold.ttf"), check_existing=True)
    start = body.index("Reborn")
    for i, f in enumerate(curve.body_format):
        if i >= start:
            f.material_index = 1
            f.use_bold = body[i - 1] == " "


def fit_labels():
    """KEYBOARD and SETTINGS in the bold, both at the one size that lets the longer fill its button."""
    labels = [obj("CANCEL.002"), obj("CANCEL")]
    bold = bpy.data.fonts.load(str(FONTS / "LiberationSansNarrow-Bold.ttf"), check_existing=True)
    for o in labels:
        o.data.font, o.data.size = bold, 1
    bpy.context.view_layer.update()
    size = min(.94 / max(o.dimensions.x for o in labels), .22 / max(o.dimensions.y for o in labels))
    for o in labels:
        o.data.size, o.data.align_x, o.data.align_y = size, "CENTER", "BOTTOM_BASELINE"
    bpy.context.view_layer.update()
    for o in labels:  # the capitals' middle on the key's
        height, key = o.dimensions.y, centre(o.parent.name)
        x, y = centre(o.name)
        o.matrix_world = mathutils.Matrix.Translation((key[0] - x, key[1] - y, 0)) @ o.matrix_world


# --- The keyboard strip, modelled here, in panel units: u across, v down from the top of the window. ---

def at(u, v):
    return LEFT + u / UNIT, TOP - v / UNIT


def material(name, colour, rough, metal=0.0, coat=0.0, grain=0.0):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nodes, links = m.node_tree.nodes, m.node_tree.links
    shader = nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*colour, 1)
    shader.inputs["Roughness"].default_value = rough
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Coat Weight"].default_value = coat
    shader.inputs["Coat Roughness"].default_value = .08
    if grain:  # the fine tooth of moulded plastic and cloth
        noise, bump = nodes.new("ShaderNodeTexNoise"), nodes.new("ShaderNodeBump")
        place = nodes.new("ShaderNodeNewGeometry")
        noise.inputs["Scale"].default_value = 70
        bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = grain, .01
        links.new(place.outputs["Position"], noise.inputs["Vector"])
        links.new(noise.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    return m


def link(name, mesh, mat, bevel=0.0):
    mesh.materials.append(mat)
    o = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(o)
    if bevel:
        mod = o.modifiers.new("bevel", "BEVEL")
        mod.width, mod.segments, mod.limit_method = bevel, 4, "ANGLE"
        for face in mesh.polygons:
            face.use_smooth = True
        mod.harden_normals = True
    keyboard.append(o)
    return o


def prism(name, outline, z0, z1, mat, bevel=0.0):
    """A solid with this outline, in panel units, between two heights."""
    points = [at(u, v) for u, v in outline]
    n = len(points)
    verts = [(x, y, z0) for x, y in points] + [(x, y, z1) for x, y in points]
    faces = [list(range(n))[::-1], list(range(n, 2 * n))]
    faces += [[i, (i + 1) % n, (i + 1) % n + n, i + n] for i in range(n)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.validate()
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return link(name, mesh, mat, bevel)


def box(name, u, v, w, h, z0, z1, mat, bevel=0.0):
    return prism(name, [(u, v), (u + w, v), (u + w, v + h), (u, v + h)], z0, z1, mat, bevel)


def frame(name, u, v, w, h, edge, z, mat):
    for i, (a, b, c, d) in enumerate(((u - edge, v - edge, w + 2 * edge, edge), (u - edge, v + h, w + 2 * edge, edge),
                                      (u - edge, v, edge, h), (u + w, v, edge, h))):
        box(f"{name} {i}", a, b, c, d, 0, z, mat, .012)


def label(body, u, v, size, mat, font="Bold"):
    o = text(body, *at(u, v), size, mat, font)
    keyboard.append(o)
    return o


def key_areas():
    """Panel::keys() and keyArea(), in Panel.cpp."""
    left, top, width, height = 346, 412, 830 / 36, 190
    white = 0
    for k in range(36, 97):
        if 0x54A >> k % 12 & 1:
            yield k, True, (left + white * width - .3 * width, top, .6 * width, 118)
        else:
            yield k, False, (left + white * width, top, width, height)
            white += 1


def build_keyboard():
    """Returns what moves: the white keys, the black keys, the switches."""
    steel, ear = obj("Full rack faceplate").material_slots[0].material, obj("Rack mounting ear").material_slots[0].material
    legend = obj("K2000R.001").material_slots[0].material
    green = obj("V.A.S.T. Player.002").material_slots[0].material
    plastic = material("Key black", (.006, .006, .007), .22, coat=.4, grain=.03)
    ivory = material("Key ivory", (.88, .85, .76), .2, coat=.5, grain=.015)
    cap = material("Cap rubber", (.022, .023, .026), .42, grain=.12)
    dark = material("Well", (.002, .002, .0025), .75)
    felt = material("Felt", (.16, .004, .006), 1.0, grain=.9)
    silver = material("Marker", (.6, .62, .66), .35, metal=.6)
    chrome = material("Trim", (.22, .23, .25), .25, metal=1)

    box("Keyboard plate", -8, 401.5, 1216, 228, -.4, 0, steel)
    box("Seam", -8, 398, 1216, 3.5, -.5, -.03, dark)
    box("Cheek left", 0, 402, 17, 220, 0, .34, ear, .09)
    box("Cheek right", 1183, 402, 17, 220, 0, .34, ear, .09)

    # The keys, in their well, with the felt behind them.
    box("Key well", 342, 405, 838, 201, .001, .006, dark)
    frame("Key well rim", 342, 405, 838, 201, 3, .16, plastic)
    box("Felt", 344, 406.5, 834, 8, 0, .34, felt, .015)
    whites, blacks = {}, {}
    for k, black, (u, v, w, h) in key_areas():
        if black:
            body = box(f"Key {k}", u + .6, v, w - 1.2, h - 1, .2, .56, plastic, .075)
            blacks[k] = body
            continue
        # a white key, cut back where the black ones lie
        cut_left = .3 * w + .6 if k % 12 in (2, 4, 7, 9, 11) and k > 36 else 0
        cut_right = .3 * w + .6 if k % 12 in (0, 2, 5, 7, 9) and k < 96 else 0
        a, b, c = u + .55, u + w - .55, v + 119
        outline = [(a + cut_left, v), (b - cut_right, v), (b - cut_right, c), (b, c), (b, v + h), (a, v + h), (a, c), (a + cut_left, c)]
        outline = [pt for i, pt in enumerate(outline) if pt != outline[i - 1]]
        whites[k] = prism(f"Key {k}", outline, .02, .3, ivory, .045)

    # Sliders: a slot each, and one cap for all three.
    for name, u in (("Data", 82), ("Pressure", 204), ("Pedal", 250)):
        box(f"{name} slot", u - 3.5, 414, 7, 176, .001, .008, dark)
        frame(f"{name} slot rim", u - 3.5, 414, 7, 176, 1.6, .035, chrome)
        for i in range(11):
            for side in (-1, 1):
                box(f"{name} tick {i} {side}", u + side * 13 - (3 if i % 5 else 5), 422 + i * 16 - .6, 6 if i % 5 else 10, 1.2, 0, .006, silver)
    # Wheels' wells.
    for u in (124, 162):
        box("Wheel well", u - 13, 417, 26, 170, .001, .006, dark)
        frame("Wheel well rim", u - 13, 417, 26, 170, 4, .19, plastic)

    for name, u in (("Data", 82), ("Pitch", 124), ("Mod", 162), ("Pressure", 204), ("Pedal", 250), ("Pedals", 304)):
        label(name, u, 612, .25, legend)
    label("Switch", 304, 436, .25, green)
    switches = []
    for i, v in enumerate((444, 502)):
        box(f"Switch well {i}", 279, v - 3, 50, 28, .001, .006, dark)
        frame(f"Switch rim {i}", 279, v - 3, 50, 28, 2, .05, plastic)
        key = box(f"Switch {i + 1}", 282, v, 44, 22, .01, .2, cap, .06)
        number = label(str(i + 1), 304, v + 16, .27, legend)
        number.location.z = .202
        switches.append((key, number))
    return whites, blacks, switches


def moving_parts():
    """The slider's cap and the two wheels, each alone, to be rendered as pictures that the app moves."""
    cap = bpy.data.materials["Cap rubber"]
    silver = bpy.data.materials["Marker"]
    mark = len(keyboard)
    box("Cap", 66, 492, 32, 20, .12, .46, cap, .07)
    box("Cap line", 69, 501.1, 26, 1.8, .455, .468, silver)
    for i, dv in enumerate((-6, -3.4, 4.4, 7)):
        box(f"Cap grip {i}", 69, 502 + dv - .45, 26, .9, .455, .475, cap, .004)
    slider = keyboard[mark:]
    wheels = []
    radius, proud = 2.6, .42
    for u in (124, 162):
        x, y = at(u, 502)
        rig = bpy.data.objects.new("Wheel rig", None)
        bpy.context.scene.collection.objects.link(rig)
        rig.location = (x, y, proud - radius)
        # a drum on its side, its rim ribbed, with a dished mark to follow
        half, steps = 11 / UNIT, 720
        verts, faces = [], []
        for i in range(steps):
            a = math.tau * i / steps
            degrees = (math.degrees(a) + 180) % 360 - 180  # from the top
            r = radius - .022 * (.5 - .5 * math.cos(a * 120))
            if abs(degrees) < 3.6:
                r = radius - .075 * math.cos(math.radians(degrees / 3.6 * 90))
            for side, shrink in ((-half, .05), (-half * .82, 0), (half * .82, 0), (half, .05)):
                verts.append((side, (r - shrink) * math.sin(a), (r - shrink) * math.cos(a)))
        for i in range(steps):
            j = (i + 1) % steps
            faces += [[i * 4 + k, i * 4 + k + 1, j * 4 + k + 1, j * 4 + k] for k in range(3)]
        faces += [[i * 4 for i in range(steps)], [i * 4 + 3 for i in range(steps)][::-1]]
        mesh = bpy.data.meshes.new("Wheel")
        mesh.from_pydata(verts, [], faces)
        drum = link("Wheel drum", mesh, material("Wheel rubber", (.035, .037, .042), .36, grain=.05))
        drum.parent = rig
        line = bpy.data.meshes.new("Wheel mark")
        r = radius - .068
        line.from_pydata([(-half * .7, -.012, r), (half * .7, -.012, r), (half * .7, .012, r), (-half * .7, .012, r)], [], [(0, 1, 2, 3)])
        stripe = link("Wheel mark", line, silver)
        stripe.parent = rig
        wheels.append((rig, [drum, stripe]))
    return slider, wheels


def copy_of(name, new, x, y, scale):
    o = obj(name).copy()
    o.data = o.data.copy()
    o.name = new
    bpy.context.scene.collection.objects.link(o)
    centre = sum((obj(name).matrix_world @ mathutils.Vector(c) for c in obj(name).bound_box), mathutils.Vector()) / 8
    move = mathutils.Matrix.Translation((x, y, centre.z)) @ mathutils.Matrix.Scale(scale, 4) @ mathutils.Matrix.Translation(-centre)
    o.matrix_world = move @ obj(name).matrix_world
    return o


def additions():
    """What the app needs and the model has no place for yet, made of the model's own parts."""
    white = obj("Power").material_slots[0].material
    recess = obj("SoftKey1 recess").material_slots[0].material
    rim = obj("Rack screw head").material_slots[0].material
    edge = obj("Rack mounting ear").material_slots[0].material
    for _, label, y in DRIVES:
        for half, z, material in (((SLOT_W / 2 + .02, SLOT_H / 2 + .02), .004, edge), ((SLOT_W / 2, SLOT_H / 2), .008, recess)):
            mesh = bpy.data.meshes.new("slot")
            w, h = half
            mesh.from_pydata([(-w, -h, 0), (w, -h, 0), (w, h, 0), (-w, h, 0)], [], [(0, 1, 2, 3)])
            mesh.materials.append(material)
            o = bpy.data.objects.new(f"{label} slot", mesh)
            bpy.context.scene.collection.objects.link(o)
            o.location = (SLOT_X, y, z)
        text(label, SLOT_X - SLOT_W / 2 - .12, y - .07, .22, white, align="RIGHT")
    copy_of("Power switch bezel", "Volume bezel", *VOLUME, 1.25)
    knob = copy_of("Power switch", "Volume knob", *VOLUME, 1.45)
    mark = copy_of("Power switch indicator", "Volume mark", VOLUME[0], VOLUME[1] + .17, 1.2)
    bpy.context.view_layer.update()
    pivot = bpy.data.objects.new("VolumeRig", None)
    bpy.context.scene.collection.objects.link(pivot)
    pivot.location = (*VOLUME, 0)
    bpy.context.view_layer.update()
    for o in (knob, mark):
        o.parent, o.matrix_parent_inverse = pivot, pivot.matrix_world.inverted()
    mark.location.z += .05
    mark.data.materials.clear()
    mark.data.materials.append(rim)
    text("Volume", VOLUME[0], VOLUME[1] - .62, .2, white, "Regular")


def area(name, at, energy, size, color=(1, 1, 1), size_y=None):
    light = bpy.data.lights.new(name, "AREA")
    light.energy, light.size, light.color = energy, size, color
    if size_y:
        light.shape, light.size_y = "RECTANGLE", size_y
    o = bpy.data.objects.new(name, light)
    bpy.context.scene.collection.objects.link(o)
    o.location = at
    o.rotation_euler = (mathutils.Vector((CX, 0, 0)) - o.location).to_track_quat("-Z", "Y").to_euler()


def studio(samples):
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.samples, s.cycles.seed = samples, 1
    s.cycles.use_adaptive_sampling = s.cycles.use_denoising = True
    s.render.film_transparent = True
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "AgX - Medium High Contrast"
    s.view_settings.exposure = .25
    s.world = world = bpy.data.worlds.new("studio")
    world.use_nodes = True
    background = world.node_tree.nodes["Background"]
    background.inputs[0].default_value = (.55, .6, .7, 1)
    background.inputs[1].default_value = .6
    area("Key", (CX - 7, 7, 8), 1100, 6, (1, .97, .93))       # from the upper left, as the shadows should fall
    area("Fill", (CX + 10, -4, 9), 500, 9, (.86, .91, 1))
    area("Top strip", (CX, 8, 4), 600, 22, (1, .96, .9), 1.2)  # the sheen along the brushed steel
    camera = bpy.data.cameras.new("Panel")
    camera.type, camera.ortho_scale = "ORTHO", WIDE
    s.camera = bpy.data.objects.new("Panel camera", camera)
    s.collection.objects.link(s.camera)
    s.camera.location = (CX, 0, 20)
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = W, H, 100
    s.render.image_settings.file_format, s.render.image_settings.color_mode = "PNG", "RGBA"


def prepare(samples):
    keyboard.clear()
    bpy.ops.wm.open_mainfile(filepath=str(ROOT / "design/interface.blend"), load_ui=False)
    files = {"ARIALN.TTF": "Regular", "ARIALNI.TTF": "Italic", "ARIALNB.TTF": "Bold"}
    for o in bpy.data.objects:
        if o.type == "FONT" and (style := files.get(o.data.font.filepath.split("/")[-1])):
            o.data.font = bpy.data.fonts.load(str(FONTS / f"LiberationSansNarrow-{style}.ttf"), check_existing=True)
    # The display is the app's to draw; a second Enter button lies exactly on the first.
    for o in bpy.data.objects:
        if o.name.startswith(("ProgramMode", "2 Stable", "Octav", "LCD glass", "ENTER.001", "Enter.001", "Enter recess.001")):
            o.hide_render = True
        if o.name == "LCD backlight" or any(m.material and m.material.name == "LCD backlight" for m in o.material_slots):
            o.hide_render = True
    # The plates reach the art's top and bottom, 3:1 as the app's rack is.
    for name in ("Full rack faceplate", "Rack mounting ear", "Rack mounting ear.001", "Left ear seam", "Right ear seam"):
        o = obj(name)
        bpy.context.view_layer.update()
        ys = [(o.matrix_world @ mathutils.Vector(c)).y for c in o.bound_box]
        middle, half = (max(ys) + min(ys)) / 2, (max(ys) - min(ys)) / 2
        grow = (TOP + .02) / half
        o.matrix_world = mathutils.Matrix.Translation((0, 0, 0)) @ mathutils.Matrix.Diagonal((1, grow, 1, 1)) @ mathutils.Matrix.Translation((0, -middle, 0)) @ o.matrix_world
    # Lamps are dark in the art; the app lights them.
    off = bpy.data.materials["LED off"]
    for name in [f"Mode LED {i}" for i in range(1, 9)] + ["Power switch indicator"]:
        o = obj(name)
        o.data = o.data.copy()
        o.data.materials.clear()
        o.data.materials.append(off)
    # The power lamp sits in the middle of its button.
    bpy.context.view_layer.update()
    dot, knob = centre("Power switch indicator"), centre("Power switch")
    obj("Power switch indicator").matrix_world = (mathutils.Matrix.Translation((knob[0] - dot[0], knob[1] - dot[1], 0)) @
                                                 obj("Power switch indicator").matrix_world)
    # The name stands over the middle of the display.
    for name in ("K2000R", "V.A.S.T. Player", "V.A.S.T. Player.001"):
        obj(name).location.x -= 2.35
    fit_labels()
    wordmark()
    additions()
    studio(samples)


def render(path, box=None):
    """The whole art, or the box (left, top, width, height) of it."""
    r = bpy.context.scene.render
    r.use_border = r.use_crop_to_border = box is not None
    if box:  # a little more, then cut: Blender truncates the fractions to pixels
        x, y, w, h = box
        r.border_min_x, r.border_max_x = (x - 4 + .5) / W, (x + w + 4 + .5) / W
        r.border_min_y, r.border_max_y = (H - y - h - 4 + .5) / H, (H - y + 4 + .5) / H
    r.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    image = Image.open(path).convert("RGBA")
    return image.crop((4, 4, 4 + box[2], 4 + box[3])) if box else image


def round_mask(image, solid, edge):
    side = image.width
    y, x = np.mgrid[0:side, 0:side] - (side - 1) / 2
    alpha = np.clip((edge - np.hypot(x, y)) / (edge - solid), 0, 1)
    a = np.array(image)
    a[..., 3] = (a[..., 3] * alpha).astype(np.uint8)
    return Image.fromarray(a)


def soft_edges(image):
    """The cap's shadow, let go before the picture ends, or its edge would show as a box. The cap is 64 x 40, 12 in."""
    a = np.array(image).astype(float)
    y, x = np.mgrid[0:a.shape[0], 0:a.shape[1]] + .5
    far = np.hypot(np.maximum(np.maximum(12 - x, x - 76), 0), np.maximum(np.maximum(10 - y, y - 50), 0))
    a[..., 3] *= np.clip(1 - far / 10, 0, 1) ** 2
    return Image.fromarray(a.astype(np.uint8))


def square(centre, side):
    x, y = px(*centre)
    return (round(x - side / 2), round(y - side / 2), side, side)


def wheel_centre():
    return tuple(obj("WheelRig.001").location[:2])


def strip(name, rig, box, solid, edge, angles, tmp):
    side = box[2]
    out = Image.new("RGBA", (side, side * len(angles)))
    start = rig.rotation_euler.z
    for i, turn in enumerate(angles):
        rig.rotation_euler.z = start - turn  # clockwise on the screen
        out.paste(round_mask(render(tmp / "frame.png", box), solid, edge), (0, i * side))
    rig.rotation_euler.z = start
    out.save(SKIN / name, optimize=True)


def indigo():
    for name in ("Brushed charcoal steel", "Rack ear steel"):
        shader = bpy.data.materials[name].node_tree.nodes["Principled BSDF"]
        shader.inputs["Base Color"].default_value = (.022, .02, .12, 1) if name.startswith("Brushed") else (.011, .01, .065, 1)


def press():
    """Every button a little smaller about its own middle, and deeper. Its lettering is its child, and goes with it."""
    bpy.context.view_layer.update()
    for name in BUTTONS.values():
        o = obj(name)
        middle = mathutils.Vector((*centre(name), 0))
        o.matrix_world = (mathutils.Matrix.Translation(middle + mathutils.Vector((0, 0, -.06))) @
                          mathutils.Matrix.Scale(.95, 4) @ mathutils.Matrix.Translation(-middle)) @ o.matrix_world


def pressed(tag):
    """keys_down: the art with every button pressed. Only the rows that have buttons are rendered again."""
    kept = {name: obj(name).matrix_world.copy() for name in BUTTONS.values()}
    press()
    with tempfile.TemporaryDirectory() as folder:
        rows = render(Path(folder) / "down.png", (4, 150, W - 8, 520))
    for name, matrix in kept.items():
        obj(name).matrix_world = matrix
    art = Image.open(SKIN / f"chassis{tag}.png").convert("RGBA")
    art.paste(rows, (4, 150))
    art.save(SKIN / f"keys_down{tag}.png", optimize=True)


def glass():
    w, h = 732, 200
    image = Image.new("RGBA", (w, h))
    shade = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(shade)
    d.rectangle((0, 0, w, 9), fill=110)
    d.rectangle((0, 0, 6, h), fill=70)
    image.paste((0, 0, 0, 255), mask=shade.filter(ImageFilter.GaussianBlur(5)))
    sheen = Image.new("L", (w, h), 0)
    ImageDraw.Draw(sheen).polygon([(w * .52, 0), (w * .74, 0), (w * .6, h), (w * .38, h)], fill=16)
    white = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    white.putalpha(sheen.filter(ImageFilter.GaussianBlur(3)))
    Image.alpha_composite(image, white).save(SKIN / "glass.png", optimize=True)


def layout():
    bpy.context.view_layer.update()
    def units(x0, y0, x1, y1):
        return tuple(round(v, 1) for v in ((x0 - LEFT) * UNIT, (TOP - y1) * UNIT, (x1 - x0) * UNIT, (y1 - y0) * UNIT))
    for name, o in BUTTONS.items():
        corners = [obj(o).matrix_world @ mathutils.Vector(c) for c in obj(o).bound_box]
        xs, ys = [c.x for c in corners], [c.y for c in corners]
        print("ITEM", name, *units(min(xs), min(ys), max(xs), max(ys)))
    for name, _, y in DRIVES:
        print("ITEM", name, *units(SLOT_X - SLOT_W / 2, y - SLOT_H / 2, SLOT_X + SLOT_W / 2, y + SLOT_H / 2))
    for i in range(1, 9):
        print("LAMP", i, *(round(v / 2, 1) for v in px(*centre(f"Mode LED {i}"))))
    print("POWER", *(round(v / 2, 1) for v in px(*centre("Power switch indicator"))))
    print("WHEEL", [v / 2 for v in square(wheel_centre(), 240)])
    print("VOLUME", [v / 2 for v in square(VOLUME, 104)])
    print("LCD", units(-7.95, .35, -1.51, 2.08))


def keyboard_pass():
    """Turns the camera and the lights down to the keyboard, so that it is lit just as the rack is."""
    s = bpy.context.scene
    drop = (H / 2 + KH / 2) * WIDE / W
    for o in s.objects:
        if o.type in ("LIGHT", "CAMERA"):
            o.location.y -= drop
    s.render.resolution_y = KH


def show(objects, seen):
    for o in objects:
        o.hide_render = not seen


def render_keyboard(parts, tmp):
    whites, blacks, switches = build_keyboard()
    slider, wheels = moving_parts()
    keyboard_pass()
    rack = [o for o in bpy.context.scene.objects if o.type in ("MESH", "FONT") and o not in keyboard]
    hidden = {o: o.hide_render for o in rack}
    show(rack, False)
    moving = slider + [o for _, drum in wheels for o in drum]
    show(moving, False)
    r = bpy.context.scene.render
    global H
    rack_height, H = H, KH  # render() cuts boxes out of the picture it is making

    def press(keys, down):
        for o in keys:
            o.location.z += -.11 if down else .11
            o.location.y += -.018 if down else .018

    if "keyboard" in parts:
        render(SKIN / "keyboard.png")
        tint = {}
        for name in ("Key ivory", "Key black"):
            shader = bpy.data.materials[name].node_tree.nodes["Principled BSDF"]
            tint[name] = tuple(shader.inputs["Base Color"].default_value)
        pressed_keys = [o for pair in switches for o in pair]
        bpy.data.materials["Key ivory"].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.24, .40, .62, 1)
        press(list(whites.values()) + pressed_keys, True)
        render(SKIN / "keyboard_down.png")
        press(list(whites.values()) + pressed_keys, False)
        bpy.data.materials["Key ivory"].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = tint["Key ivory"]
        bpy.data.materials["Key black"].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.03, .08, .17, 1)
        press(blacks.values(), True)
        render(SKIN / "keyboard_down_black.png")
        press(blacks.values(), False)
        bpy.data.materials["Key black"].node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = tint["Key black"]

    if "moving" in parts:
        fixed = [o for o in keyboard if o not in moving]
        # The cap alone, with its shadow on a plate that is otherwise not seen.
        show(fixed, False)
        show(slider, True)
        catcher = box("Catcher", 20, 450, 140, 110, -.01, 0, bpy.data.materials["Well"])
        catcher.is_shadow_catcher = True
        soft_edges(render(tmp / "cap.png", (132 - 12, 184 - 10, 88, 64))).save(SKIN / "cap.png", optimize=True)
        catcher.hide_render = True
        show(slider, False)
        # The wheels in their wells: 32 places, from the bottom of the travel to the top.
        show(fixed, True)
        travel = math.asin(70 / UNIT / 2.6)
        for name, u, (rig, drum) in zip(("pitch", "mod"), (124, 162), wheels):
            show(drum, True)
            strip_box = (u * 2 - 24, (418 - 400) * 2, 48, 336)
            out = Image.new("RGBA", (48, 336 * 32))
            for i in range(32):
                rig.rotation_euler.x = travel * (1 - 2 * i / 31)  # a turn about +x takes the top of the drum down the screen
                out.paste(render(tmp / "wheel.png", strip_box), (0, i * 336))
            out.save(SKIN / f"{name}.png", optimize=True)
            rig.rotation_euler.x = 0

    show(moving, True)
    H = rack_height
    r.resolution_y = H
    return rack, hidden


def indigo_keyboard():
    moving = [o for o in keyboard if o.name.startswith(("Wheel drum", "Wheel mark", "Cap", "Catcher"))]
    show(moving, False)
    indigo()
    render(SKIN / "keyboard_indigo.png")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=int, default=96)
    parser.add_argument("--only", default="layout,led,glass,volume,wheel,chassis,down,keyboard,moving")
    args = parser.parse_args()
    parts = args.only.split(",")
    prepare(args.samples)
    if not {"keyboard", "moving"} & set(parts):
        rack_parts(parts)
        return
    rack_parts(parts)
    prepare(args.samples)
    with tempfile.TemporaryDirectory() as folder:
        global H
        render_keyboard(parts, Path(folder))
        # The whole front, lit, as one scene to look over in Blender.
        show([o for o in keyboard if o.name.startswith("Catcher")], False)
        bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "design/interface_studio.blend"), copy=True, compress=True)
        if "keyboard" in parts:
            for o in bpy.context.scene.objects:
                if o.type in ("MESH", "FONT") and o not in keyboard:
                    o.hide_render = True
            bpy.context.scene.render.resolution_y = KH
            H = KH
            indigo_keyboard()


def rack_parts(parts):
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        if "layout" in parts:
            layout()
        if "led" in parts:
            lamp = obj("Mode LED 1")
            lamp.data.materials[0] = bpy.data.materials["Red LED"]
            bpy.context.scene.view_settings.view_transform = "Standard"  # or the red turns pink
            bpy.context.scene.view_settings.look = "None"
            bpy.context.scene.view_settings.exposure = -1.6
            box = square(centre(lamp.name), 80)
            bright = render(tmp / "led.png", box)
            bpy.context.scene.view_settings.view_transform = "AgX"
            bpy.context.scene.view_settings.look = "AgX - Medium High Contrast"
            bpy.context.scene.view_settings.exposure = .25
            core = round_mask(Image.new("RGBA", (80, 80), (255, 55, 35, 255)), 6, 7.5)
            halo = round_mask(Image.new("RGBA", (80, 80), (255, 30, 20, 90)), 4, 20)
            Image.alpha_composite(halo, core).save(SKIN / "led.png", optimize=True)
            lamp.data.materials[0] = bpy.data.materials["LED off"]
        if "glass" in parts:
            glass()
        if "volume" in parts:
            # 64 frames, from seven o'clock to five
            turns = [math.radians(-135 + 270 * i / 63) for i in range(64)]
            strip("volume.png", obj("VolumeRig"), square(VOLUME, 104), 37, 40, turns, tmp)
        if "wheel" in parts:
            strip("wheel.png", obj("WheelRig.001"), square(wheel_centre(), 240), 111, 114, [math.tau * i / 64 for i in range(64)], tmp)
        for colour, tag in (("black", ""), ("indigo", "_indigo")):
            if colour == "indigo":
                indigo()
            if "chassis" in parts:
                render(SKIN / f"chassis{tag}.png")
            if "down" in parts:
                pressed(tag)


if __name__ == "__main__":
    main()
