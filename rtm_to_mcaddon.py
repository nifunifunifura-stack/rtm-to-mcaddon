#!/usr/bin/env python3
"""
Complete RTM to Minecraft Bedrock mcaddon Conversion Pipeline
Converts RTM train packs to MTC-standard mcaddon packages

Fully self-contained: MQO parsing, geometry export, MTC resource pack generation,
behavior pack generation, and mcaddon packaging.
"""
import json
import os
import sys
import zipfile
import shutil
import uuid
import tempfile
import math
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple

# =============================================================================
# MQO Parser (from mqo_to_bedrock.py - fully working version)
# =============================================================================

class MQOParser:
    """Parse Metasequoia MQO files."""

    def __init__(self):
        self.materials: List[Dict] = []
        self.objects: List[Dict] = []

    def parse(self, filepath: str) -> Dict[str, Any]:
        """Parse MQO file and return structured data."""
        with open(filepath, 'r', encoding='shift_jis', errors='replace') as f:
            content = f.read()

        self._parse_materials(content)
        self._parse_objects(content)

        return {
            'materials': self.materials,
            'objects': self.objects
        }

    def _parse_materials(self, content: str) -> None:
        """Parse Material block."""
        import re
        mat_match = re.search(r'Material\s+(\d+)\s*\{([^}]+)\}', content, re.DOTALL)
        if not mat_match:
            return

        count = int(mat_match.group(1))
        mat_content = mat_match.group(2)

        for line in mat_content.strip().split('\n'):
            line = line.strip().strip('"')
            if not line:
                continue

            mat = {
                'name': '',
                'color': [1.0, 1.0, 1.0, 1.0],
                'texture': None,
                'shader': 0
            }

            # Parse name (first token before space)
            parts = line.split(' ', 1)
            if parts:
                mat['name'] = parts[0].strip('"')

            # Parse col(r g b a) - space separated
            col_match = re.search(r'col\(([^)]+)\)', line)
            if col_match:
                vals = col_match.group(1).split()
                if len(vals) >= 4:
                    mat['color'] = [float(v) for v in vals[:4]]
                elif len(vals) == 3:
                    mat['color'] = [float(v) for v in vals] + [1.0]
                elif len(vals) == 1:
                    # Grayscale
                    v = float(vals[0])
                    mat['color'] = [v, v, v, 1.0]

            # tex("path")
            tex_match = re.search(r'tex\("([^"]+)"\)', line)
            if tex_match:
                mat['texture'] = tex_match.group(1)

            # Parse shader
            shader_match = re.search(r'shader\((\d+)\)', line)
            if shader_match:
                mat['shader'] = int(shader_match.group(1))

            self.materials.append(mat)

    def _parse_objects(self, content: str) -> None:
        """Parse Object blocks with proper brace matching."""
        import re
        # Find Object blocks by matching braces
        obj_matches = list(re.finditer(r'Object\s+"([^"]+)"\s*{', content))

        for match in obj_matches:
            obj_name = match.group(1)
            start_pos = match.end() - 1  # Position of opening brace

            # Find matching closing brace
            brace_count = 1
            i = start_pos + 1
            while i < len(content) and brace_count > 0:
                if content[i] == '{':
                    brace_count += 1
                elif content[i] == '}':
                    brace_count -= 1
                i += 1

            obj_content = content[start_pos + 1:i - 1]

            obj = {
                'name': obj_name,
                'visible': True,
                'shading': 0,
                'facet': 59.5,
                'vertices': [],
                'faces': [],
                'uvs': []
            }

            # Parse object content - handle multiline vertex/face blocks
            lines = obj_content.strip().split('\n')
            i = 0
            while i < len(lines):
                line = lines[i].strip()
                if not line:
                    i += 1
                    continue

                if line.startswith('visible'):
                    # visible can be bitmask (e.g., 15 = visible in all views)
                    val = int(line.split()[1])
                    obj['visible'] = val != 0
                elif line.startswith('shading'):
                    obj['shading'] = int(line.split()[1])
                elif line.startswith('facet'):
                    obj['facet'] = float(line.split()[1])
                elif line.startswith('vertex'):
                    i = self._parse_vertex_block(lines, i, obj)
                    continue
                elif line.startswith('face'):
                    i = self._parse_face_block(lines, i, obj)
                    continue

                i += 1

            self.objects.append(obj)

    def _parse_vertex_block(self, lines: List[str], start_idx: int, obj: Dict) -> int:
        """Parse vertex block starting at start_idx. Returns next line index."""
        # Line format: "vertex N {"
        import re
        line = lines[start_idx].strip()
        match = re.search(r'vertex\s+(\d+)\s*{?', line)
        if not match:
            return start_idx + 1

        expected_count = int(match.group(1))
        i = start_idx + 1

        # Check if opening brace is on same line
        if '{' not in line:
            # Find opening brace
            while i < len(lines) and '{' not in lines[i]:
                i += 1
            if i >= len(lines):
                return start_idx + 1
            i += 1

        # Parse vertices until closing brace
        count = 0
        while i < len(lines) and count < expected_count:
            line = lines[i].strip()
            if line == '}':
                break
            if not line:
                i += 1
                continue

            # Each line has 3 coordinates
            coords = line.split()
            for j in range(0, len(coords), 3):
                if j + 2 < len(coords) and count < expected_count:
                    try:
                        x = float(coords[j])
                        y = float(coords[j + 1])
                        z = float(coords[j + 2])
                        obj['vertices'].append([x, y, z])
                        count += 1
                    except ValueError:
                        pass
            i += 1

        return i

    def _parse_face_block(self, lines: List[str], start_idx: int, obj: Dict) -> int:
        """Parse face block starting at start_idx. Returns next line index."""
        import re
        line = lines[start_idx].strip()
        match = re.search(r'face\s+(\d+)\s*{?', line)
        if not match:
            return start_idx + 1

        expected_count = int(match.group(1))
        i = start_idx + 1

        # Check if opening brace is on same line
        if '{' not in line:
            while i < len(lines) and '{' not in lines[i]:
                i += 1
            if i >= len(lines):
                return start_idx + 1
            i += 1

        # Parse faces until closing brace
        count = 0
        while i < len(lines) and count < expected_count:
            line = lines[i].strip()
            if line == '}':
                break
            if not line:
                i += 1
                continue

            # Format: N V(...) M(...) UV(...)
            face = {
                'vertices': [],
                'material': 0,
                'uvs': []
            }

            # Parse V(indices)
            v_match = re.search(r'V\(([^)]+)\)', line)
            if v_match:
                face['vertices'] = [int(x) for x in v_match.group(1).split()]

            # Parse M(material_index)
            m_match = re.search(r'M\(([^)]+)\)', line)
            if m_match:
                face['material'] = int(m_match.group(1))

            # Parse UV(u v ...)
            uv_match = re.search(r'UV\(([^)]+)\)', line)
            if uv_match:
                uv_vals = uv_match.group(1).split()
                for j in range(0, len(uv_vals), 2):
                    if j + 1 < len(uv_vals):
                        face['uvs'].append([
                            float(uv_vals[j]),
                            float(uv_vals[j + 1])
                        ])

            if face['vertices']:
                obj['faces'].append(face)
                count += 1

            i += 1

        return i


# =============================================================================
# Texture Resolution
# =============================================================================

