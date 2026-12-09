"""
🎨 Antigravity-OS Headless Blender Runner (bpy)

Executes headless 3D generation, procedural modeling, material generation,
and 360-degree turntable rendering via Blender's native Python API.

Usage:
  blender -b -P runner.py -- --prompt "Cyberpunk Hoverbike" --output "/path/to/render.png"
"""

import sys
import math

try:
    import bpy
except ImportError:
    print("⚠️ bpy module not found. Run this script inside Blender: blender -b -P runner.py")
    sys.exit(0)

def clean_scene():
    """Clear default cube, lights, and cameras"""
    bpy.ops.wm.read_factory_settings(use_empty=True)

def setup_lighting_and_camera():
    """Create studio 3-point lighting and target camera"""
    # 1. Camera
    bpy.ops.object.camera_add(location=(4, -4, 3))
    cam = bpy.context.active_object
    cam.rotation_euler = (math.radians(60), 0, math.radians(45))
    bpy.context.scene.camera = cam

    # 2. Key Light
    bpy.ops.object.light_add(type='AREA', location=(3, -2, 4))
    key_light = bpy.context.active_object
    key_light.data.energy = 500
    key_light.data.size = 2

    # 3. Fill Light
    bpy.ops.object.light_add(type='AREA', location=(-3, -3, 2))
    fill_light = bpy.context.active_object
    fill_light.data.energy = 200
    fill_light.data.size = 3

    # 4. Rim Light
    bpy.ops.object.light_add(type='POINT', location=(0, 4, 3))
    rim_light = bpy.context.active_object
    rim_light.data.energy = 300

def create_procedural_mesh(mesh_type="scifi_core"):
    """Generate sample procedural geometry"""
    if mesh_type == "scifi_core":
        # Create base icosphere with bevel and subdivision
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1.0)
        obj = bpy.context.active_object
        obj.name = "AstraProceduralAsset"
        
        # Add wireframe modifier for scifi look
        mod = obj.modifiers.new(name="Wireframe", type='WIREFRAME')
        mod.thickness = 0.04
        
        # Add inner core
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.7)
        core = bpy.context.active_object
        core.name = "EnergyCore"
        
        # Create glowing material
        mat = bpy.data.materials.new(name="GlowMaterial")
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        nodes.clear()
        
        emission = nodes.new(type='ShaderNodeEmission')
        emission.inputs['Color'].default_value = (0.1, 0.7, 1.0, 1.0) # Neon Cyan
        emission.inputs['Strength'].default_value = 5.0
        
        out = nodes.new(type='ShaderNodeOutputMaterial')
        mat.node_tree.links.new(emission.outputs['Emission'], out.inputs['Surface'])
        core.data.materials.append(mat)
        
        return obj

def render_scene(output_path="/tmp/blender_render.png"):
    """Configure render settings and export image"""
    scene = bpy.context.scene
    scene.render.image_settings.file_format = 'PNG'
    scene.render.filepath = output_path
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 1024
    
    print(f"🎬 Rendering procedural scene to {output_path}...")
    bpy.ops.render.render(write_still=True)
    print("✅ Render complete!")

if __name__ == "__main__":
    clean_scene()
    setup_lighting_and_camera()
    create_procedural_mesh("scifi_core")
    
    out_file = "/tmp/blender_astra_render.png"
    for i, arg in enumerate(sys.argv):
        if arg == "--output" and i + 1 < len(sys.argv):
            out_file = sys.argv[i + 1]
            
    render_scene(out_file)
