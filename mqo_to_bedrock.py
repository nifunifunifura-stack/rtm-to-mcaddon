#!/usr/bin/env python3
"""
MQO to Bedrock Poly Mesh Converter

Pipeline: MQO -> OBJ (preserving UVs/textures) -> Bedrock Geo JSON (Meshy-compatible)

Requirements:
- pip install pillow numpy
"""

import json
import os
import re
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image


# =============================================================================
# MQO Parser
# =============================================================================

class MQOParser:
    """Parse Metasequoia MQO files."""

    def __init__(self):
        self.materials: List[Dict] = []
        self.objects: List[Dict] = []
        self.vertices: List[List[float]] = []
        self.faces: List[Dict] = []

    def parse(self, filepath: str) -> Dict[str, Any]:
        """Parse MQO file and return structured data."""
        with open(filepath, 'r', encoding='shift_jis', errors='replace') as f:
            content = f.read()

        # Parse materials
        self._parse_materials(content)

        # Parse objects
        self._parse_objects(content)

        return {
            'materials': self.materials,
            'objects': self.objects,
            'vertices': self.vertices,
            'faces': self.faces
        }

    def _parse_materials(self, content: str) -> None:
        """Parse Material block."""
        mat_match = re.search(r'Material\s+(\d+)\s*{([^}]+)}', content, re.DOTALL)
        if not mat_match:
            return

        count = int(mat_match.group(1))
        mat_content = mat_match.group(2)

        for line in mat_content.strip().split('\n'):
            line = line.strip().strip('"')
            if not line:
                continue

            # Format: name shader(col) dif amb emi spc power tex(tex_file) ...
            # Use regex to properly parse each parameter
            mat = {
                'name': '',
                'color': [1.0, 1.0, 1.0, 1.0],
                'texture': None,
                'shader': 0
            }

            # Extract name (first quoted string or first word)
            name_match = re.match(r'^"?([^\s"]+)"?', line)
            if name_match:
                mat['name'] = name_match.group(1)
                line = line[name_match.end():].strip()

            # Parse parameters
            # shader(N)
            shader_match = re.search(r'shader\((\d+)\)', line)
            if shader_match:
                mat['shader'] = int(shader_match.group(1))

            # col(r g b a) - space separated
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

            self.materials.append(mat)

    def _parse_objects(self, content: str) -> None:
        """Parse Object blocks with proper brace matching."""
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
# OBJ Exporter (preserves UVs and material assignments)
# =============================================================================