def resolve_texture_path(texture_path: str, mqo_dir: str, texture_base_dirs: List[str]) -> Optional[str]:
    """Resolve texture path from MQO to actual file."""
    if not texture_path:
        return None

    texture_path = texture_path.replace('\\', '/')

    # 1. Try absolute path as-is
    if os.path.exists(texture_path):
        return texture_path

    # 2. Try relative to MQO file directory
    rel_path = os.path.join(mqo_dir, texture_path)
    if os.path.exists(rel_path):
        return rel_path

    # 3. Try just the filename in texture base dirs (exact match)
    filename = os.path.basename(texture_path)
    for base_dir in texture_base_dirs:
        for root, dirs, files in os.walk(base_dir):
            if filename in files:
                return os.path.join(root, filename)

    # 4. Try case-insensitive filename match
    filename_lower = filename.lower()
    for base_dir in texture_base_dirs:
        for root, dirs, files in os.walk(base_dir):
            for f in files:
                if f.lower() == filename_lower:
                    return os.path.join(root, f)

    # 5. Fuzzy match with underscore insertion (DT61Bbogie -> DT61B_bogie)
    fuzzy_name = filename.replace('_', '')
    for base_dir in texture_base_dirs:
        for root, dirs, files in os.walk(base_dir):
            for f in files:
                if f.replace('_', '').lower() == fuzzy_name.lower():
                    return os.path.join(root, f)

    return None


# =============================================================================
# Texture Atlas Builder (for multi-texture support)
# =============================================================================

class TextureAtlasBuilder:
    """Build texture atlas from multiple texture files."""

    def __init__(self, max_size: int = 1024):
        self.max_size = max_size
        self.textures: List[Dict] = []

    def add_texture(self, path: str, name: str) -> None:
        """Add texture to atlas."""
        try:
            from PIL import Image
            img = Image.open(path)
            self.textures.append({
                'name': name,
                'path': path,
                'image': img,
                'width': img.width,
                'height': img.height
            })
        except Exception as e:
            print(f"Warning: Could not load texture {path}: {e}")

    def build(self, output_path: str) -> Dict[str, Tuple[float, float, float, float]]:
        """Build atlas and return UV mappings for each texture."""
        if not self.textures:
            return {}

        try:
            import numpy as np
        except ImportError:
            np = None

        # Simple grid packing
        n = len(self.textures)
        if np is not None:
            cols = int(np.ceil(np.sqrt(n)))
            rows = int(np.ceil(n / cols))
        else:
            cols = int(math.ceil(math.sqrt(n)))
            rows = int(math.ceil(n / cols))

        cell_w = self.max_size // cols
        cell_h = self.max_size // rows

        from PIL import Image
        atlas = Image.new('RGBA', (self.max_size, self.max_size), (0, 0, 0, 0))
        uv_map = {}

        for i, tex in enumerate(self.textures):
            col = i % cols
            row = i // cols

            # Resize texture to fit cell
            img = tex['image']
            img_resized = img.resize((cell_w, cell_h), Image.Resampling.LANCZOS)

            x = col * cell_w
            y = row * cell_h
            atlas.paste(img_resized, (x, y))

            # UV coordinates (normalized)
            u1 = x / self.max_size
            v1 = y / self.max_size
            u2 = (x + cell_w) / self.max_size
            v2 = (y + cell_h) / self.max_size

            uv_map[tex['name']] = (u1, v1, u2, v2)

        atlas.save(output_path)
        return uv_map


# =============================================================================
# Bedrock Geometry Exporter (Meshy-compatible)
# =============================================================================

class BedrockGeometryExporter:
    """Export to Bedrock geometry format (compatible with Meshy plugin)."""

    def __init__(self, mqo_data: Dict[str, Any]):
        self.mqo_data = mqo_data
        self.positions: List[List[float]] = []
        self.normals: List[List[float]] = []
        self.uvs: List[List[float]] = []
        self.polys: List[List[List[int]]] = []
        self.vertex_map: Dict[Tuple, int] = {}
        self.material_textures: Dict[int, str] = {}
        self.face_material_map: List[int] = []  # Track material per face

    def export(self, output_path: str, options: Optional[Dict] = None, texture_base_dirs: Optional[List[str]] = None) -> Dict:
        """Export to Bedrock geometry JSON and return geometry data."""
        opts = options or {}
        normalize_uvs = opts.get('normalize_uvs', True)
        skip_normals = opts.get('skip_normals', False)
        build_atlas = opts.get('build_atlas', False)
        atlas_size = opts.get('atlas_size', 1024)

        # Collect geometry first (with original UVs)
        self._collect_geometry(normalize_uvs, skip_normals)

        # Build texture atlas if requested
        atlas_uv_map = None
        atlas_path = None
        if build_atlas and texture_base_dirs:
            atlas_builder = TextureAtlasBuilder(atlas_size)
            # Add all unique material textures
            for mat_idx, tex_path in self.material_textures.items():
                resolved = resolve_texture_path(tex_path, "", texture_base_dirs)
                if resolved:
                    name = os.path.splitext(os.path.basename(resolved))[0]
                    atlas_builder.add_texture(resolved, name)

            if atlas_builder.textures:
                atlas_path = str(Path(output_path).parent / f"{Path(output_path).stem}_atlas.png")
                atlas_uv_map = atlas_builder.build(atlas_path)
                print(f"  Built texture atlas: {atlas_path} ({len(atlas_builder.textures)} textures)")

        # Remap UVs to atlas if available
        if atlas_uv_map:
            self._remap_uvs_to_atlas(atlas_uv_map)

        geometry = {
            "format_version": "1.16.0",
            "minecraft:geometry": [{
                "description": {
                    "identifier": "geometry.custom_model",
                    "texture_width": opts.get('texture_width', 64),
                    "texture_height": opts.get('texture_height', 64),
                    "visible_bounds_width": 2,
                    "visible_bounds_height": 2.5,
                    "visible_bounds_offset": [0, 0.75, 0]
                },
                "bones": [],
                "meshes": self._build_meshes(skip_normals)
            }]
        }

        # Add single texture reference (atlas or first material)
        if atlas_uv_map:
            atlas_name = os.path.splitext(os.path.basename(atlas_path))[0]
            geometry["minecraft:geometry"][0]["description"]["textures"] = {
                "default": atlas_name
            }
        elif self.material_textures:
            # Fallback: use first texture
            first_tex = list(self.material_textures.values())[0]
            tex_name = os.path.splitext(os.path.basename(first_tex))[0]
            geometry["minecraft:geometry"][0]["description"]["textures"] = {
                "default": tex_name
            }

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(geometry, f, indent=2, ensure_ascii=False)

        return geometry

    def _collect_geometry(self, normalize_uvs: bool, skip_normals: bool) -> None:
        """Collect all vertices, normals, UVs, and faces from MQO objects."""
        try:
            import numpy as np
        except ImportError:
            np = None

        for obj in self.mqo_data['objects']:
            if not obj.get('visible', True):
                continue

            obj_vertices = obj['vertices']
            obj_faces = obj['faces']

            for face in obj_faces:
                face_verts = face['vertices']
                face_uvs = face.get('uvs', [])
                mat_idx = face['material']

                if len(face_verts) < 3:
                    continue

                if mat_idx < len(self.mqo_data['materials']):
                    mat = self.mqo_data['materials'][mat_idx]
                    if mat['texture']:
                        self.material_textures[mat_idx] = mat['texture']

                # Triangulate face
                for i in range(1, len(face_verts) - 1):
                    tri_verts = [face_verts[0], face_verts[i], face_verts[i + 1]]
                    tri_uvs = []
                    if face_uvs:
                        tri_uvs = [face_uvs[0], face_uvs[i], face_uvs[i + 1]]

                    # Calculate normal
                    if np is not None:
                        v0 = np.array(obj_vertices[tri_verts[0]])
                        v1 = np.array(obj_vertices[tri_verts[1]])
                        v2 = np.array(obj_vertices[tri_verts[2]])
                        normal = np.cross(v1 - v0, v2 - v0)
                        norm_len = np.linalg.norm(normal)
                        if norm_len > 0:
                            normal = normal / norm_len
                        else:
                            normal = np.array([0.0, 1.0, 0.0])
                        if skip_normals:
                            normal = np.array([0.0, 1.0, 0.0])
                        normal = normal.tolist()
                    else:
                        # Manual cross product
                        v0 = obj_vertices[tri_verts[0]]
                        v1 = obj_vertices[tri_verts[1]]
                        v2 = obj_vertices[tri_verts[2]]
                        ux, uy, uz = v1[0]-v0[0], v1[1]-v0[1], v1[2]-v0[2]
                        vx, vy, vz = v2[0]-v0[0], v2[1]-v0[1], v2[2]-v0[2]
                        nx, ny, nz = uy*vz-uz*vy, uz*vx-ux*vz, ux*vy-uy*vx
                        nl = math.sqrt(nx*nx + ny*ny + nz*nz)
                        if nl > 0:
                            normal = [nx/nl, ny/nl, nz/nl]
                        else:
                            normal = [0.0, 1.0, 0.0]

                    # Add triangle as quad (pad with first vertex for 4th)
                    poly = []
                    for j, (vert_idx, uv) in enumerate(zip(tri_verts, tri_uvs if tri_uvs else [None]*3)):
                        pos = obj_vertices[vert_idx]

                        # MQO to Bedrock: X negation
                        bedrock_pos = [-pos[0], pos[1], pos[2]]

                        if uv and normalize_uvs:
                            bedrock_uv = [uv[0], 1.0 - uv[1]]
                        elif uv:
                            bedrock_uv = [uv[0], uv[1]]
                        else:
                            bedrock_uv = [0.0, 0.0]

                        key = (
                            round(bedrock_pos[0], 4),
                            round(bedrock_pos[1], 4),
                            round(bedrock_pos[2], 4),
                            round(normal[0], 4),
                            round(normal[1], 4),
                            round(normal[2], 4),
                            round(bedrock_uv[0], 4),
                            round(bedrock_uv[1], 4),
                        )

                        if key not in self.vertex_map:
                            idx = len(self.positions)
                            self.vertex_map[key] = idx
                            self.positions.append(bedrock_pos)
                            self.normals.append(normal)
                            self.uvs.append(bedrock_uv)

                        poly.append([idx, idx, idx])  # [pos_idx, normal_idx, uv_idx]

                    # Pad to quad by duplicating first vertex
                    poly.append(poly[0])
                    self.polys.append(poly)
                    self.face_material_map.append(mat_idx)

    def _remap_uvs_to_atlas(self, atlas_uv_map: Dict[str, Tuple[float, float, float, float]]) -> None:
        """Remap UV coordinates from per-texture space to atlas space."""
        # Create material index -> atlas UV mapping
        mat_atlas_uv = {}
        for mat_idx, tex_path in self.material_textures.items():
            tex_name = os.path.splitext(os.path.basename(tex_path))[0]
            if tex_name in atlas_uv_map:
                mat_atlas_uv[mat_idx] = atlas_uv_map[tex_name]

        # Remap each vertex's UV based on its face's material
        for i, mat_idx in enumerate(self.face_material_map):
            if mat_idx not in mat_atlas_uv:
                continue
            u1, v1, u2, v2 = mat_atlas_uv[mat_idx]
            # Each poly has 4 vertices
            base_idx = i * 4
            for j in range(4):
                if base_idx + j < len(self.uvs):
                    # Original UV in 0-1 space
                    orig_u, orig_v = self.uvs[base_idx + j]
                    # Map to atlas cell
                    new_u = u1 + orig_u * (u2 - u1)
                    new_v = v1 + orig_v * (v2 - v1)
                    self.uvs[base_idx + j] = [new_u, new_v]

    def _build_meshes(self, skip_normals: bool) -> List[Dict]:
        """Build mesh definitions."""
        if not self.polys:
            return []

        mesh = {
            "positions": self.positions,
            "normals": [] if skip_normals else self.normals,
            "uvs": self.uvs,
            "polys": self.polys
        }

        return [mesh]


