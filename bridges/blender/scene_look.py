"""Build editable Cycles surface, world and compositor nodes from validated values."""
from collections import defaultdict
from math import radians

import bpy


class Graph:
    def __init__(self, tree):
        self.tree = tree
        tree.nodes.clear()

    def node(self, kind, **inputs):
        node = self.tree.nodes.new(kind)
        for key, value in inputs.items():
            self.set(node.inputs[key.replace("_", " ")], value)
        return node

    def set(self, socket, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        elif value is not None:
            socket.default_value = value

    def mix(self, a, b, mode, factor=1):
        n = self.node("ShaderNodeMixRGB", Color1=a, Color2=b, Factor=factor)
        n.blend_type = mode.upper()
        return n.outputs[0]

    def math(self, operation, a, b, clamp=False):
        node = self.node("ShaderNodeMath")
        node.operation, node.use_clamp = operation, clamp
        self.set(node.inputs[0], a)
        self.set(node.inputs[1], b)
        return node.outputs[0]

    def ramp(self, source, colors, positions=None, interpolation="linear"):
        n = self.node("ShaderNodeValToRGB", Factor=source)
        ramp = n.color_ramp
        ramp.interpolation = {"smooth": "EASE", "constant": "CONSTANT", "linear": "LINEAR"}[interpolation]
        positions = positions or [i / (len(colors) - 1) for i in range(len(colors))]
        ramp.elements[0].position, ramp.elements[1].position = positions[0], positions[-1]
        for p in positions[1:-1]:
            ramp.elements.new(p)
        for stop, rgba in zip(ramp.elements, colors):
            stop.color = rgba
        return n.outputs[0]

    def arrange(self, out):
        """Leave named techniques and their inputs legible when the .blend is reopened."""
        upstream = defaultdict(list)
        for link in self.tree.links:
            upstream[link.to_node].append(link.from_node)
        levels = {}

        def visit(node, depth):
            if depth > levels.get(node, -1):
                levels[node] = depth
                for source in upstream[node]:
                    visit(source, depth + 1)

        visit(out, 0)
        rows = defaultdict(int)
        for node, depth in levels.items():
            node.location = (-depth * 310, -rows[depth] * 480)
            rows[depth] += 1


def pattern(graph, layer, rig, images):
    kind = layer["pattern"]
    if kind == "facing":
        return graph.node("ShaderNodeLayerWeight").outputs["Facing"]
    if kind == "ambient":
        return graph.node("ShaderNodeAmbientOcclusion", Distance=layer.get("distance", 0.3)).outputs["AO"]
    if kind == "random":
        return graph.node("ShaderNodeObjectInfo").outputs["Random"]
    if kind in ("image", "normal"):
        tex = graph.node("ShaderNodeTexImage")
        if kind not in images:
            image = bpy.data.images.load(rig.image_path, check_existing=True)
            if not image.size[1]:
                raise ValueError("Unable to decode the attached image")
            if kind == "normal":
                image = image.copy()
                image.colorspace_settings.name = "Non-Color"
            if not image.packed_file:
                image.pack()
            images[kind] = image
        tex.image, tex.extension = images[kind], layer.get("wrap", "extend").upper()
        return tex.outputs["Color"]
    space = layer.get("space", "object")
    if space == "world":
        coord = graph.node("ShaderNodeNewGeometry").outputs["Position"]
    else:
        coord = graph.node("ShaderNodeTexCoord").outputs["UV" if space == "uv" else space.title()]
    if layer.keys() & {"stretch", "rotation", "offset", "flow"} or kind == "gradient":
        scale = layer.get("scale", 1) if kind == "gradient" else 1
        stretch = [s * scale for s in layer.get("stretch", [1, 1, 1])]
        rotation = [radians(angle) for angle in layer.get("rotation", (0, 0, 0))]
        mapping = graph.node("ShaderNodeMapping", Vector=coord, Scale=stretch, Rotation=rotation,
                             Location=layer.get("offset"))
        if "flow" in layer:
            scene, socket = rig.scene, mapping.inputs["Location"]
            origin = layer.get("offset", (0, 0, 0))
            for frame in (1, max(2, scene.frame_end)):
                seconds = scene["crimson_elapsed_ms"] / 1000 + (frame - 1) / scene.render.fps
                socket.default_value = [x + speed * seconds for x, speed in zip(origin, layer["flow"])]
                socket.keyframe_insert(data_path="default_value", frame=frame)
        coord = mapping.outputs[0]
    if kind == "gradient":
        return graph.node("ShaderNodeTexGradient", Vector=coord).outputs["Factor"]
    details = {"Vector": coord, "Scale": layer.get("scale", 5), "Detail": layer.get("detail", 3)}
    if kind == "cells":
        return graph.node("ShaderNodeTexVoronoi", **details).outputs["Distance"]
    details["Distortion"] = layer.get("distortion", 0)
    if kind == "noise":
        return graph.node("ShaderNodeTexNoise", **details).outputs["Factor"]
    wave = graph.node("ShaderNodeTexWave", **details)
    if kind == "rings":
        wave.wave_type, wave.rings_direction = "RINGS", "Z"
    return wave.outputs["Factor"]


def surface(spec, rig, images):
    rgba = rig.rgba
    material = bpy.data.materials.new(spec["id"])
    g = Graph(material.node_tree)
    color, normal, roughness = rgba(spec.get("color", "#808080")), None, spec.get("roughness", 0.45)
    metallic = spec.get("metallic")
    material.diffuse_color = color
    strength = spec.get("strength", spec.get("emission", 1 if spec.get("shader") == "unlit" else 0))
    if any("color" in k for k in spec.get("keys", [])):
        pigment = g.node("ShaderNodeRGB")
        pigment.name = "Pigment"
        color = pigment.outputs[0]
    if any("strength" in k for k in spec.get("keys", [])):
        emission = g.node("ShaderNodeValue")
        emission.name = "Glow"
        strength = emission.outputs[0]
    for layer in spec.get("layers", []):
        mask = pattern(g, layer, rig, images)
        if layer["pattern"] == "normal":
            normal = g.node("ShaderNodeNormalMap", Color=mask, Strength=layer.get("strength", 1)).outputs[0]
            continue
        if "range" in layer:
            low, high = layer["range"]
            mask = g.node("ShaderNodeMapRange", Value=mask, From_Min=low, From_Max=high).outputs[0]
        if "colors" in layer or layer["pattern"] == "image":
            tint = mask
            if "colors" in layer:
                tint = g.ramp(mask, [rgba(x) for x in layer["colors"]], layer.get("stops"),
                              layer.get("interpolation", "linear"))
            color = g.mix(color, tint, layer.get("blend", "mix"), layer.get("amount", 1))
        if "roughness" in layer:
            lo, hi = layer["roughness"]
            roughness = g.node("ShaderNodeMapRange", Value=mask, To_Min=lo, To_Max=hi).outputs[0]
        if "metallic" in layer:
            lo, hi = layer["metallic"]
            metallic = g.node("ShaderNodeMapRange", Value=mask, To_Min=lo, To_Max=hi).outputs[0]
        if layer.get("bump"):
            bump = g.node("ShaderNodeBump", Height=mask, Strength=1, Distance=abs(layer["bump"]), Normal=normal)
            bump.invert = layer["bump"] < 0
            normal = bump.outputs[0]

    shader = spec.get("shader", "principled")
    if shader == "unlit":
        bsdf = g.node("ShaderNodeEmission", Color=color, Strength=strength)
    elif shader == "toon":
        bsdf = g.node("ShaderNodeBsdfToon", Color=color, Normal=normal, Size=spec.get("toon_size", 0.5),
                      Smooth=spec.get("toon_smooth", 0.03))
    elif shader == "diffuse":
        bsdf = g.node("ShaderNodeBsdfDiffuse", Color=color, Normal=normal, Roughness=roughness)
    else:
        bsdf = g.node("ShaderNodeBsdfPrincipled", Base_Color=color, Normal=normal, Roughness=roughness,
                      Metallic=metallic, Transmission_Weight=spec.get("transmission"),
                      IOR=spec.get("ior"), Alpha=spec.get("alpha"), Anisotropic=spec.get("anisotropy"),
                      Coat_Weight=spec.get("coat"), Sheen_Weight=spec.get("sheen"),
                      Subsurface_Weight=spec.get("subsurface"), Subsurface_Scale=spec.get("subsurface_scale"),
                      Emission_Strength=strength,
                      Emission_Color=rgba(spec["emission_color"]) if "emission_color" in spec else color)
    if spec.get("translucency"):
        transmit = g.node("ShaderNodeBsdfTranslucent", Color=color, Normal=normal)
        blend = g.node("ShaderNodeMixShader")
        g.set(blend.inputs[0], spec["translucency"])
        g.set(blend.inputs[1], bsdf.outputs[0])
        g.set(blend.inputs[2], transmit.outputs[0])
        bsdf = blend
    g.arrange(g.node("ShaderNodeOutputMaterial", Surface=bsdf.outputs[0]))
    return material


def atmosphere(rig, spec):
    world = rig.scene.world = bpy.data.worlds.new("Environment")
    graph = Graph(world.node_tree)
    color = rig.rgba(spec.get("color", "#000000"))
    if "sky" in spec:
        sky = spec["sky"]
        sun = graph.node("ShaderNodeTexSky")
        sun.sun_elevation, sun.sun_rotation = radians(sky["elevation"]), radians(sky["rotation"])
        sun.sun_intensity = sky.get("intensity", 1)
        color = sun.outputs["Color"]
    light = graph.node("ShaderNodeBackground", Color=color, Strength=spec.get("strength", 1))
    graph.arrange(graph.node("ShaderNodeOutputWorld", Surface=light.outputs[0]))
    if "fog" in spec:
        fog = spec["fog"]
        mat = bpy.data.materials.new("Atmosphere")
        graph = Graph(mat.node_tree)
        scatter = graph.node("ShaderNodeVolumeScatter", Color=rig.rgba(fog.get("color", "#eeeeee")),
                             Density=fog["density"], Anisotropy=fog.get("anisotropy", 0))
        graph.arrange(graph.node("ShaderNodeOutputMaterial", Volume=scatter.outputs[0]))
        bpy.ops.mesh.primitive_cube_add(size=1)
        box = bpy.context.object
        box.name, box.display_type = "Atmosphere bounds", "WIRE"
        box.location, box.scale = fog.get("position", (0, 0, 0)), fog.get("size", (60, 60, 40))
        box.data.materials.append(mat)


def finish(rig, spec):
    s = rig.scene
    s.view_settings.view_transform = {"agx": "AgX", "standard": "Standard", "filmic": "Filmic",
                                      "neutral": "Khronos PBR Neutral"}[spec.get("tone", "agx")]
    s.view_settings.exposure = spec.get("exposure", 0)
    if spec.get("shutter"):
        s.render.use_motion_blur, s.render.motion_blur_shutter = True, spec["shutter"] / 360

    if not spec.keys() & {"contrast", "saturation", "gain", "bloom", "ink", "palette", "distortion",
                          "dispersion", "grain", "paint"}:
        return
    tree = bpy.data.node_groups.new("Finish", "CompositorNodeTree")
    s.compositing_node_group = tree
    tree.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    g = Graph(tree)
    image = g.node("CompositorNodeRLayers").outputs["Image"]
    if spec.get("bloom"):
        image = g.node("CompositorNodeGlare", Image=image, Type="Bloom", Strength=spec["bloom"],
                       Threshold=spec.get("threshold", 1.25)).outputs[0]
    if "gain" in spec:
        image = g.mix(image, (*spec["gain"], 1), "multiply")
    if spec.get("contrast"):
        # Grade the slope in stops around an 18% grey pivot. Blender's linear
        # brightness/contrast offset cuts whole ranges of dark detail to black.
        luminance = g.node("CompositorNodeRGBToBW", Image=image).outputs[0]
        ratio = g.math("DIVIDE", g.math("MAXIMUM", luminance, 1e-5), 0.18)
        image = g.mix(image, g.math("POWER", ratio, 2 ** spec["contrast"] - 1), "multiply")
    if "saturation" in spec:
        image = g.node("CompositorNodeHueSat", Image=image, Saturation=spec["saturation"]).outputs[0]
    if spec.get("paint"):
        image = g.node("CompositorNodeKuwahara", Image=image, Size=spec["paint"]).outputs[0]
    if "palette" in spec or spec.get("ink"):
        gray = g.node("CompositorNodeRGBToBW", Image=image).outputs[0]
        gamma = g.math("POWER", g.math("MAXIMUM", gray, 0), 1 / 2.2)
        if "palette" in spec:
            colors = [rig.rgba(c) for c in spec["palette"]]
            image = g.ramp(gamma, colors, [i / len(colors) for i in range(len(colors))], "constant")
        if spec.get("ink"):
            edges = g.node("CompositorNodeFilter", Image=gamma, Type="Sobel").outputs[0]
            image = g.mix(image, g.math("SUBTRACT", 1, edges, clamp=True), "multiply", spec["ink"])
    if spec.get("distortion") or spec.get("dispersion"):
        image = g.node("CompositorNodeLensdist", Image=image, Distortion=spec.get("distortion", 0),
                       Dispersion=spec.get("dispersion", 0), Fit=True).outputs[0]
    if spec.get("grain"):
        xy = g.node("CompositorNodeImageCoordinates", Image=image).outputs["Pixel"]
        time = g.node("CompositorNodeSceneTime").outputs["Frame"]
        noise = g.node("ShaderNodeTexNoise", Vector=xy, Scale=0.78, Detail=1)
        noise.noise_dimensions = "4D"
        g.set(noise.inputs["W"], time)
        image = g.mix(image, noise.outputs["Factor"], "overlay", spec["grain"])
    g.arrange(g.node("NodeGroupOutput", Image=image))
