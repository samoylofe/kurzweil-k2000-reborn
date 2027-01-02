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

LEFT, WIDE = -12.0, 21.263          # the rack, ears and all, in model units
W, H = 2400, 800                    # the art: two pixels to a panel unit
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
    o = text(body, -.64, -2.83, .31, green, "Regular")
    curve = o.data
    curve.materials.append(white)
    curve.font_bold = bpy.data.fonts.load(str(FONTS / "LiberationSansNarrow-Bold.ttf"), check_existing=True)
    start = body.index("Reborn")
    for i, f in enumerate(curve.body_format):
        if i >= start:
            f.material_index = 1
            f.use_bold = body[i - 1] == " "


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
        shader.inputs["Base Color"].default_value = (.06, .055, .36, 1) if name.startswith("Brushed") else (.03, .028, .2, 1)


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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=int, default=96)
    parser.add_argument("--only", default="layout,led,glass,volume,wheel,chassis,down")
    args = parser.parse_args()
    parts = args.only.split(",")
    prepare(args.samples)
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "design/interface_studio.blend"), copy=True, compress=True)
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
