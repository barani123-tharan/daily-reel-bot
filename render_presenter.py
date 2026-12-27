"""Original procedural 3D cat presenter, rendered by Blender without paid APIs.

Speech motion is an audio-energy approximation, not phoneme-accurate lip-sync.
Invoke with blender -b -t 4 -P render_presenter.py -- narration.wav output.mp4.
"""
import array
import json
import math
import statistics
import sys
import wave
from pathlib import Path

import bpy
from mathutils import Vector

FPS = 12

def envelope(path):
    with wave.open(str(path), "rb") as audio:
        rate, channels, width = audio.getframerate(), audio.getnchannels(), audio.getsampwidth()
        if width != 2:
            raise ValueError("Presenter requires a 16-bit PCM WAV")
        samples = array.array("h", audio.readframes(audio.getnframes()))
    if sys.byteorder != "little":
        samples.byteswap()
    total = len(samples) // channels
    count = max(1, math.ceil(total / rate * FPS))
    energy = []
    for i in range(count):
        a = int(i * rate / FPS) * channels
        b = min(len(samples), int((i + 1) * rate / FPS) * channels)
        block = samples[a:b]
        energy.append(math.sqrt(sum(v*v for v in block) / max(1, len(block))))
    p = sorted(energy)[min(len(energy)-1, int(len(energy)*.92))]
    return [min(1., max(0., (e / max(p, 1) - .055) / .85)) for e in energy]

def mat(name, color):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1)
    return m

def ellipsoid(name, loc, scale, material, parent=None):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.scale = scale
    ob.data.materials.append(material)
    for polygon in ob.data.polygons:
        polygon.use_smooth = True
    if parent:
        ob.parent = parent
    return ob

def ear(name, loc, scale, material, parent):
    bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=1, radius2=0, depth=2, location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.scale = scale
    ob.data.materials.append(material)
    ob.parent = parent
    bevel = ob.modifiers.new("rounded ear", "BEVEL")
    bevel.width = .07
    bevel.segments = 3
    for polygon in ob.data.polygons:
        polygon.use_smooth = True
    return ob

def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()

# Rhubarb A-H/X cue mapping: width, height, tongue, teeth.
VISEMES = {
    "A": (.12,.012,0,0), "B": (.18,.035,0,1),
    "C": (.15,.075,0,0), "D": (.17,.135,1,0),
    "E": (.10,.085,0,0), "F": (.065,.055,0,0),
    "G": (.15,.035,0,1), "H": (.14,.075,1,0),
    "X": (.12,.012,0,0),
}

