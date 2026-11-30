#!/usr/bin/env python3
"""
Complete RTM to Minecraft Bedrock mcaddon Conversion Pipeline
Converts RTM train packs to MTC-standard mcaddon packages
"""
import json
import os
import sys
import zipfile
import shutil
from pathlib import Path
from typing import Dict, List, Optional, Any
import tempfile

# Add the converter to path
sys.path.insert(0, "/config/mqo_to_bedrock")

# Try to import from existing converters; fall back gracefully
try:
    from mqo_to_bedrock import MQOParser, BedrockGeometryExporter, resolve_texture_path
except ImportError:
    MQOParser = None
    BedrockGeometryExporter = None
    resolve_texture_path = None

class RTMToMCAddonConverter:
    def __init__(self, output_dir: str = "/config/mqo_to_bedrock/output_mcaddon"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.temp_dir = None

    def extract_rtm_pack(self, pack_path: str) -> Path:
        """Extract RTM pack (ZIP or directory) to temp directory"""
        pack_path = Path(pack_path)

        if pack_path.suffix == ".zip":
            self.temp_dir = Path(tempfile.mkdtemp(prefix="rtm_extract_"))
            print(f"Extracting {pack_path} to {self.temp_dir}")
            with zipfile.ZipFile(pack_path, 'r') as zf:
                zf.extractall(self.temp_dir)
            # Find the actual content directory (usually one level down)
            contents = list(self.temp_dir.iterdir())
            if len(contents) == 1 and contents[0].is_dir():
                return contents[0]
            return self.temp_dir
        else:
            return pack_path

    def analyze_rtm_structure(self, rtm_dir: Path) -> Dict:
        """Analyze RTM pack structure to find models, textures, scripts"""
        result = {
            "models": [],
            "textures": [],
            "scripts": [],
            "sounds": [],
            "train_defs": []
        }

        # Find train definition JSON files
        for json_file in rtm_dir.rglob("*.json"):
            if "ModelTrain" in json_file.name or "train" in json_file.name.lower():
                result["train_defs"].append(json_file)

        # Find MQO models
        for mqo_file in rtm_dir.rglob("*.mqo"):
            result["models"].append(mqo_file)

        # Find textures
        for tex_file in rtm_dir.rglob("*.png"):
            result["textures"].append(tex_file)

        # Find render scripts
        for script_file in rtm_dir.rglob("*.js"):
            if "Render" in script_file.name or "render" in script_file.name.lower():
                result["scripts"].append(script_file)

        # Find sounds
        for sound_file in rtm_dir.rglob("*.ogg"):
            result["sounds"].append(sound_file)
        for sound_file in rtm_dir.rglob("*.wav"):
            result["sounds"].append(sound_file)

        return result

    def parse_train_definition(self, train_def_path: Path) -> Dict:
        """Parse RTM train definition JSON"""
        with open(train_def_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read()

        # RTM JSON may have comments, strip them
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
        """Convert all MQO models referenced in train definition"""
        results = {}

        # Get model files from train definition
        model_files = []

        if "trainModel2" in train_def:
            model_files.append(train_def["trainModel2"].get("modelFile"))
        if "bogieModel2" in train_def:
            model_files.append(train_def["bogieModel2"].get("modelFile"))

        # Also check for additional models in the directory
        for mqo in rtm_dir.rglob("*.mqo"):
            rel_path = mqo.relative_to(rtm_dir)
            if str(rel_path) not in model_files:
                model_files.append(str(rel_path))

        print(f"Found {len(model_files)} model files to convert")

        for model_file in model_files:
            if not model_file:
                continue

            model_path = rtm_dir / model_file
            if not model_path.exists():
                # Try to find it
                found = list(rtm_dir.rglob(Path(model_file).name))
                if found:
                    model_path = found[0]
                else:
                    print(f"Warning: Model not found: {model_file}")
                    continue

            model_name = model_path.stem
            print(f"Converting {model_name}...")

            try:
                # Parse MQO
                parser = MQOParser(str(model_path))
                mqo_data = parser.parse()

                # Export to Bedrock geometry
                exporter = BedrockGeometryExporter(mqo_data, texture_base_dirs)
                geo_data = exporter.export()

                # Save geo.json
                geo_path = self.output_dir / "models" / "entity" / f"{model_name}.geo.json"
                geo_path.parent.mkdir(parents=True, exist_ok=True)

                with open(geo_path, 'w') as f:
                    json.dump(geo_data, f, indent=2)

                # Copy textures
                self.copy_textures(mqo_data, texture_base_dirs, model_name)

                results[model_name] = {
                    "geo_path": str(geo_path),
                    "materials": mqo_data.get("materials", []),
                    "objects": list(mqo_data.get("objects", {}).keys())
                }

                print(f"  -> Saved to {geo_path}")

            except Exception as e:
                print(f"  Error converting {model_name}: {e}")
                import traceback
                traceback.print_exc()

        return results

    def copy_textures(self, mqo_data: Dict, texture_base_dirs: List[Path], model_name: str):
        """Copy referenced textures to output"""
        textures_dir = self.output_dir / "textures" / "entity"
        textures_dir.mkdir(parents=True, exist_ok=True)

        for mat in mqo_data.get("materials", []):
            tex_path = mat.get("texture")
            if not tex_path:
                continue

            resolved = resolve_texture_path(tex_path, texture_base_dirs)
            if resolved and resolved.exists():
                # Copy with model prefix to avoid conflicts
                dest_name = f"{model_name}_{resolved.name}"
                dest_path = textures_dir / dest_name
                if not dest_path.exists():
                    shutil.copy2(resolved, dest_path)
                    print(f"  Copied texture: {dest_name}")

    def generate_mtc_pack(self, train_def: Dict, model_results: Dict, pack_name: str):
        """Generate MTC-standard resource pack and behavior pack"""
        # This would use the create_bp_and_enhance_rp.py logic
        # but adapted for the specific train definition
        pass

    def create_mcaddon(self, pack_name: str) -> Path:
        """Package resource pack and behavior pack as .mcaddon"""
        # Create the mcaddon (just a zip with specific structure)
        mcaddon_path = self.output_dir / f"{pack_name}.mcaddon"

        # For now, create a combined zip
        # In reality, .mcaddon is just a .zip with manifest.json files
        with zipfile.ZipFile(mcaddon_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            # Add resource pack
            rp_dir = self.output_dir / "resource_pack"
            if rp_dir.exists():
                for file in rp_dir.rglob("*"):
                    if file.is_file():
                        arcname = f"resource_pack/{file.relative_to(rp_dir)}"
                        zf.write(file, arcname)

            # Add behavior pack
            bp_dir = self.output_dir / "behavior_pack"
            if bp_dir.exists():
                for file in bp_dir.rglob("*"):
                    if file.is_file():
                        arcname = f"behavior_pack/{file.relative_to(bp_dir)}"
                        zf.write(file, arcname)

        print(f"Created mcaddon: {mcaddon_path}")
        return mcaddon_path

    def convert(self, rtm_pack_path: str, pack_name: str = None):
        """Main conversion pipeline"""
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

        # 6. Generate MTC pack
        self.generate_mtc_pack(train_def, model_results, pack_name)

        # 7. Create mcaddon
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