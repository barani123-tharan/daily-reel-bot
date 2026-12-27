"""Original physical 3D server-room visual for coding explainers; Blender CLI."""
import bpy, math, os
from mathutils import Vector
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
scene=bpy.context.scene
scene.render.engine='CYCLES'
scene.cycles.samples=16
scene.cycles.use_denoising=False
scene.render.resolution_x=540
scene.render.resolution_y=960
scene.render.resolution_percentage=100
scene.render.fps=12
scene.frame_start=1
scene.frame_end=int(os.getenv("BLENDER_FRAMES","18"))
scene.world.color=(0.025,0.025,0.025)
def mat(name,color,metal=0,rough=.35,emission=0):
    m=bpy.data.materials.new(name);m.use_nodes=True
    p=m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value=(*color,1)
    p.inputs["Metallic"].default_value=metal
    p.inputs["Roughness"].default_value=rough
    p.inputs["Emission Color"].default_value=(*color,1)
    p.inputs["Emission Strength"].default_value=emission
    return m
steel=mat("Anodized black aluminum",(.045,.064,.085),.8,.28)
silver=mat("Brushed steel",(.28,.34,.4),.86,.27)
floor=mat("Charcoal studio floor",(.025,.03,.04),.3,.42)
cyan=mat("Cyan status LEDs",(.015,.6,1),.25,.25,4)
amber=mat("Amber diagnostics", (1,.22,.025),.2,.32,3)
def cube(name,loc,scale,m,bevel=.04):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    ob=bpy.context.object;ob.name=name;ob.dimensions=scale
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    ob.data.materials.append(m)
    if bevel:
        mod=ob.modifiers.new("Rounded machined edges","BEVEL");mod.width=bevel;mod.segments=3
        ob.modifiers.new("Weighted normals","WEIGHTED_NORMAL")
    return ob
cube("Studio ground",(0,0,-.15),(20,20,.25),floor)
for x in [-1.25,1.25]:
    cube("Server rack",(x,.5,1.45),(1.8,1.6,2.9),steel,.09)
    for i in range(6):
        z=.35+i*.42
        cube("Front panel",(x,-.33,z),(1.68,.13,.32),silver)
        for j in range(5):
            cube("Vent",(x-.55+j*.21,-.415,z),(0.105,.025,.06),steel,.01)
        cube("Status LED",(x+.66,-.421,z),(.09,.035,.07),cyan if i%3 else amber,.015)
for i in range(6):
    ob=cube("Data packet",(0,-1.1,.3+i*.35),(.21,.21,.21),cyan,.035)
    ob.rotation_euler=(.2,.4,.2)
    ob.keyframe_insert(data_path="location",frame=1)
    ob.location.z+=.65
    ob.keyframe_insert(data_path="location",frame=scene.frame_end)
def aim(ob,pt): ob.rotation_euler=(Vector(pt)-ob.location).to_track_quat('-Z','Y').to_euler()
def light(name,loc,color,power,size):
    bpy.ops.object.light_add(type="AREA",location=loc);o=bpy.context.object;o.name=name
    o.data.energy=power;o.data.color=color;o.data.shape='DISK';o.data.size=size;aim(o,(0,0,1.3))
light("Cool softbox",(-4,-4,6),(.4,.72,1),1050,5)
light("Warm rim",(4,2,4),(1,.36,.13),1450,3)
light("Fill",(0,-5,3),(.85,.96,1),450,4)
bpy.ops.object.camera_add(location=(4,-7,4.5))
cam=bpy.context.object;scene.camera=cam;cam.data.lens=42
aim(cam,(0,0,2.1));cam.keyframe_insert(data_path="location",frame=1);cam.keyframe_insert(data_path="rotation_euler",frame=1)
cam.location=(3,-7.5,4.1);aim(cam,(0,0,2.1));cam.keyframe_insert(data_path="location",frame=scene.frame_end);cam.keyframe_insert(data_path="rotation_euler",frame=scene.frame_end)
scene.render.image_settings.file_format='PNG'
os.makedirs("3d_frames",exist_ok=True)
scene.render.filepath=os.path.abspath("3d_frames/frame_")
bpy.ops.render.render(animation=True)