# =============================================================================
# MTC Resource Pack Generator
# =============================================================================

class MTCResourcePackGenerator:
    """Generate MTC-standard resource pack from converted models."""

    def __init__(self, output_dir: Path, model_results: Dict, train_def: Dict, pack_name: str):
        self.output_dir = output_dir
        self.model_results = model_results
        self.train_def = train_def
        self.pack_name = pack_name
        self.models = []

    def generate(self):
        """Generate complete MTC resource pack."""
        self._create_structure()
        self._collect_models()
        self._generate_entities()
        self._generate_render_controllers()
        self._generate_animations()
        self._generate_animation_controllers()
        self._process_textures()
        self._generate_materials()
        self._generate_manifest()
        self._generate_texts()
        self._generate_rollsign()
        self._generate_train_number()
        print(f"  MTC resource pack generated: {self.output_dir}")

    def _create_structure(self):
        dirs = [
            "entity", "render_controllers", "animations",
            "animation_controllers", "models/entity",
            "textures/entity", "materials", "texts",
        ]
        for d in dirs:
            (self.output_dir / d).mkdir(parents=True, exist_ok=True)

    def _collect_models(self):
        """Collect model info from conversion results."""
        # Copy geo.json files to models/entity/
        models_entity = self.output_dir / "models" / "entity"
        textures_entity = self.output_dir / "textures" / "entity"
        for model_name, info in self.model_results.items():
            geo_path = Path(info["geo_path"])
            if geo_path.exists():
                geo_data = json.loads(geo_path.read_text(encoding='utf-8'))
                geo_id = f"geometry.{model_name.lower().replace('-', '_')}"
                geo_data["minecraft:geometry"][0]["description"]["identifier"] = geo_id
                out_path = models_entity / f"{model_name}.geo.json"
                with open(out_path, 'w', encoding='utf-8') as f:
                    json.dump(geo_data, f, indent=2, ensure_ascii=False)

                # Copy atlas texture if exists
                atlas_src = geo_path.parent / f"{geo_path.stem}_atlas.png"
                if atlas_src.exists():
                    atlas_dst = textures_entity / f"{model_name}_atlas.png"
                    shutil.copy2(atlas_src, atlas_dst)
                    # Update geometry texture reference to match copied name
                    geo_data["minecraft:geometry"][0]["description"]["textures"] = {
                        "default": f"{model_name}_atlas"
                    }
                    with open(out_path, 'w', encoding='utf-8') as f:
                        json.dump(geo_data, f, indent=2, ensure_ascii=False)

                self.models.append({
                    "name": model_name,
                    "geo_identifier": geo_id,
                    "materials": info.get("materials", []),
                })

        print(f"  Collected {len(self.models)} models for MTC pack")

    def _generate_entities(self):
        """Generate entity definitions for each model."""
        for model in self.models:
            name = model["name"]
            entity_id = f"mtc:{name.lower().replace('-', '_')}"
            geo_id = model["geo_identifier"]

            textures = {
                "default": f"textures/entity/{name}_atlas",
            }
            for i in range(5):
                textures[f"mtc_hlglow_k{i}"] = f"textures/entity/mtc_hlglow_s1_k{i}"
                textures[f"mtc_hlglow_h{i}"] = f"textures/entity/mtc_hlglow_s1_h{i}"

            entity = {
                "format_version": "1.10.0",
                "minecraft:client_entity": {
                    "description": {
                        "identifier": entity_id,
                        "materials": {
                            "default": "phantom",
                            "invisible": "phantom_invisible",
                            "mtc_glow": "mtc_glow_add",
                        },
                        "textures": textures,
                        "geometry": {
                            "default": geo_id,
                            "mtc_hlglow": "geometry.mtc_hlglow.s1",
                        },
                        "animations": self._get_animations(name),
                        "scripts": {
                            "animate": [
                                "mtc_tilt",
                                f"{name}_door_controller",
                                f"{name}_wiper_controller",
                                f"{name}_light_controller",
                                "mtc_hlbb",
                            ],
                            "initialize": [
                                "v.mtc_hlk = 4;",
                                "v.mtc_hlw = 0.935;",
                                "v.door_left = 0.0;",
                                "v.door_right = 0.0;",
                                "v.wiper_angle = 0.0;",
                                "v.mtc_hli = 4;",
                            ],
                            "pre_animation": [
                                "t.hd = math.abs(query.time_of_day - 0.5);",
                                "t.nf = math.clamp((t.hd - 0.225) / 0.05, 0, 1);",
                                "t.lv = ((v.mtc_hl ?? 0) > 0.5 || (query.has_property('mtc:is_tunnel') && query.property('mtc:is_tunnel'))) ? 1 : t.nf;",
                                "v.mtc_hlk = math.clamp(math.round(t.lv * (query.graphics_mode_is_any('deferred', 'raytraced') ? 0.5 : 1) * 4), 0, 4);",
                                "v.mtc_hli = v.mtc_hlk + ((v.mtc_hlc ?? 0) > 0.5 ? 5 : 0);",
                            ],
                        },
                        "render_controllers": [
                            {"controller.render.phantom": "(query.distance_from_camera < 64.0)"},
                            {"controller.render.mtc_hlglow_s1": "(query.distance_from_camera < 64.0)"},
                        ],
                        "spawn_egg": {
                            "texture": f"spawn_{name}",
                            "texture_index": 0,
                        },
                    },
                },
            }

            entity_path = self.output_dir / "entity" / f"{name}.entity.json"
            with open(entity_path, 'w', encoding='utf-8') as f:
                json.dump(entity, f, indent=2, ensure_ascii=False)

    def _get_animations(self, name: str) -> Dict[str, str]:
        return {
            "revinv": f"animation.{name}.revinv",
            "ani1": f"animation.{name}.ani1",
            "ani2": f"animation.{name}.ani2",
            "wiper": f"animation.{name}.wiper",
            "open_right": f"animation.{name}.open_right",
            "open_left": f"animation.{name}.open_left",
            "close_right": f"animation.{name}.close_right",
            "close_left": f"animation.{name}.close_left",
            "mode1": f"animation.{name}.mode1",
            "mode2": f"animation.{name}.mode2",
            "mode3": f"animation.{name}.mode3",
            "mode4": f"animation.{name}.mode4",
            "mode5": f"animation.{name}.mode5",
            "notch": f"animation.{name}.notch",
            "speed_meter": f"animation.{name}.speed_meter",
            "common_roll": "animation.tilt_common.roll",
            "common_pitch": "animation.tilt_common.pitch",
            "common_dh": "animation.tilt_common.dh",
            "common_db": "animation.tilt_common.db",
            "mtc_tilt": "controller.animation.tilt_common.tilt",
            "door_controller": f"controller.animation.{name}.door",
            "wiper_controller": f"controller.animation.{name}.wiper",
            "light_controller": f"controller.animation.{name}.light",
            "mtc_glow": "animation.mtc_hlglow.billboard_s1"
        }

    def _generate_render_controllers(self):
        """Generate render controllers."""
        phantom_rc = {
            "format_version": "1.10.0",
            "render_controllers": {
                "controller.render.phantom": {
                    "geometry": "Geometry.default",
                    "materials": [{"*": "Material.default"}],
                    "textures": ["Texture.default"]
                }
            }
        }
        with open(self.output_dir / "render_controllers" / "phantom.rc.json", 'w') as f:
            json.dump(phantom_rc, f, indent=2)

        glow_rc = {
            "format_version": "1.10.0",
            "render_controllers": {
                "controller.render.mtc_hlglow_s1": {
                    "ignore_lighting": True,
                    "geometry": "Geometry.mtc_hlglow",
                    "materials": [{"*": "Material.mtc_hlglow"}],
                    "textures": ["Array.mtc_hlk[v.mtc_hli ?? 4]"],
                    "arrays": {
                        "textures": {
                            "Array.mtc_hlk": [
                                "Texture.mtc_hlglow_k0",
                                "Texture.mtc_hlglow_k1",
                                "Texture.mtc_hlglow_k2",
                                "Texture.mtc_hlglow_k3",
                                "Texture.mtc_hlglow_k4",
                                "Texture.mtc_hlglow_h0",
                                "Texture.mtc_hlglow_h1",
                                "Texture.mtc_hlglow_h2",
                                "Texture.mtc_hlglow_h3",
                                "Texture.mtc_hlglow_h4"
                            ]
                        }
                    }
                }
            }
        }
        with open(self.output_dir / "render_controllers" / "mtc_hlglow.rc.json", 'w', encoding='utf-8') as f:
            json.dump(glow_rc, f, indent=2)

    def _generate_animations(self):
        """Generate animation files."""
        tilt_anim = {
            "format_version": "1.8.0",
            "animations": {
                "animation.tilt_common.roll": {
                    "loop": True,
                    "bones": {"mtc_body_v2": {"rotation": ["-query.roll * 0.5", 0, 0]}}
                },
                "animation.tilt_common.pitch": {
                    "loop": True,
                    "bones": {"mtc_body_v2": {"rotation": [0, 0, "query.pitch * 0.3"]}}
                },
                "animation.tilt_common.dh": {
                    "loop": True,
                    "bones": {"mtc_body_v2": {"position": [0, "query.dh * 0.1", 0]}}
                },
                "animation.tilt_common.db": {
                    "loop": True,
                    "bones": {"mtc_body_v2": {"position": [0, 0, "query.db * 0.1"]}}
                }
            }
        }
        with open(self.output_dir / "animations" / "tilt_common.animation.json", 'w') as f:
            json.dump(tilt_anim, f, indent=2)

        glow_anim = {
            "format_version": "1.8.0",
            "animations": {
                "animation.mtc_hlglow.billboard_s1": {
                    "loop": True,
                    "bones": {"mtc_hlglow": {"scale": "1.0"}}
                }
            }
        }
        with open(self.output_dir / "animations" / "mtc_hlglow.animation.json", 'w') as f:
            json.dump(glow_anim, f, indent=2)

        for model in self.models:
            self._generate_model_animations(model["name"])

    def _generate_model_animations(self, name: str):
        """Generate animations for a specific model."""
        animations = {
            "format_version": "1.8.0",
            "animations": {
                f"animation.{name}.revinv": {
                    "loop": True,
                    "bones": {"wiper": {"rotation": ["-query.anim_time * 120", 0, 0]}}
                },
                f"animation.{name}.ani1": {
                    "loop": True,
                    "bones": {"car1": {"rotation": [0, "query.anim_time * 0.5", 0]}}
                },
                f"animation.{name}.ani2": {
                    "loop": True,
                    "bones": {"car1": {"rotation": [0, "-query.anim_time * 0.3", 0]}}
                },
                f"animation.{name}.wiper": {
                    "loop": True,
                    "bones": {"wiper": {"rotation": ["math.sin(query.anim_time * 120) * 45", 0, 0]}}
                },
                f"animation.{name}.open_right": {
                    "animation_length": 1.0,
                    "bones": {"door_FR": {"position": [0, 0, "math.lerp(0, 16, query.anim_time)"]}}
                },
                f"animation.{name}.open_left": {
                    "animation_length": 1.0,
                    "bones": {"door_FL": {"position": [0, 0, "math.lerp(0, -16, query.anim_time)"]}}
                },
                f"animation.{name}.close_right": {
                    "animation_length": 1.0,
                    "bones": {"door_FR": {"position": [0, 0, "math.lerp(16, 0, query.anim_time)"]}}
                },
                f"animation.{name}.close_left": {
                    "animation_length": 1.0,
                    "bones": {"door_FL": {"position": [0, 0, "math.lerp(-16, 0, query.anim_time)"]}}
                },
                f"animation.{name}.notch": {
                    "loop": True,
                    "bones": {"notch": {"rotation": ["query.variant * 10", 0, 0]}}
                },
                f"animation.{name}.speed_meter": {
                    "loop": True,
                    "bones": {"speed_needle": {"rotation": ["query.speed * 2", 0, 0]}}
                }
            }
        }

        for i in range(1, 9):
            animations["animations"][f"animation.{name}.mode{i}"] = {
                "loop": True,
                "bones": {"car1": {"rotation": [0, f"query.variant == {i} ? 1 : 0", 0]}}
            }

        anim_path = self.output_dir / "animations" / f"{name}.animation.json"
        with open(anim_path, 'w', encoding='utf-8') as f:
            json.dump(animations, f, indent=2)

    def _generate_animation_controllers(self):
        """Generate animation controllers."""
        tilt_ctrl = {
            "format_version": "1.10.0",
            "animation_controllers": {
                "controller.animation.tilt_common.tilt": {
                    "initial_state": "default",
                    "states": {
                        "default": {
                            "animations": ["common_roll", "common_pitch", "common_dh", "common_db"]
                        }
                    }
                }
            }
        }
        with open(self.output_dir / "animation_controllers" / "tilt_common.json", 'w') as f:
            json.dump(tilt_ctrl, f, indent=2)

        for model in self.models:
            self._generate_model_controller(model["name"])

    def _generate_model_controller(self, name: str):
        """Generate animation controller for a model."""
        controller = {
            "format_version": "1.10.0",
            "animation_controllers": {
                f"controller.animation.{name}.door": {
                    "initial_state": "closed",
                    "states": {
                        "closed": {
                            "transitions": [{"open": "query.property('mtc:door_open')"}]
                        },
                        "open": {
                            "animations": ["open_left", "open_right"],
                            "transitions": [{"closed": "!query.property('mtc:door_open')"}]
                        }
                    }
                },
                f"controller.animation.{name}.wiper": {
                    "initial_state": "off",
                    "states": {
                        "off": {
                            "transitions": [{"on": "query.property('mtc:wiper')"}]
                        },
                        "on": {
                            "animations": ["wiper"],
                            "transitions": [{"off": "!query.property('mtc:wiper')"}]
                        }
                    }
                },
                f"controller.animation.{name}.light": {
                    "initial_state": "off",
                    "states": {
                        "off": {
                            "transitions": [{"on": "query.property('mtc:light')"}]
                        },
                        "on": {
                            "animations": ["mode1"],
                            "transitions": [{"off": "!query.property('mtc:light')"}]
                        }
                    }
                }
            }
        }
        ctrl_path = self.output_dir / "animation_controllers" / f"{name}_controller.json"
        with open(ctrl_path, 'w', encoding='utf-8') as f:
            json.dump(controller, f, indent=2)

    def _process_textures(self):
        """Process textures and create texture sets."""
        textures_dir = self.output_dir / "textures" / "entity"
        textures_dir.mkdir(parents=True, exist_ok=True)

        # Create texture sets for glow textures
        for i in range(5):
            for suffix in ["k", "h"]:
                tex_name = f"mtc_hlglow_s1_{suffix}{i}"
                tex_set = {
                    "format_version": "1.16.100",
                    "minecraft:texture_set": {
                        "color": tex_name,
                        "metalness_emissive_roughness": "mtc_hlglow_s1_mer"
                    }
                }
                with open(textures_dir / f"{tex_name}.texture_set.json", 'w') as f:
                    json.dump(tex_set, f, indent=2)

        # Create texture sets for models
        for model in self.models:
            name = model["name"]
            tex_set = {
                "format_version": "1.16.100",
                "minecraft:texture_set": {
                    "color": name
                }
            }
            with open(textures_dir / f"{name}.texture_set.json", 'w') as f:
                json.dump(tex_set, f, indent=2)

    def _generate_materials(self):
        """Generate materials file."""
        materials = {
            "materials": {
                "entity.material": {
                    "phantom": {
                        "vertexShader": "shaders/entity.vertex",
                        "fragmentShader": "shaders/entity.fragment",
                        "vertexFields": [
                            {"field": "Position"},
                            {"field": "Normal"},
                            {"field": "UV0"}
                        ],
                        "variants": [
                            {
                                "skinning": {
                                    "+defines": ["USE_SKINNING"],
                                    "vertexFields": [
                                        {"field": "Position"},
                                        {"field": "BoneId0"},
                                        {"field": "Normal"},
                                        {"field": "UV0"}
                                    ]
                                }
                            }
                        ]
                    },
                    "phantom_invisible": {
                        "vertexShader": "shaders/entity.vertex",
                        "fragmentShader": "shaders/entity.fragment",
                        "+defines": ["INVISIBLE"],
                        "vertexFields": [
                            {"field": "Position"},
                            {"field": "Normal"},
                            {"field": "UV0"}
                        ]
                    },
                    "mtc_glow_add": {
                        "vertexShader": "shaders/entity.vertex",
                        "fragmentShader": "shaders/entity.fragment",
                        "+defines": ["GLOW_ADD"],
                        "vertexFields": [
                            {"field": "Position"},
                            {"field": "Normal"},
                            {"field": "UV0"}
                        ]
                    }
                }
            }
        }
        with open(self.output_dir / "materials" / "entity.material", 'w') as f:
            json.dump(materials, f, indent=2)

    def _generate_manifest(self):
        """Generate manifest.json."""
        manifest = {
            "format_version": 2,
            "header": {
                "name": f"{self.pack_name} MTC Resource Pack",
                "description": f"Resource pack for {self.pack_name} converted to MTC standard",
                "uuid": str(uuid.uuid4()),
                "version": [1, 0, 0],
                "min_engine_version": [1, 21, 0]
            },
            "modules": [
                {
                    "type": "resources",
                    "uuid": str(uuid.uuid4()),
                    "version": [1, 0, 0]
                }
            ]
        }
        with open(self.output_dir / "manifest.json", 'w') as f:
            json.dump(manifest, f, indent=2)

    def _generate_texts(self):
        """Generate language files."""
        texts = {}
        texts_ja = {}
        for model in self.models:
            name = model["name"]
            entity_id = f"mtc:{name.lower().replace('-', '_')}"
            texts[f"entity.{entity_id}.name"] = name
            texts_ja[f"entity.{entity_id}.name"] = name

        with open(self.output_dir / "texts" / "en_US.lang", 'w', encoding='utf-8') as f:
            for key, value in texts.items():
                f.write(f"{key}={value}\n")

        with open(self.output_dir / "texts" / "ja_JP.lang", 'w', encoding='utf-8') as f:
            for key, value in texts_ja.items():
                f.write(f"{key}={value}\n")

    def _generate_rollsign(self):
        """Generate rollsign geometry and animation."""
        # Rollsign geometry
        geo = {
            "format_version": "1.12.0",
            "minecraft:geometry": [{
                "description": {
                    "identifier": "geometry.e231_rollsign",
                    "texture_width": 512,
                    "texture_height": 512,
                    "visible_bounds_width": 2,
                    "visible_bounds_height": 1,
                    "visible_bounds_offset": [0, 0, 0]
                },
                "bones": [{
                    "name": "rollsign_front",
                    "pivot": [0, 0, 0],
                    "cubes": [{
                        "origin": [-1, 2, 9.6],
                        "size": [2, 0.2, 0.01],
                        "uv": [0, 0],
                        "inflate": 0.01
                    }]
                }]
            }]
        }
        with open(self.output_dir / "models" / "entity" / "e231_rollsign.geo.json", 'w') as f:
            json.dump(geo, f, indent=2)

        # Rollsign animation
        rollsign_anim = {
            "format_version": "1.10.0",
            "animations": {
                "animation.e231.rollsign": {
                    "loop": True,
                    "bones": {
                        "rollsign_front": {
                            "rotation": [0, 0, 0],
                            "position": [0, 0, 0]
                        }
                    }
                }
            }
        }
        with open(self.output_dir / "animations" / "e231_rollsign.animation.json", 'w') as f:
            json.dump(rollsign_anim, f, indent=2)

        # Rollsign controller
        rollsign_ctrl = {
            "format_version": "1.10.0",
            "animation_controllers": {
                "controller.animation.e231.rollsign": {
                    "initial_state": "default",
                    "states": {
                        "default": {
                            "animations": ["rollsign"],
                            "transitions": [{"rollsign_active": "query.variant > 0"}]
                        },
                        "rollsign_active": {
                            "animations": ["rollsign"],
                            "transitions": [{"default": "query.variant == 0"}]
                        }
                    }
                }
            }
        }
        with open(self.output_dir / "animation_controllers" / "e231_rollsign_controller.json", 'w') as f:
            json.dump(rollsign_ctrl, f, indent=2)

        # Rollsign texture set
        tex_set = {"textures": {"default": "textures/entity/e231_rollsign"}}
        with open(self.output_dir / "textures" / "entity" / "e231_rollsign.texture_set.json", 'w') as f:
            json.dump(tex_set, f, indent=2)

        # Update entity files with rollsign
        for model in self.models:
            name = model["name"]
            if "bogie" in name.lower():
                continue
            entity_file = self.output_dir / "entity" / f"{name}.entity.json"
            if entity_file.exists():
                with open(entity_file, 'r') as f:
                    entity = json.load(f)
                desc = entity["minecraft:client_entity"]["description"]
                desc["animations"]["rollsign"] = "animation.e231.rollsign"
                desc["animations"]["rollsign_controller"] = "controller.animation.e231.rollsign"
                desc["scripts"]["animate"].append("rollsign_controller")
                desc["textures"]["rollsign"] = "textures/entity/e231_rollsign"
                desc["geometry"]["rollsign"] = "geometry.e231_rollsign"
                with open(entity_file, 'w') as f:
                    json.dump(entity, f, indent=2)

    def _generate_train_number(self):
        """Generate train number display geometry and animations."""
        for digit_name, pos in [
            ("num_1000", [-0.4, 2.5, 9.6]),
            ("num_100", [-0.2, 2.5, 9.6]),
            ("num_10", [0.0, 2.5, 9.6]),
            ("num_1", [0.2, 2.5, 9.6]),
            ("num_english", [0.4, 2.5, 9.6])
        ]:
            geo = {
                "format_version": "1.12.0",
                "minecraft:geometry": [{
                    "description": {
                        "identifier": f"geometry.e231_{digit_name}",
                        "texture_width": 64,
                        "texture_height": 64,
                        "visible_bounds_width": 0.5,
                        "visible_bounds_height": 0.5,
                        "visible_bounds_offset": [0, 0, 0]
                    },
                    "bones": [{
                        "name": digit_name,
                        "pivot": [0, 0, 0],
                        "cubes": [{
                            "origin": [pos[0]-0.1, pos[1], pos[2]],
                            "size": [0.2, 0.3, 0.01],
                            "uv": [0, 0],
                            "inflate": 0.01
                        }]
                    }]
                }]
            }
            with open(self.output_dir / "models" / "entity" / f"e231_{digit_name}.geo.json", 'w') as f:
                json.dump(geo, f, indent=2)

        # Train number animation
        train_num_anim = {
            "format_version": "1.10.0",
            "animations": {
                "animation.e231.train_number": {
                    "loop": True,
                    "bones": {
                        "num_1000": {"rotation": [0, 0, 0]},
                        "num_100": {"rotation": [0, 0, 0]},
                        "num_10": {"rotation": [0, 0, 0]},
                        "num_1": {"rotation": [0, 0, 0]},
                        "num_english": {"rotation": [0, 0, 0]}
                    }
                }
            }
        }
        with open(self.output_dir / "animations" / "e231_train_number.animation.json", 'w') as f:
            json.dump(train_num_anim, f, indent=2)

        # Train number controller
        train_num_ctrl = {
            "format_version": "1.10.0",
            "animation_controllers": {
                "controller.animation.e231.train_number": {
                    "initial_state": "default",
                    "states": {
                        "default": {
                            "animations": ["train_number"],
                            "transitions": []
                        }
                    }
                }
            }
        }
        with open(self.output_dir / "animation_controllers" / "e231_train_number_controller.json", 'w') as f:
            json.dump(train_num_ctrl, f, indent=2)

        # Train number texture sets
        for digit_name in ["num_1000", "num_100", "num_10", "num_1", "num_english"]:
            tex_set = {"textures": {"default": f"textures/entity/e231_{digit_name}"}}
            with open(self.output_dir / "textures" / "entity" / f"e231_{digit_name}.texture_set.json", 'w') as f:
                json.dump(tex_set, f, indent=2)


