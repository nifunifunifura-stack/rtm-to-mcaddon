#!/usr/bin/env python3
"""
E231 to MTC Converter
Converts E231 series models (already converted to Meshy geo.json) to MTC format.

Output structure follows MTC (TBTK4MTC3) conventions:
- Entity definitions with render controllers
- Texture arrays for variants (liveries, lights)
- Animation controllers (door, wiper, pantograph, tilt)
- Proper texture sets with MER
- Manifest files
"""

import json
import os
import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional


# =============================================================================
# MTC Pack Generator
# =============================================================================

class MTCGenerator:
    """Generate MTC-format resource pack from converted models."""

    def __init__(self, source_dir: str, output_dir: str):
        self.source_dir = Path(source_dir)
        self.output_dir = Path(output_dir)
        self.models: List[Dict] = []
        self.textures: List[str] = []

    def generate(self) -> None:
        """Generate complete MTC pack."""
        # Create directory structure
        self._create_structure()

        # Copy and convert models
        self._process_models()

        # Generate entity definitions
        self._generate_entities()

        # Generate render controllers
        self._generate_render_controllers()

        # Generate animations
        self._generate_animations()

        # Generate animation controllers
        self._generate_animation_controllers()

        # Copy textures and create texture sets
        self._process_textures()

        # Generate materials
        self._generate_materials()

        # Generate manifest
        self._generate_manifest()

        # Generate language files
        self._generate_texts()

        print(f"MTC pack generated at: {self.output_dir}")

    def _create_structure(self) -> None:
        """Create MTC directory structure."""
        dirs = [
            "entity",
            "render_controllers",
            "animations",
            "animation_controllers",
            "models/entity",
            "textures/entity",
            "textures/items",
            "materials",
            "texts",
        ]
        for d in dirs:
            (self.output_dir / d).mkdir(parents=True, exist_ok=True)

    def _process_models(self) -> None:
        """Process all models from source directory - recursive search."""
        models_dir = self.source_dir / "assets/minecraft/models"

        if not models_dir.exists():
            print(f"Warning: models directory not found: {models_dir}")
            return

        # Recursively find all geo.json files
        for geo_file in sorted(models_dir.rglob("*.geo.json")):
            with open(geo_file, 'r', encoding='utf-8') as f:
                geo_data = json.load(f)

            # Extract model info - remove .geo suffix if present
            model_name = geo_file.stem
            if model_name.endswith('.geo'):
                model_name = model_name[:-4]
            identifier = geo_data.get("minecraft:geometry", [{}])[0].get("description", {}).get("identifier", "")

            # Determine category from parent directory structure
            # e.g., batch_output/assets/minecraft/models/EJR_E231-1000/E231-1000_1R/E231-1000_1R.geo.json
            rel_path = geo_file.relative_to(models_dir)
            category = rel_path.parts[0] if len(rel_path.parts) > 1 else "unknown"

            # Find atlas texture
            atlas_path = geo_file.parent / f"{model_name}_atlas.png"
            has_atlas = atlas_path.exists()

            # Find individual textures
            texture_files = list(geo_file.parent.glob("textures/*.png")) if (geo_file.parent / "textures").exists() else []

            self.models.append({
                "name": model_name,
                "file": geo_file,
                "data": geo_data,
                "identifier": identifier,
                "category": category,
                "atlas_path": atlas_path if has_atlas else None,
                "texture_files": texture_files,
            })

        print(f"Found {len(self.models)} models")

        # Now copy geo.json to models/entity/ with proper identifier
        self._copy_geometries()

    def _copy_geometries(self) -> None:
        """Copy geo.json files to models/entity/ with updated identifiers."""
        models_entity_dir = self.output_dir / "models" / "entity"
        models_entity_dir.mkdir(parents=True, exist_ok=True)

        for model in self.models:
            # Read geo.json and update identifier
            geo_data = model["data"].copy()
            geo_entry = geo_data["minecraft:geometry"][0]
            new_identifier = f"geometry.{model['name'].lower().replace('-', '_')}"
            geo_entry["description"]["identifier"] = new_identifier

            # Save to models/entity/
            out_path = models_entity_dir / f"{model['name']}.geo.json"
            with open(out_path, 'w', encoding='utf-8') as f:
                json.dump(geo_data, f, indent=2, ensure_ascii=False)

            # Store the geometry identifier for entity generation
            model["geo_identifier"] = new_identifier

            # Copy atlas as default texture
            if model["atlas_path"] and model["atlas_path"].exists():
                dst = self.output_dir / "textures" / "entity" / f"{model['name']}.png"
                shutil.copy2(model["atlas_path"], dst)
                model["has_atlas"] = True
            else:
                model["has_atlas"] = False

            # Copy individual textures with clean names
            for tex in model["texture_files"]:
                dst_name = f"{model['name']}_{tex.name}"
                dst = self.output_dir / "textures" / "entity" / dst_name
                shutil.copy2(tex, dst)

    def _generate_entities(self) -> None:
        """Generate entity definitions for each model."""
        for model in self.models:
            entity_id = self._make_entity_id(model["name"])
            geo_id = model.get("geo_identifier", self._make_geo_id(model["name"]))

            # Build texture dict - default + glow textures
            textures = {
                "default": f"textures/entity/{model['name']}" if model.get("has_atlas") else f"textures/entity/{model['name']}_atlas",
            }

            # Add headlight glow textures (k0-k4, h0-h4) - matching MTC reference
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
                        "animations": self._get_animations(model),
                        "scripts": {
                            "animate": [
                                "mtc_tilt",
                                f"{model['name']}_door_controller",
                                f"{model['name']}_wiper_controller",
                                f"{model['name']}_light_controller",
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
                            "texture": f"spawn_{model['name']}",
                            "texture_index": 0,
                        },
                    },
                },
            }

            entity_path = self.output_dir / "entity" / f"{model['name']}.entity.json"
            with open(entity_path, 'w', encoding='utf-8') as f:
                json.dump(entity, f, indent=2, ensure_ascii=False)

    def _get_animations(self, model: Dict) -> Dict[str, str]:
        """Get animations for a model."""
        return {
            "revinv": f"animation.{model['name']}.revinv",
            "ani1": f"animation.{model['name']}.ani1",
            "ani2": f"animation.{model['name']}.ani2",
            "wiper": f"animation.{model['name']}.wiper",
            "open_right": f"animation.{model['name']}.open_right",
            "open_left": f"animation.{model['name']}.open_left",
            "close_right": f"animation.{model['name']}.close_right",
            "close_left": f"animation.{model['name']}.close_left",
            "mode1": f"animation.{model['name']}.mode1",
            "mode2": f"animation.{model['name']}.mode2",
            "mode3": f"animation.{model['name']}.mode3",
            "mode4": f"animation.{model['name']}.mode4",
            "mode5": f"animation.{model['name']}.mode5",
            "notch": f"animation.{model['name']}.notch",
            "speed_meter": f"animation.{model['name']}.speed_meter",
            "common_roll": "animation.tilt_common.roll",
            "common_pitch": "animation.tilt_common.pitch",
            "common_dh": "animation.tilt_common.dh",
            "common_db": "animation.tilt_common.db",
            "mtc_tilt": "controller.animation.tilt_common.tilt",
            "door_controller": f"controller.animation.{model['name']}.door",
            "wiper_controller": f"controller.animation.{model['name']}.wiper",
            "light_controller": f"controller.animation.{model['name']}.light",
            "mtc_glow": "animation.mtc_hlglow.billboard_s1"
        }

    def _generate_render_controllers(self) -> None:
        """Generate render controllers."""
        # Main render controller (phantom material)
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

        # Glow render controller with texture array - matching MTC reference (10 textures: k0-k4, h0-h4)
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

    def _generate_animations(self) -> None:
        """Generate animation files."""
        # Tilt common animation
        tilt_anim = {
            "format_version": "1.8.0",
            "animations": {
                "animation.tilt_common.roll": {
                    "loop": True,
                    "bones": {
                        "mtc_body_v2": {
                            "rotation": ["-query.roll * 0.5", 0, 0]
                        }
                    }
                },
                "animation.tilt_common.pitch": {
                    "loop": True,
                    "bones": {
                        "mtc_body_v2": {
                            "rotation": [0, 0, "query.pitch * 0.3"]
                        }
                    }
                },
                "animation.tilt_common.dh": {
                    "loop": True,
                    "bones": {
                        "mtc_body_v2": {
                            "position": [0, "query.dh * 0.1", 0]
                        }
                    }
                },
                "animation.tilt_common.db": {
                    "loop": True,
                    "bones": {
                        "mtc_body_v2": {
                            "position": [0, 0, "query.db * 0.1"]
                        }
                    }
                }
            }
        }

        with open(self.output_dir / "animations" / "tilt_common.animation.json", 'w') as f:
            json.dump(tilt_anim, f, indent=2)

        # Glow animation
        glow_anim = {
            "format_version": "1.8.0",
            "animations": {
                "animation.mtc_hlglow.billboard_s1": {
                    "loop": True,
                    "bones": {
                        "mtc_hlglow": {
                            "scale": "1.0"
                        }
                    }
                }
            }
        }

        with open(self.output_dir / "animations" / "mtc_hlglow.animation.json", 'w') as f:
            json.dump(glow_anim, f, indent=2)

        # Generate per-model animations
        for model in self.models:
            self._generate_model_animations(model)

    def _generate_model_animations(self, model: Dict) -> None:
        """Generate animations for a specific model."""
        name = model["name"]

        animations = {
            "format_version": "1.8.0",
            "animations": {
                f"animation.{name}.revinv": {
                    "loop": True,
                    "bones": {
                        "wiper": {"rotation": ["-query.anim_time * 120", 0, 0]}
                    }
                },
                f"animation.{name}.ani1": {
                    "loop": True,
                    "bones": {
                        "car1": {"rotation": [0, "query.anim_time * 0.5", 0]}
                    }
                },
                f"animation.{name}.ani2": {
                    "loop": True,
                    "bones": {
                        "car1": {"rotation": [0, "-query.anim_time * 0.3", 0]}
                    }
                },
                f"animation.{name}.wiper": {
                    "loop": True,
                    "bones": {
                        "wiper": {"rotation": ["math.sin(query.anim_time * 120) * 45", 0, 0]}
                    }
                },
                f"animation.{name}.open_right": {
                    "animation_length": 1.0,
                    "bones": {
                        "door_FR": {"position": [0, 0, "math.lerp(0, 16, query.anim_time)"]}
                    }
                },
                f"animation.{name}.open_left": {
                    "animation_length": 1.0,
                    "bones": {
                        "door_FL": {"position": [0, 0, "math.lerp(0, -16, query.anim_time)"]}
                    }
                },
                f"animation.{name}.close_right": {
                    "animation_length": 1.0,
                    "bones": {
                        "door_FR": {"position": [0, 0, "math.lerp(16, 0, query.anim_time)"]}
                    }
                },
                f"animation.{name}.close_left": {
                    "animation_length": 1.0,
                    "bones": {
                        "door_FL": {"position": [0, 0, "math.lerp(-16, 0, query.anim_time)"]}
                    }
                },
                f"animation.{name}.notch": {
                    "loop": True,
                    "bones": {
                        "notch": {"rotation": ["query.variant * 10", 0, 0]}
                    }
                },
                f"animation.{name}.speed_meter": {
                    "loop": True,
                    "bones": {
                        "speed_needle": {"rotation": ["query.speed * 2", 0, 0]}
                    }
                }
            }
        }

        # Add mode animations
        for i in range(1, 9):
            animations["animations"][f"animation.{name}.mode{i}"] = {
                "loop": True,
                "bones": {
                    "car1": {"rotation": [0, f"query.variant == {i} ? 1 : 0", 0]}
                }
            }

        anim_path = self.output_dir / "animations" / f"{name}.animation.json"
        with open(anim_path, 'w', encoding='utf-8') as f:
            json.dump(animations, f, indent=2)

    def _generate_animation_controllers(self) -> None:
        """Generate animation controllers."""
        # Tilt controller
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

        # Per-model controllers
        for model in self.models:
            self._generate_model_controller(model)

    def _generate_model_controller(self, model: Dict) -> None:
        """Generate animation controller for a model."""
        name = model["name"]

        controller = {
            "format_version": "1.10.0",
            "animation_controllers": {
                f"controller.animation.{name}.door": {
                    "initial_state": "closed",
                    "states": {
                        "closed": {
                            "transitions": [
                                {"open": "query.property('mtc:door_open')"}
                            ]
                        },
                        "open": {
                            "animations": ["open_left", "open_right"],
                            "transitions": [
                                {"closed": "!query.property('mtc:door_open')"}
                            ]
                        }
                    }
                },
                f"controller.animation.{name}.wiper": {
                    "initial_state": "off",
                    "states": {
                        "off": {
                            "transitions": [
                                {"on": "query.property('mtc:wiper')"}
                            ]
                        },
                        "on": {
                            "animations": ["wiper"],
                            "transitions": [
                                {"off": "!query.property('mtc:wiper')"}
                            ]
                        }
                    }
                },
                f"controller.animation.{name}.light": {
                    "initial_state": "off",
                    "states": {
                        "off": {
                            "transitions": [
                                {"on": "query.property('mtc:light')"}
                            ]
                        },
                        "on": {
                            "animations": ["mode1"],
                            "transitions": [
                                {"off": "!query.property('mtc:light')"}
                            ]
                        }
                    }
                }
            }
        }

        ctrl_path = self.output_dir / "animation_controllers" / f"{name}_controller.json"
        with open(ctrl_path, 'w', encoding='utf-8') as f:
            json.dump(controller, f, indent=2)

    def _process_textures(self) -> None:
        """Process textures and create texture sets."""
        # Copy glow textures from MTC reference (k0-k4, h0-h4 = 10 total)
        mtc_glow_textures = [
            "mtc_hlglow_s1_k0.png", "mtc_hlglow_s1_k1.png",
            "mtc_hlglow_s1_k2.png", "mtc_hlglow_s1_k3.png",
            "mtc_hlglow_s1_k4.png",
            "mtc_hlglow_s1_h0.png", "mtc_hlglow_s1_h1.png",
            "mtc_hlglow_s1_h2.png", "mtc_hlglow_s1_h3.png",
            "mtc_hlglow_s1_h4.png",
        ]

        src_dir = Path("/config/mqo_to_bedrock/mtc/TBTK4MTC3_TypeA_204_3_R/textures/entity")
        dst_dir = self.output_dir / "textures" / "entity"

        for tex in mtc_glow_textures:
            src = src_dir / tex
            if src.exists():
                shutil.copy2(src, dst_dir / tex)

        # Create texture sets for glow textures (k0-k4, h0-h4)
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
                with open(dst_dir / f"{tex_name}.texture_set.json", 'w') as f:
                    json.dump(tex_set, f, indent=2)

        # Copy MER texture
        mer_src = src_dir / "mtc_hlglow_s1_mer.png"
        if mer_src.exists():
            shutil.copy2(mer_src, dst_dir / "mtc_hlglow_s1_mer.png")

        # Process model textures (atlases already copied in _copy_geometries)
        for model in self.models:
            self._process_model_textures(model)

    def _process_model_textures(self, model: Dict) -> None:
        """Process textures for a model - individual textures copied, texture set for default."""
        name = model["name"]

        # Create texture set for the model (using atlas as default)
        if model.get("has_atlas"):
            tex_set = {
                "format_version": "1.16.100",
                "minecraft:texture_set": {
                    "color": name
                }
            }
            with open(self.output_dir / "textures" / "entity" / f"{name}.texture_set.json", 'w') as f:
                json.dump(tex_set, f, indent=2)

    def _generate_materials(self) -> None:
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

    def _generate_manifest(self) -> None:
        """Generate manifest.json."""
        manifest = {
            "format_version": 2,
            "header": {
                "name": "E231 Series MTC Pack",
                "description": "E231/E233 Series converted to MTC format",
                "uuid": str(uuid.uuid4()),
                "version": [1, 0, 0],
                "min_engine_version": [1, 16, 0]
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

    def _generate_texts(self) -> None:
        """Generate language files."""
        texts = {
            "entity.mtc:e231-1000_1r.name": "E231-1000 1R (Green Car)",
            "entity.mtc:e231-1000_2r.name": "E231-1000 2R",
            "entity.mtc:e231-1000_3r.name": "E231-1000 3R",
            "entity.mtc:e231-1000_4r.name": "E231-1000 4R (Green Car)",
            "entity.mtc:e231-1000_5r.name": "E231-1000 5R (Green Car)",
            "entity.mtc:e231-1000_6r.name": "E231-1000 6R",
            "entity.mtc:e231-1000_7r.name": "E231-1000 7R",
            "entity.mtc:e231-1000_8r.name": "E231-1000 8R",
            "entity.mtc:e231-1000_9r.name": "E231-1000 9R",
            "entity.mtc:e231-1000_10r.name": "E231-1000 10R",
            "entity.mtc:e231-1000_11r.name": "E231-1000 11R",
            "entity.mtc:e231-1000_12r.name": "E231-1000 12R",
            "entity.mtc:e231-1000_13r.name": "E231-1000 13R",
            "entity.mtc:e231-1000_14r.name": "E231-1000 14R",
            "entity.mtc:e231-1000_15r.name": "E231-1000 15R",
            "entity.mtc:e233-3000_1r.name": "E233-3000 1R",
            "entity.mtc:e233-3000_es.name": "E233-3000 Es",
            "entity.mtc:e233-3000_2r.name": "E233-3000 2R",
            "entity.mtc:e233-3000_3r.name": "E233-3000 3R",
            "entity.mtc:e233-3000_4r.name": "E233-3000 4R",
            "entity.mtc:e233-3000_6r.name": "E233-3000 6R",
            "entity.mtc:e233-3000_7r.name": "E233-3000 7R",
            "entity.mtc:e233-3000_8r.name": "E233-3000 8R",
            "entity.mtc:e233-3000_11r.name": "E233-3000 11R",
            "entity.mtc:e233-3000_12r.name": "E233-3000 12R",
            "entity.mtc:e233-3000_13r.name": "E233-3000 13R",
            "entity.mtc:e233-3000_14r.name": "E233-3000 14R",
            "entity.mtc:dt61b_bogie.name": "DT61B Bogie",
            "entity.mtc:dt61b_g_bogie.name": "DT61B_G Bogie",
            "entity.mtc:dt71bbogie.name": "DT71B Bogie",
        }

        with open(self.output_dir / "texts" / "en_US.lang", 'w', encoding='utf-8') as f:
            for key, value in texts.items():
                f.write(f"{key}={value}\n")

        # Japanese language file
        texts_ja = {
            "entity.mtc:e231-1000_1r.name": "E231-1000 1R（グリーン車）",
            "entity.mtc:e231-1000_2r.name": "E231-1000 2R",
            "entity.mtc:e231-1000_3r.name": "E231-1000 3R",
            "entity.mtc:e231-1000_4r.name": "E231-1000 4R（グリーン車）",
            "entity.mtc:e231-1000_5r.name": "E231-1000 5R（グリーン車）",
            "entity.mtc:e231-1000_6r.name": "E231-1000 6R",
            "entity.mtc:e231-1000_7r.name": "E231-1000 7R",
            "entity.mtc:e231-1000_8r.name": "E231-1000 8R",
            "entity.mtc:e231-1000_9r.name": "E231-1000 9R",
            "entity.mtc:e231-1000_10r.name": "E231-1000 10R",
            "entity.mtc:e231-1000_11r.name": "E231-1000 11R",
            "entity.mtc:e231-1000_12r.name": "E231-1000 12R",
            "entity.mtc:e231-1000_13r.name": "E231-1000 13R",
            "entity.mtc:e231-1000_14r.name": "E231-1000 14R",
            "entity.mtc:e231-1000_15r.name": "E231-1000 15R",
            "entity.mtc:e233-3000_1r.name": "E233-3000 1R",
            "entity.mtc:e233-3000_es.name": "E233-3000 Es",
        }

        with open(self.output_dir / "texts" / "ja_JP.lang", 'w', encoding='utf-8') as f:
            for key, value in texts_ja.items():
                f.write(f"{key}={value}\n")

    def _make_entity_id(self, name: str) -> str:
        """Convert model name to entity identifier."""
        return f"mtc:{name.lower().replace('-', '_')}"

    def _make_geo_id(self, name: str) -> str:
        """Convert model name to geometry identifier."""
        return f"geometry.{name.lower().replace('-', '_')}"


# =============================================================================
# Main
# =============================================================================

def main():
    source = "/config/mqo_to_bedrock/batch_output"
    output = "/config/mqo_to_bedrock/mtc_e231_output"

    generator = MTCGenerator(source, output)
    generator.generate()

    print("\n✅ MTC conversion complete!")
    print(f"   Output: {output}")
    print("\nNext steps:")
    print("   1. Copy to Minecraft resource_packs folder")
    print("   2. Enable in world settings")
    print("   3. Use /summon mtc:e231_1000_1r to spawn")


if __name__ == "__main__":
    main()