def main(audio, output, cue_path=None):
    global FPS
    cues = None
    if cue_path:
        cues = json.loads(Path(cue_path).read_text(encoding="utf-8"))["mouthCues"]
        if not cues:
            raise ValueError("No phonetic mouth cues")
        FPS = 24
    levels = envelope(audio)
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = scene.render.resolution_y = 320
    scene.render.resolution_percentage = 100
    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = len(levels)
    shade = scene.display.shading
    shade.light = "STUDIO"
    shade.color_type = "MATERIAL"
    shade.background_type = "WORLD"
    shade.show_shadows = True
    shade.show_cavity = True
    shade.cavity_type = "BOTH"
    shade.show_specular_highlight = True
    scene.world.color = (.055, .07, .105)
    fur = mat("warm amber fur", (.82,.49,.25))
    light = mat("cream muzzle", (.99,.78,.53))
    inner = mat("inner ear", (.78,.34,.28))
    dark = mat("espresso", (.09,.04,.035))
    white = mat("eye white", (.97,.97,.92))
    iris = mat("jade", (.10,.42,.32))
    hoodie = mat("teal hoodie", (.07,.24,.25))
    trim = mat("hood trim", (.12,.38,.39))
    mouthmat = mat("mouth cavity", (.19,.025,.03))
    tongue = mat("tongue", (.79,.24,.37))
    ellipsoid("hoodie body", (0,0,.72), (.75,.40,.75), hoodie)
    ellipsoid("hood collar", (0,-.06,1.26), (.57,.42,.24), trim)
    ellipsoid("left drawstring", (-.18,-.38,.93), (.025,.025,.24), light)
    ellipsoid("right drawstring", (.18,-.38,.93), (.025,.025,.24), light)
    arms = []
    for sign in (-1,1):
        arm = ellipsoid("sleeve", (sign*.7,0,.91), (.27,.26,.58), hoodie)
        arm.rotation_euler.y = sign * -.34
        hand = ellipsoid("paw", (sign*.86,-.12,.50), (.24,.22,.28), fur)
        arms.append((sign, arm, hand))
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0,0,1.75))
    head = bpy.context.object
    # All coordinates below are local to the animated head pivot.
    ellipsoid("head", (0,0,0), (.76,.58,.68), fur, head)
    for sign in (-1,1):
        e = ear("ear", (sign*.48,.01,.53), (.30,.23,.43), fur, head)
        e.rotation_euler.y = sign*.18
        p = ear("ear lining", (sign*.48,-.19,.56), (.18,.06,.28), inner, head)
        p.rotation_euler.y = sign*.18
    lids = []
    for sign in (-1,1):
        x = sign*.30
        ellipsoid("eye socket", (x,-.49,.12), (.23,.12,.26), dark, head)
        eye = ellipsoid("eye", (x,-.565,.12), (.198,.09,.215), white, head)
        pupil = ellipsoid("iris", (x,-.64,.12), (.101,.035,.13), iris, head)
        highlight = ellipsoid("pupil", (x,-.667,.12), (.058,.022,.092), dark, head)
        glint = ellipsoid("glint", (x-.023,-.688,.16), (.021,.012,.026), white, head)
        lid = ellipsoid("eyelid", (x,-.69,.12), (.20,.025,.025), fur, head)
        lids.append((eye,pupil,highlight,glint,lid))
        ellipsoid("muzzle", (sign*.18,-.49,-.12), (.29,.21,.21), light, head)
        eyebrow = ellipsoid("brow", (x,-.48,.41), (.18,.055,.040), dark, head)
        eyebrow.rotation_euler.y = sign*.12
    ellipsoid("nose", (0,-.707,-.076), (.10,.055,.067), dark, head)
    mouth = ellipsoid("mouth", (0,-.635,-.26), (.135,.045,.035), mouthmat, head)
    tng = ellipsoid("tongue", (0,-.674,-.285), (.072,.016,.015), tongue, head)
    tooth = ellipsoid("upper teeth", (0,-.682,-.24), (.10,.012,.001), white, head)
    bpy.ops.object.camera_add(location=(0,-7,2.15))
    camera = bpy.context.object
    aim(camera, (0,0,1.35))
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 3.15
    scene.camera = camera
    cue_idx = 0
    last_w, last_h = .135, .028
    for i, value in enumerate(levels):
        frame = i+1
        sec = i/FPS
        pulse = value*.75 + (levels[i-1] if i else 0)*.25
        head.rotation_euler = (.075*math.sin(sec*2.6)+pulse*.035, .09*math.sin(sec*1.24), .045*math.sin(sec*1.9))
        head.location.z = 1.75 + .022*math.sin(sec*2.4)
        head.keyframe_insert(data_path="rotation_euler", frame=frame)
        head.keyframe_insert(data_path="location", frame=frame)
        if cues:
            at = (i+.5)/FPS
            while cue_idx+1 < len(cues) and at >= cues[cue_idx]["end"]:
                cue_idx += 1
            cue = cues[cue_idx]
            shape = cue["value"] if cue["start"] <= at < cue["end"] else "X"
            w,h,tongue_on,teeth_on = VISEMES[shape]
            # A/X must close promptly; otherwise blend a small amount for coarticulation.
            if shape not in ("A","X"):
                w,h = w*.84+last_w*.16, h*.84+last_h*.16
            last_w,last_h = w,h
            mouth.scale = (w,.048,h)
            tng.scale = (.073,.017,.035 if tongue_on else .001)
            tng.location.z = -.27-.045*tongue_on
            tooth.scale = (.10,.012,.016 if teeth_on else .001)
            tooth.location.y = -.685 if teeth_on else -.59
        else:
            mouth.scale = (.135+.032*pulse,.048,.028+.12*pulse)
            tng.scale = (.073,.017,.006+.034*pulse)
            tng.location.z = -.27-.045*pulse
            tooth.location.y = -.59
        tooth.keyframe_insert(data_path="scale", frame=frame)
        tooth.keyframe_insert(data_path="location", frame=frame)
        mouth.keyframe_insert(data_path="scale", frame=frame)
        tng.keyframe_insert(data_path="scale", frame=frame)
        tng.keyframe_insert(data_path="location", frame=frame)
        blink_phase = sec % 3.8
        open_eye = max(.08, 1 - max(0, 1-abs(blink_phase-2.6)/.115))
        for eye,pupil,highlight,glint,lid in lids:
            for ob, base in ((eye,.215),(pupil,.13),(highlight,.092),(glint,.026)):
                ob.scale.z = base*open_eye
                ob.keyframe_insert(data_path="scale", frame=frame)
            lid.scale.z = .001+.19*(1-open_eye)
            lid.location.z = .12+.20*open_eye
            lid.keyframe_insert(data_path="location", frame=frame)
            lid.keyframe_insert(data_path="scale", frame=frame)
        for sign,arm,hand in arms:
            sway = math.sin(sec*2.05+sign)*(.10+.10*pulse)
            arm.rotation_euler.y = sign*(-.34+sway)
            hand.location.x = sign*(.86-.16*sway)
            hand.location.z = .50+.13*sway
            arm.keyframe_insert(data_path="rotation_euler", frame=frame)
            hand.keyframe_insert(data_path="location", frame=frame)
    # Blender 5 removed FFMPEG from image_settings.file_format.
    # PNG frames + system FFmpeg works across Blender 3.x/4.x/5.x.
    import subprocess
    import tempfile
    target = Path(output).resolve()
    with tempfile.TemporaryDirectory(prefix="blender-frames-", dir=target.parent) as raw:
        scene.render.image_settings.file_format = "PNG"
        scene.render.filepath = str(Path(raw) / "frame_")
        bpy.ops.render.render(animation=True)
        subprocess.run([
            "ffmpeg", "-v", "error", "-y", "-framerate", str(FPS),
            "-start_number", "1", "-i", str(Path(raw) / "frame_%04d.png"),
            "-frames:v", str(len(levels)), "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-crf", "20", "-movflags", "+faststart", str(target)
        ], check=True)

if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--")+1:]
    if len(args) not in (2, 3):
        raise SystemExit("Expected narration.wav output.mp4 [cues.json]")
    main(*args)