# =============================================================================
# Behavior Pack Generator
# =============================================================================

class BehaviorPackGenerator:
    """Generate MTC-standard behavior pack."""

    # Model configurations
    MODELS = {
        "E231-1000_1R": {"type": "Tc", "car_num": 1, "series": "E231-1000", "bogie": "DT61B"},
        "E231-1000_2R": {"type": "M", "car_num": 2, "series": "E231-1000", "bogie": "DT61B"},
        "E231-1000_3R": {"type": "M'", "car_num": 3, "series": "E231-1000", "bogie": "DT61B"},
        "E231-1000_4R": {"type": "Tsd", "car_num": 4, "series": "E231-1000", "bogie": "DT61B"},
        "E231-1000_5R": {"type": "Tsd'", "car_num": 5, "series": "E231-1000", "bogie": "DT61B"},
        "E231-1000_6R": {"type": "M", "car_num": 6, "series": "E231-1000", "bogie": "DT61B"},
        "E231-1000_7R": {"type": "M'", "car_num": 7, "series": "E231-1000", "bogie": "DT61B"},
        "E231-1000_8R": {"type": "M", "car_num": 8, "series": "E231-1000", "bogie": "DT61B"},
        "E231-1000_9R": {"type": "M'", "car_num": 9, "series": "E231-1000", "bogie": "DT61B"},
        "E231-1000_10R": {"type": "T", "car_num": 10, "series": "E231-1000", "bogie": "DT61B"},
        "E231-1000_11R": {"type": "T", "car_num": 11, "series": "E231-1000", "bogie": "DT61B"},
        "E231-1000_12R": {"type": "M", "car_num": 12, "series": "E231-1000", "bogie": "DT61B"},
        "E231-1000_13R": {"type": "M'", "car_num": 13, "series": "E231-1000", "bogie": "DT61B"},
        "E231-1000_14R": {"type": "M", "car_num": 14, "series": "E231-1000", "bogie": "DT61B"},
        "E231-1000_15R": {"type": "Tc'", "car_num": 15, "series": "E231-1000", "bogie": "DT61B"},
        "E233-3000_1R": {"type": "Tc", "car_num": 1, "series": "E233-3000", "bogie": "DT71B"},
        "E233-3000_2R": {"type": "M", "car_num": 2, "series": "E233-3000", "bogie": "DT71B"},
        "E233-3000_3R": {"type": "M'", "car_num": 3, "series": "E233-3000", "bogie": "DT71B"},
        "E233-3000_4R": {"type": "Tsd", "car_num": 4, "series": "E233-3000", "bogie": "DT71B"},
        "E233-3000_5R": {"type": "Tsd'", "car_num": 5, "series": "E233-3000", "bogie": "DT71B"},
        "E233-3000_6R": {"type": "M", "car_num": 6, "series": "E233-3000", "bogie": "DT71B"},
        "E233-3000_7R": {"type": "M'", "car_num": 7, "series": "E233-3000", "bogie": "DT71B"},
        "E233-3000_8R": {"type": "M", "car_num": 8, "series": "E233-3000", "bogie": "DT71B"},
        "E233-3000_9R": {"type": "M'", "car_num": 9, "series": "E233-3000", "bogie": "DT71B"},
        "E233-3000_10R": {"type": "T", "car_num": 10, "series": "E233-3000", "bogie": "DT71B"},
        "E233-3000_11R": {"type": "T", "car_num": 11, "series": "E233-3000", "bogie": "DT71B"},
        "E233-3000_12R": {"type": "M", "car_num": 12, "series": "E233-3000", "bogie": "DT71B"},
        "E233-3000_13R": {"type": "M'", "car_num": 13, "series": "E233-3000", "bogie": "DT71B"},
        "E233-3000_14R": {"type": "M", "car_num": 14, "series": "E233-3000", "bogie": "DT71B"},
        "E233-3000_15R": {"type": "Tc'", "car_num": 15, "series": "E233-3000", "bogie": "DT71B"},
        "E233-3000_Es": {"type": "Es", "car_num": 0, "series": "E233-3000", "bogie": "DT71B"},
        "DT61B_bogie": {"type": "bogie", "series": "E231-1000", "bogie": "DT61B"},
        "DT61B_G_bogie": {"type": "bogie", "series": "E231-1000", "bogie": "DT61B_G"},
        "DT71Bbogie": {"type": "bogie", "series": "E233-3000", "bogie": "DT71B"},
    }

    def __init__(self, output_dir: Path, model_names: List[str], pack_name: str):
        self.output_dir = output_dir
        self.model_names = model_names
        self.pack_name = pack_name

    def generate(self):
        """Generate complete behavior pack."""
        self._create_structure()
        self._generate_manifest()
        for model_name in self.model_names:
            model_info = self.MODELS.get(model_name, {"type": "M", "car_num": 1, "series": "unknown", "bogie": "unknown"})
            self._create_entity_behavior(model_name, model_info)
            self._create_spawn_rules(model_name, model_info)
        print(f"  Behavior pack generated: {self.output_dir}")

    def _create_structure(self):
        for d in ["entity", "spawn_rules"]:
            (self.output_dir / d).mkdir(parents=True, exist_ok=True)

    def _generate_manifest(self):
        manifest = {
            "format_version": 2,
            "header": {
                "name": f"{self.pack_name} Behavior Pack",
                "description": f"Behavior pack for {self.pack_name} converted to MTC standard",
                "uuid": str(uuid.uuid4()),
                "version": [1, 0, 0],
                "min_engine_version": [1, 21, 0]
            },
            "modules": [
                {
                    "type": "data",
                    "uuid": str(uuid.uuid4()),
                    "version": [1, 0, 0]
                }
            ]
        }
        with open(self.output_dir / "manifest.json", 'w') as f:
            json.dump(manifest, f, indent=2)

    def _create_entity_behavior(self, model_name: str, model_info: Dict):
        identifier = f"mtc:{model_name.lower().replace('-', '_')}"

        is_bogie = model_info["type"] == "bogie"
        is_es = model_info["type"] == "Es"

        entity = {
            "format_version": "1.21.0",
            "minecraft:entity": {
                "description": {
                    "identifier": identifier,
                    "is_spawnable": True,
                    "is_summonable": True,
                    "is_experimental": False,
                    "runtime_identifier": "minecraft:minecart" if not is_bogie else "minecraft:armor_stand"
                },
                "components": {
                    "minecraft:collision_box": {
                        "width": 0.5 if is_bogie else 2.8,
                        "height": 0.5 if is_bogie else 2.5
                    },
                    "minecraft:physics": {
                        "has_gravity": True,
                        "has_collision": True
                    },
                    "minecraft:pushable": {
                        "is_pushable": True,
                        "is_pushable_by_piston": True
                    },
                    "minecraft:rideable": {
                        "seat_count": 0 if is_bogie else (1 if is_es else 2),
                        "family_types": ["player"],
                        "seats": {} if is_bogie else {
                            "seat_1": {
                                "position": [0.85, 0.45, 8.80],
                                "min_rider_count": 0,
                                "max_rider_count": 1
                            },
                            "seat_2": {
                                "position": [0.0, 0.40, -8.95],
                                "min_rider_count": 0,
                                "max_rider_count": 1
                            }
                        }
                    },
                    "minecraft:movement": {
                        "value": 0.0 if is_bogie else 0.4
                    },
                    "minecraft:health": {
                        "value": 100,
                        "max": 100
                    },
                    "minecraft:type_family": {
                        "family": ["train", "mtc", model_info["series"].lower().replace("-", "_"), "vehicle", "bogie" if is_bogie else "car"]
                    }
                },
                "component_groups": {},
                "events": {
                    "minecraft:entity_spawned": {
                        "add": {
                            "component_groups": [f"mtc:variant_{model_info.get('car_num', 1)}"]
                        }
                    }
                }
            }
        }

        # Remove None components
        entity["minecraft:entity"]["components"] = {k: v for k, v in entity["minecraft:entity"]["components"].items() if v is not None}

        # Add variant component groups
        for name, info in self.MODELS.items():
            if info["type"] not in ["bogie", "Es"]:
                v = info["car_num"]
                entity["minecraft:entity"]["component_groups"][f"mtc:variant_{v}"] = {
                    "minecraft:variant": {"value": v}
                }

        # Add variant events
        for name, info in self.MODELS.items():
            if info["type"] not in ["bogie", "Es"]:
                v = info["car_num"]
                remove_list = [f"mtc:variant_{i['car_num']}" for i in self.MODELS.values() if i["type"] not in ["bogie", "Es"] and i["car_num"] != v]
                entity["minecraft:entity"]["events"][f"mtc:set_variant_{v}"] = {
                    "add": {"component_groups": [f"mtc:variant_{v}"]},
                    "remove": remove_list
                }

        # Add headlight/taillight events
        entity["minecraft:entity"]["component_groups"]["mtc:headlight_on"] = {
            "minecraft:mark_variant": {"value": 1}
        }
        entity["minecraft:entity"]["component_groups"]["mtc:taillight_on"] = {
            "minecraft:mark_variant": {"value": 2}
        }
        entity["minecraft:entity"]["events"]["mtc:toggle_headlight"] = {
            "add": {"component_groups": ["mtc:headlight_on"]}
        }
        entity["minecraft:entity"]["events"]["mtc:toggle_taillight"] = {
            "add": {"component_groups": ["mtc:taillight_on"]}
        }

        safe_name = model_name.replace("-", "_").replace(".", "_")
        with open(self.output_dir / "entity" / f"{safe_name}.entity.json", 'w') as f:
            json.dump(entity, f, indent=2)

    def _create_spawn_rules(self, model_name: str, model_info: Dict):
        identifier = f"mtc:{model_name.lower().replace('-', '_')}"
        safe_name = model_name.replace("-", "_").replace(".", "_")

        spawn_rule = {
            "format_version": "1.13.0",
            "minecraft:spawn_rules": {
                "description": {
                    "identifier": identifier,
                    "population_control": "creature"
                },
                "conditions": [
                    {
                        "minecraft:spawns_on_surface": {},
                        "minecraft:spawns_underground": {},
                        "minecraft:brightness_filter": {
                            "min": 0,
                            "max": 15,
                            "adjust_for_weather": True
                        },
                        "minecraft:difficulty_filter": {
                            "min": "easy",
                            "max": "hard"
                        },
                        "minecraft:weight": {
                            "default": 10
                        },
                        "minecraft:herd": {
                            "min_size": 1,
                            "max_size": 1
                        },
                        "minecraft:biome_filter": {
                            "test": "has_biome_tag",
                            "operator": "==",
                            "value": "overworld"
                        }
                    }
                ]
            }
        }
        with open(self.output_dir / "spawn_rules" / f"{safe_name}.spawn_rules.json", 'w') as f:
            json.dump(spawn_rule, f, indent=2)