class OBJExporter:
    """Export to OBJ format with MTL for materials."""

    def __init__(self, mqo_data: Dict[str, Any]):
        self.mqo_data = mqo_data
        self.vertex_offset = 0
        self.uv_offset = 0
        self.normal_offset = 0

    def export(self, output_dir: str, base_name: str) -> Tuple[str, str]:
        """Export OBJ and MTL files. Returns (obj_path, mtl_path)."""
        obj_path = os.path.join(output_dir, f"{base_name}.obj")
        mtl_path = os.path.join(output_dir, f"{base_name}.mtl")

        with open(obj_path, 'w', encoding='utf-8') as obj_f, \
             open(mtl_path, 'w', encoding='utf-8') as mtl_f:

            # Write MTL header
            mtl_f.write(f"# MTL for {base_name}\n\n")

            # Write OBJ header
            obj_f.write(f"# OBJ exported from MQO\n")
            obj_f.write(f"mtllib {base_name}.mtl\n\n")

            # Write materials to MTL
            self._write_materials(mtl_f)

            # Write each object
            for obj in self.mqo_data['objects']:
                if not obj['visible']:
                    continue
                if not obj['vertices'] or not obj['faces']:
                    continue

                self._write_object(obj_f, obj)

        return obj_path, mtl_path

    def _write_materials(self, mtl_f) -> None:
        """Write material definitions to MTL."""
        for i, mat in enumerate(self.mqo_data['materials']):
            mtl_f.write(f"newmtl {mat['name']}\n")
            r, g, b, a = mat['color']
            mtl_f.write(f"Kd {r:.3f} {g:.3f} {b:.3f}\n")
            mtl_f.write(f"Ka {r*0.2:.3f} {g*0.2:.3f} {b*0.2:.3f}\n")
            mtl_f.write(f"Ks 0.0 0.0 0.0\n")
            mtl_f.write(f"d {a:.3f}\n")
            mtl_f.write(f"illum 1\n")

            if mat['texture']:
                tex_name = os.path.basename(mat['texture'])
                mtl_f.write(f"map_Kd {tex_name}\n")
            mtl_f.write("\n")

    def _write_object(self, obj_f, obj: Dict) -> None:
        """Write single object to OBJ."""
        obj_f.write(f"o {obj['name']}\n")

        # Write vertices
        for v in obj['vertices']:
            # MQO uses Y-up, OBJ uses Y-up (same), but we may need Z flip for Bedrock
            obj_f.write(f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")

        # Write UVs
        uv_map = {}  # (face_idx, vert_idx) -> uv_index
        for face_idx, face in enumerate(obj['faces']):
            for vert_idx, uv in enumerate(face['uvs']):
                if uv:
                    uv_map[(face_idx, vert_idx)] = len(uv_map) + 1
                    obj_f.write(f"vt {uv[0]:.6f} {1.0 - uv[1]:.6f}\n")  # Flip V

        # Write faces with material assignments
        current_material = -1
        for face_idx, face in enumerate(obj['faces']):
            mat_idx = face['material']
            if mat_idx != current_material and mat_idx < len(self.mqo_data['materials']):
                mat_name = self.mqo_data['materials'][mat_idx]['name']
                obj_f.write(f"usemtl {mat_name}\n")
                current_material = mat_idx

            # Build face vertex indices (1-based)
            face_vertices = face['vertices']
            if len(face_vertices) < 3:
                continue

            # Triangulate quads/polygons
            for i in range(1, len(face_vertices) - 1):
                v1 = face_vertices[0] + 1 + self.vertex_offset
                v2 = face_vertices[i] + 1 + self.vertex_offset
                v3 = face_vertices[i + 1] + 1 + self.vertex_offset

                # UV indices
                uv1 = uv_map.get((face_idx, 0), 0)
                uv2 = uv_map.get((face_idx, i), 0)
                uv3 = uv_map.get((face_idx, i + 1), 0)

                if uv1 and uv2 and uv3:
                    obj_f.write(f"f {v1}/{uv1} {v2}/{uv2} {v3}/{uv3}\n")
                else:
                    obj_f.write(f"f {v1} {v2} {v3}\n")

        self.vertex_offset += len(obj['vertices'])
        obj_f.write("\n")


# =============================================================================
# Bedrock Geometry Exporter (Meshy-compatible)
# =============================================================================

class BedrockGeometryExporter:
    """Export to Bedrock geometry format (compatible with Meshy plugin)."""

    def __init__(self, mqo_data: Dict[str, Any], texture_atlas: Optional[Dict] = None):
        self.mqo_data = mqo_data
        self.texture_atlas = texture_atlas
        self.positions: List[List[float]] = []
        self.normals: List[List[float]] = []
        self.uvs: List[List[float]] = []
        self.polys: List[List[List[int]]] = []
        self.vertex_map: Dict[Tuple, int] = {}  # (pos, normal, uv) -> index
        self.material_textures: Dict[int, str] = {}  # material_idx -> texture_path

    def export(self, output_path: str, options: Optional[Dict] = None) -> Dict:
        """Export to Bedrock geometry JSON and return geometry data."""
        opts = options or {}
        normalize_uvs = opts.get('normalize_uvs', True)
        skip_normals = opts.get('skip_normals', False)
        force_multi_texture = opts.get('force_multi_texture', False)

        # Collect all geometry
        self._collect_geometry(normalize_uvs, skip_normals)

        # Build geometry JSON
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

        # Add textures if multi-texture
        if force_multi_texture and self.material_textures:
            geometry["minecraft:geometry"][0]["description"]["textures"] = \
                self._build_texture_list()

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(geometry, f, indent=2, ensure_ascii=False)

        return geometry

    def _collect_geometry(self, normalize_uvs: bool, skip_normals: bool) -> None:
        """Collect all vertices, normals, UVs, and faces from MQO objects."""
        for obj in self.mqo_data['objects']:
            if not obj['visible']:
                continue

            obj_vertices = obj['vertices']
            obj_faces = obj['faces']

            for face in obj_faces:
                face_verts = face['vertices']
                face_uvs = face.get('uvs', [])
                mat_idx = face['material']

                if len(face_verts) < 3:
                    continue

                # Get material texture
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

                    # Add triangle as quad (duplicate first vertex for 4th)
                    poly = []
                    for j, (vert_idx, uv) in enumerate(zip(tri_verts, tri_uvs if tri_uvs else [None]*3)):
                        pos = obj_vertices[vert_idx]

                        # MQO to Bedrock coordinate transform:
                        # MQO: X right, Y up, Z forward
                        # Bedrock: X left, Y up, Z forward (X negated)
                        bedrock_pos = [-pos[0], pos[1], pos[2]]

                        # UV handling
                        if uv and normalize_uvs:
                            bedrock_uv = [uv[0], 1.0 - uv[1]]  # Flip V
                        elif uv:
                            bedrock_uv = [uv[0], uv[1]]
                        else:
                            bedrock_uv = [0.0, 0.0]

                        # Find or create vertex
                        key = (tuple(bedrock_pos), tuple(normal.tolist()), tuple(bedrock_uv))
                        if key not in self.vertex_map:
                            idx = len(self.positions)
                            self.vertex_map[key] = idx
                            self.positions.append(bedrock_pos)
                            self.normals.append(normal.tolist())
                            self.uvs.append(bedrock_uv)
                        else:
                            idx = self.vertex_map[key]

                        poly.append([idx, idx, idx])  # [pos_idx, normal_idx, uv_idx]

                    # Pad to quad by duplicating first vertex
                    poly.append(poly[0])
                    self.polys.append(poly)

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

    def _build_texture_list(self) -> Dict[str, str]:
        """Build texture mapping for multi-texture support."""
        textures = {}
        for mat_idx, tex_path in self.material_textures.items():
            tex_name = os.path.splitext(os.path.basename(tex_path))[0]
            textures[f"texture_{mat_idx}"] = tex_name
        return textures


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

        # Simple grid packing
        n = len(self.textures)
        cols = int(np.ceil(np.sqrt(n)))
        rows = int(np.ceil(n / cols))

        cell_w = self.max_size // cols
        cell_h = self.max_size // rows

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
# Main Pipeline
# =============================================================================

def resolve_texture_path(texture_path: str, mqo_dir: str, texture_base_dirs: List[str]) -> Optional[str]:
    """Resolve texture path from MQO to actual file."""
    if not texture_path:
        return None

    # Normalize path separators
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

    # 5. Try fuzzy match (common naming variations)
    fuzzy_names = [
        filename,
        filename.replace('_', ''),
        filename.replace('-', '_'),
        filename.replace('_', '-'),
        # DT61Bbogie -> DT61B_bogie (insert _ before lowercase word after capital)
        re.sub(r'([A-Z])([a-z]+)', r'\1_\2', filename),
        # DT61Bbogie -> DT61_B_bogie
        re.sub(r'([A-Za-z]+)([A-Z][a-z]+)', r'\1_\2', filename),
        # Add underscore between letters and numbers
        re.sub(r'([a-zA-Z])(\d)', r'\1_\2', filename),
        re.sub(r'(\d)([a-zA-Z])', r'\1_\2', filename),
    ]
    # Deduplicate
    fuzzy_names = list(dict.fromkeys(fuzzy_names))

    for base_dir in texture_base_dirs:
        for root, dirs, files in os.walk(base_dir):
            files_lower = {f.lower(): f for f in files}
            for fn in fuzzy_names:
                if fn.lower() in files_lower:
                    return os.path.join(root, files_lower[fn.lower()])

    # 6. Try relative path from texture base dirs
    for base_dir in texture_base_dirs:
        test_path = os.path.join(base_dir, texture_path)
        if os.path.exists(test_path):
            return test_path

    return None


def convert_mqo_to_bedrock(
    mqo_path: str,
    output_dir: str,
    base_name: Optional[str] = None,
    options: Optional[Dict] = None
) -> Dict[str, str]:
    """
    Main conversion pipeline: MQO -> OBJ -> Bedrock Geo JSON.

    Args:
        mqo_path: Path to input MQO file
        output_dir: Output directory
        base_name: Base name for output files (default: input filename)
        options: Conversion options

    Returns:
        Dictionary with paths to generated files
    """
    opts = options or {}

    if base_name is None:
        base_name = Path(mqo_path).stem

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    mqo_dir = str(Path(mqo_path).parent)

    # Texture base directories to search (default: extracted2)
    texture_base_dirs = opts.get('texture_base_dirs', [
        "/config/mqo_to_bedrock/extracted2",
        mqo_dir
    ])

    results = {}

    # Step 1: Parse MQO
    print(f"Parsing MQO: {mqo_path}")
    parser = MQOParser()
    mqo_data = parser.parse(mqo_path)

    print(f"  Materials: {len(mqo_data['materials'])}")
    print(f"  Objects: {len(mqo_data['objects'])}")
    total_verts = sum(len(o['vertices']) for o in mqo_data['objects'])
    total_faces = sum(len(o['faces']) for o in mqo_data['objects'])
    print(f"  Total vertices: {total_verts}")
    print(f"  Total faces: {total_faces}")

    # Resolve texture paths
    for mat in mqo_data['materials']:
        if mat['texture']:
            resolved = resolve_texture_path(mat['texture'], mqo_dir, texture_base_dirs)
            if resolved:
                mat['resolved_texture'] = resolved
                print(f"  Found texture: {resolved}")
            else:
                print(f"  Warning: Texture not found: {mat['texture']}")

    # Step 2: Export OBJ (preserves UVs and materials)
    print(f"\nExporting OBJ...")
    obj_exporter = OBJExporter(mqo_data)
    obj_path, mtl_path = obj_exporter.export(str(output_dir), base_name)
    results['obj'] = obj_path
    results['mtl'] = mtl_path
    print(f"  OBJ: {obj_path}")
    print(f"  MTL: {mtl_path}")

    # Step 3: Copy textures to output directory
    texture_dir = output_dir / "textures"
    texture_dir.mkdir(exist_ok=True)

    copied_textures = {}
    for mat in mqo_data['materials']:
        if mat.get('resolved_texture'):
            src = mat['resolved_texture']
            dst = texture_dir / os.path.basename(src)
            if not dst.exists():
                import shutil
                shutil.copy2(src, dst)
                print(f"  Copied texture: {dst}")
            copied_textures[mat['name']] = str(dst)

    # Step 4: Build texture atlas (optional)
    atlas_uv_map = None
    if opts.get('build_atlas', False):
        print(f"\nBuilding texture atlas...")
        atlas_builder = TextureAtlasBuilder(opts.get('atlas_size', 1024))
        for mat in mqo_data['materials']:
            if mat.get('resolved_texture'):
                name = os.path.splitext(os.path.basename(mat['resolved_texture']))[0]
                atlas_builder.add_texture(mat['resolved_texture'], name)

        atlas_path = output_dir / f"{base_name}_atlas.png"
        atlas_uv_map = atlas_builder.build(str(atlas_path))
        results['atlas'] = str(atlas_path)
        print(f"  Atlas: {atlas_path}")

    # Step 5: Export Bedrock Geometry (Meshy-compatible)
    print(f"\nExporting Bedrock Geometry...")
    geo_path = output_dir / f"{base_name}.geo.json"
    bedrock_exporter = BedrockGeometryExporter(mqo_data)
    bedrock_exporter.export(str(geo_path), {
        'normalize_uvs': opts.get('normalize_uvs', True),
        'skip_normals': opts.get('skip_normals', False),
        'force_multi_texture': opts.get('force_multi_texture', False),
        'texture_width': opts.get('texture_width', 64),
        'texture_height': opts.get('texture_height', 64),
    })
    results['geo_json'] = str(geo_path)
    print(f"  Geometry: {geo_path}")

    print(f"\n✅ Conversion complete!")
    print(f"   Use {geo_path} with Meshy plugin in BlockBench")

    return results


def main():
    """Command-line interface."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Convert MQO to Bedrock Poly Mesh (Meshy-compatible)"
    )
    parser.add_argument("input", help="Input MQO file")
    parser.add_argument("-o", "--output", default="./output", help="Output directory")
    parser.add_argument("-n", "--name", help="Base name for output files")
    parser.add_argument("--normalize-uvs", action="store_true", default=True,
                        help="Normalize UVs to 0-1 range")
    parser.add_argument("--no-normalize-uvs", action="store_false", dest="normalize_uvs")
    parser.add_argument("--skip-normals", action="store_true",
                        help="Skip normal export (smaller files)")
    parser.add_argument("--multi-texture", action="store_true",
                        help="Enable multi-texture support")
    parser.add_argument("--build-atlas", action="store_true",
                        help="Build texture atlas")
    parser.add_argument("--atlas-size", type=int, default=1024,
                        help="Texture atlas size")
    parser.add_argument("--texture-width", type=int, default=64,
                        help="Texture width for geometry")
    parser.add_argument("--texture-height", type=int, default=64,
                        help="Texture height for geometry")
    parser.add_argument("--texture-base-dirs", type=str, default="",
                        help="Comma-separated list of base directories to search for textures")

    args = parser.parse_args()

    options = {
        'normalize_uvs': args.normalize_uvs,
        'skip_normals': args.skip_normals,
        'force_multi_texture': args.multi_texture,
        'build_atlas': args.build_atlas,
        'atlas_size': args.atlas_size,
        'texture_width': args.texture_width,
        'texture_height': args.texture_height,
        'texture_base_dirs': args.texture_base_dirs.split(',') if args.texture_base_dirs else [],
    }

    try:
        results = convert_mqo_to_bedrock(
            args.input,
            args.output,
            args.name,
            options
        )
        print("\nGenerated files:")
        for key, path in results.items():
            print(f"  {key}: {path}")
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()