# =============================================================================
# Main Pipeline
# =============================================================================

class RTMToMCAddonConverter:
    def __init__(self, output_dir: str = "/config/mqo_to_bedrock/output_mcaddon"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.temp_dir = None

    def extract_rtm_pack(self, pack_path: str) -> Path:
        """Extract RTM pack (ZIP or directory) to temp directory."""
        pack_path = Path(pack_path)

        if pack_path.suffix == ".zip":
            self.temp_dir = Path(tempfile.mkdtemp(prefix="rtm_extract_"))
            print(f"Extracting {pack_path} to {self.temp_dir}")
            with zipfile.ZipFile(pack_path, 'r') as zf:
                zf.extractall(self.temp_dir)
            # Handle nested ZIPs
            for zip_file in list(self.temp_dir.rglob("*.zip")):
                extract_to = zip_file.parent / zip_file.stem
                extract_to.mkdir(parents=True, exist_ok=True)
                try:
                    with zipfile.ZipFile(zip_file, 'r') as zf:
                        zf.extractall(extract_to)
                except Exception as e:
                    print(f"  Warning: Could not extract nested {zip_file.name}: {e}")
            contents = list(self.temp_dir.iterdir())
            if len(contents) == 1 and contents[0].is_dir():
                return contents[0]
            return self.temp_dir
        else:
            return pack_path

    def analyze_rtm_structure(self, rtm_dir: Path) -> Dict:
        """Analyze RTM pack structure."""
        result = {
            "models": [],
            "textures": [],
            "scripts": [],
            "train_defs": []
        }

        for json_file in rtm_dir.rglob("*.json"):
            if "ModelTrain" in json_file.name or "train" in json_file.name.lower():
                result["train_defs"].append(json_file)

        for mqo_file in rtm_dir.rglob("*.mqo"):
            result["models"].append(mqo_file)

        for tex_file in rtm_dir.rglob("*.png"):
            result["textures"].append(tex_file)

        for script_file in rtm_dir.rglob("*.js"):
            if "Render" in script_file.name or "render" in script_file.lower():
                result["scripts"].append(script_file)

        return result

    def parse_train_definition(self, train_def_path: Path) -> Dict:
        """Parse RTM train definition JSON."""
        with open(train_def_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()

        # Strip comments
        lines = content.split('\n')
        cleaned = []
        for line in lines:
            line = line.strip()
            if line.startswith('//'):
                continue
            cleaned.append(line)
        content = '\n'.join(cleaned)

        try:
            return json.loads(content)
        except json.JSONDecodeError as e:
            print(f"Warning: Could not parse {train_def_path}: {e}")
            return {}

    def convert_models(self, rtm_dir: Path, train_def: Dict, texture_base_dirs: List[Path]) -> Dict:
        """Convert all MQO models."""
        results = {}

        model_files = []
        if "trainModel2" in train_def:
            model_files.append(train_def["trainModel2"].get("modelFile"))
        if "bogieModel2" in train_def:
            model_files.append(train_def["bogieModel2"].get("modelFile"))

        for mqo in rtm_dir.rglob("*.mqo"):
            rel_path = str(mqo.relative_to(rtm_dir))
            if rel_path not in model_files:
                model_files.append(rel_path)

        print(f"Found {len(model_files)} model files to convert")

        for model_file in model_files:
            if not model_file:
                continue

            model_path = rtm_dir / model_file
            if not model_path.exists():
                found = list(rtm_dir.rglob(Path(model_file).name))
                if found:
                    model_path = found[0]
                else:
                    print(f"Warning: Model not found: {model_file}")
                    continue

            model_name = model_path.stem
            print(f"Converting {model_name}...")

            try:
                parser = MQOParser()
                mqo_data = parser.parse(str(model_path))

                geo_path = self.output_dir / "models" / "entity" / f"{model_name}.geo.json"
                geo_path.parent.mkdir(parents=True, exist_ok=True)

                exporter = BedrockGeometryExporter(mqo_data)
                exporter.export(str(geo_path), {
                    'normalize_uvs': True,
                    'skip_normals': False,
                    'build_atlas': True,
                    'atlas_size': 1024,
                    'texture_width': 1024,
                    'texture_height': 1024,
                }, texture_base_dirs=[str(d) for d in texture_base_dirs])

                self.copy_textures(mqo_data, texture_base_dirs, model_name, model_path)

                results[model_name] = {
                    "geo_path": str(geo_path),
                    "materials": mqo_data.get("materials", []),
                    "objects": [obj.get("name", f"object_{i}") for i, obj in enumerate(mqo_data.get("objects", []))]
                }

                print(f"  -> Saved to {geo_path}")

            except Exception as e:
                print(f"  Error converting {model_name}: {e}")
                import traceback
                traceback.print_exc()

        return results

    def copy_textures(self, mqo_data: Dict, texture_base_dirs: List[Path], model_name: str, model_path: Path):
        """Copy referenced textures to output."""
        textures_dir = self.output_dir / "textures" / "entity"
        textures_dir.mkdir(parents=True, exist_ok=True)

        for mat in mqo_data.get("materials", []):
            tex_path = mat.get("texture")
            if not tex_path:
                continue

            resolved = resolve_texture_path(tex_path, str(model_path.parent), [str(d) for d in texture_base_dirs])
            if resolved:
                resolved_path = Path(resolved)
                if resolved_path.exists():
                    dest_name = f"{model_name}_{resolved_path.name}"
                    dest_path = textures_dir / dest_name
                    if not dest_path.exists():
                        shutil.copy2(resolved_path, dest_path)
                        print(f"  Copied texture: {dest_name}")

    def create_mcaddon(self, pack_name: str) -> Path:
        """Package resource pack and behavior pack as .mcaddon."""
        mcaddon_path = self.output_dir / f"{pack_name}.mcaddon"

        with zipfile.ZipFile(mcaddon_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            rp_dir = self.output_dir / "resource_pack"
            if rp_dir.exists():
                for file in rp_dir.rglob("*"):
                    if file.is_file():
                        arcname = f"resource_pack/{file.relative_to(rp_dir)}"
                        zf.write(file, arcname)

            bp_dir = self.output_dir / "behavior_pack"
            if bp_dir.exists():
                for file in bp_dir.rglob("*"):
                    if file.is_file():
                        arcname = f"behavior_pack/{file.relative_to(bp_dir)}"
                        zf.write(file, arcname)

        print(f"Created mcaddon: {mcaddon_path}")
        return mcaddon_path

    def convert(self, rtm_pack_path: str, pack_name: str = None):
        """Main conversion pipeline."""
        if pack_name is None:
            pack_name = Path(rtm_pack_path).stem

        print(f"=== Converting RTM Pack: {pack_name} ===")

        # 1. Extract/locate RTM pack
        rtm_dir = self.extract_rtm_pack(rtm_pack_path)
        print(f"RTM directory: {rtm_dir}")

        # 2. Analyze structure
        structure = self.analyze_rtm_structure(rtm_dir)
        print(f"Found: {len(structure['train_defs'])} train defs, {len(structure['models'])} models, {len(structure['textures'])} textures")

        # 3. Parse train definition
        train_def = {}
        if structure["train_defs"]:
            train_def = self.parse_train_definition(structure["train_defs"][0])
            print(f"Train: {train_def.get('trainName', 'Unknown')}")

        # 4. Determine texture base directories
        texture_base_dirs = [
            rtm_dir / "assets" / "minecraft" / "textures",
            rtm_dir / "textures",
            rtm_dir,
        ]

        # 5. Convert models
        model_results = self.convert_models(rtm_dir, train_def, texture_base_dirs)
        print(f"Converted {len(model_results)} models")

        # 6. Generate MTC resource pack
        rp_dir = self.output_dir / "resource_pack"
        if rp_dir.exists():
            shutil.rmtree(rp_dir)
        rp_gen = MTCResourcePackGenerator(rp_dir, model_results, train_def, pack_name)
        rp_gen.generate()

        # 7. Generate behavior pack
        bp_dir = self.output_dir / "behavior_pack"
        if bp_dir.exists():
            shutil.rmtree(bp_dir)
        bp_gen = BehaviorPackGenerator(bp_dir, list(model_results.keys()), pack_name)
        bp_gen.generate()

        # 8. Create mcaddon
        mcaddon_path = self.create_mcaddon(pack_name)

        # Cleanup
        if self.temp_dir and self.temp_dir.exists():
            shutil.rmtree(self.temp_dir)

        print(f"=== Conversion complete: {mcaddon_path} ===")
        return mcaddon_path


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Convert RTM train pack to Minecraft Bedrock mcaddon")
    parser.add_argument("pack_path", help="Path to RTM pack (ZIP or directory)")
    parser.add_argument("-o", "--output", default="/config/mqo_to_bedrock/output_mcaddon", help="Output directory")
    parser.add_argument("-n", "--name", help="Pack name (default: from filename)")
    args = parser.parse_args()

    converter = RTMToMCAddonConverter(args.output)
    converter.convert(args.pack_path, args.name)


if __name__ == "__main__":
    main()