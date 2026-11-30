#!/usr/bin/env python3
"""
Create Behavior Pack and enhance Resource Pack for E231/E233 MTC conversion
"""
import json
import os
import shutil
from pathlib import Path

# Model configurations based on RTM data
MODELS = {
    # E231-1000 series (15 cars)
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

    # E233-3000 series (15 cars + Es)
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

    # Bogies
    "DT61B_bogie": {"type": "bogie", "series": "E231-1000", "bogie": "DT61B"},
    "DT61B_G_bogie": {"type": "bogie", "series": "E231-1000", "bogie": "DT61B_G"},
    "DT71Bbogie": {"type": "bogie", "series": "E233-3000", "bogie": "DT71B"},
}

# Rollsign destinations for E231-1000 (from RTM)
ROLLSIGN_DESTINATIONS_E231 = [
    "null", "回送", "試運転", "東海道線", "沼津", "伊東", "熱海", "小田原", "国府津",
    "平塚", "品川", "東京", "快速アクティー 熱海", "快速アクティー 小田原", "快速アクティー 東京",
    "通勤快速 小田原", "山北", "高崎線", "上野", "籠原", "深谷", "高崎", "前橋", "新前橋",
    "快速アーバン 上野", "快速アーバン 籠原", "快速アーバン 高崎", "快速アーバン 前橋",
    "通勤快速 上野", "通勤快速 前橋", "横川", "宇都宮線", "黒磯", "宇都宮", "小金井", "古河",
    "快速ラビット 宇都宮", "快速ラビット 小金井", "快速ラビット 上野", "通勤快速 上野",
    "通勤快速 宇都宮", "通勤快速 黒磯", "湘南新宿ライン", "逗子", "大船", "新宿", "池袋",
    "大宮", "新宿経由 逗子", "新宿経由 大船", "新宿経由 池袋", "新宿経由 大宮",
    "新宿経由 沼津", "新宿経由 熱海", "新宿経由 小田原", "新宿経由 国府津", "新宿経由 平塚",
    "新宿経由 籠原", "新宿経由 高崎", "新宿経由 前橋", "新宿経由 新前橋", "新宿経由 黒磯",
    "新宿経由 宇都宮", "新宿経由 小金井", "新宿経由 古河", "快速 逗子", "快速 平塚",
    "快速 国府津", "快速 小田原", "快速 籠原", "快速 高崎", "快速 前橋", "快速 宇都宮",
    "特別快速 小田原", "特別快速 高崎", "上野東京ライン", "上野経由 東京", "上野経由 品川",
    "上野経由 沼津", "上野経由 熱海", "上野経由 小田原", "上野経由 国府津", "上野経由 平塚",
    "東京経由 大宮", "東京経由 籠原", "東京経由 高崎", "東京経由 前橋", "東京経由 新前橋",
    "東京経由 宇都宮", "東京経由 小金井", "東京経由 黒磯"
]

# Train number display: 0-9 for each digit, null, Y/E/M for English
TRAIN_NUM_DIGITS = ["null", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9"]
TRAIN_NUM_ENGLISH = ["null", "Y", "E", "M"]

BP_DIR = Path("/config/mqo_to_bedrock/mtc_e231_bp")
RP_DIR = Path("/config/mqo_to_bedrock/mtc_e231_output")

def create_bp_manifest():
    """Create behavior pack manifest"""
    manifest = {
        "format_version": 2,
        "header": {
            "name": "MTC E231/E233 Series Behavior Pack",
            "description": "Behavior pack for E231-1000 and E233-3000 series trains converted to MTC standard",
            "uuid": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
            "version": [1, 0, 0],
            "min_engine_version": [1, 21, 0]
        },
        "modules": [
            {
                "type": "data",
                "uuid": "b2c3d4e5-f6a7-8901-bcde-f23456789012",
                "version": [1, 0, 0]
            }
        ],
        "dependencies": [
            {
                "uuid": "c3d4e5f6-a7b8-9012-cdef-345678901234",
                "version": [1, 0, 0]
            }
        ]
    }
    with open(BP_DIR / "manifest.json", "w") as f:
        json.dump(manifest, f, indent=2)

def create_rp_manifest():
    """Update resource pack manifest with matching UUID"""
    manifest = {
        "format_version": 2,
        "header": {
            "name": "MTC E231/E233 Series Resource Pack",
            "description": "Resource pack for E231-1000 and E233-3000 series trains converted to MTC standard",
            "uuid": "c3d4e5f6-a7b8-9012-cdef-345678901234",
            "version": [1, 0, 0],
            "min_engine_version": [1, 21, 0]
        },
        "modules": [
            {
                "type": "resources",
                "uuid": "d4e5f6a7-b8c9-0123-defa-456789012345",
                "version": [1, 0, 0]
            }
        ]
    }
    with open(RP_DIR / "manifest.json", "w") as f:
        json.dump(manifest, f, indent=2)

def create_entity_behavior(model_name, model_info):
    """Create behavior pack entity definition"""
    identifier = f"mtc:{model_name.lower().replace('-', '_')}"

    # Determine variant value (1-15 for cars, 16-18 for bogies, 19 for Es)
    variant_map = {}
    for i, (name, info) in enumerate(MODELS.items()):
        if info["type"] == "bogie":
            variant_map[name] = 16 + list(MODELS.keys()).index(name) - 15
        elif info["type"] == "Es":
            variant_map[name] = 19
        else:
            variant_map[name] = info["car_num"]

    variant = variant_map.get(model_name, 1)

    # Car type determines physics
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
                "minecraft:movement.basic": {} if not is_bogie else None,
                "minecraft:navigation.generic": {
                    "can_path_over_water": True,
                    "can_open_doors": False,
                    "avoid_damage_blocks": True,
                    "avoid_portals": True,
                    "can_walk_in_lava": False
                } if not is_bogie else None,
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
                        "component_groups": [f"mtc:variant_{variant}"]
                    }
                }
            }
        }
    }

    # Remove None components
    entity["minecraft:entity"]["components"] = {k: v for k, v in entity["minecraft:entity"]["components"].items() if v is not None}

    # Add variant component groups
    for name, info in MODELS.items():
        if info["type"] != "bogie" and info["type"] != "Es":
            v = info["car_num"]
            entity["minecraft:entity"]["component_groups"][f"mtc:variant_{v}"] = {
                "minecraft:variant": {"value": v}
            }

    # Add variant events for car switching
    for name, info in MODELS.items():
        if info["type"] != "bogie" and info["type"] != "Es":
            v = info["car_num"]
            remove_list = [f"mtc:variant_{info['car_num']}" for info in MODELS.values() if info["type"] not in ["bogie", "Es"] and info["car_num"] != v]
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

    # Write entity file
    safe_name = model_name.replace("-", "_").replace(".", "_")
    with open(BP_DIR / "entity" / f"{safe_name}.entity.json", "w") as f:
        json.dump(entity, f, indent=2)

def create_spawn_rules(model_name, model_info):
    """Create spawn rules for entity"""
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

    with open(BP_DIR / "spawn_rules" / f"{safe_name}.spawn_rules.json", "w") as f:
        json.dump(spawn_rule, f, indent=2)

def enhance_resource_pack():
    """Enhance resource pack with rollsign and train number animations"""

    # Create rollsign animation for E231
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

    # Create train number display animations
    # Each digit (thousands, hundreds, tens, ones) + English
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

    # Write animation files
    with open(RP_DIR / "animations" / "e231_rollsign.animation.json", "w") as f:
        json.dump(rollsign_anim, f, indent=2)

    with open(RP_DIR / "animations" / "e231_train_number.animation.json", "w") as f:
        json.dump(train_num_anim, f, indent=2)

    # Create animation controllers for rollsign and train number
    rollsign_controller = {
        "format_version": "1.10.0",
        "animation_controllers": {
            "controller.animation.e231.rollsign": {
                "initial_state": "default",
                "states": {
                    "default": {
                        "animations": ["rollsign"],
                        "transitions": [
                            {"rollsign_active": "query.variant > 0"}
                        ]
                    },
                    "rollsign_active": {
                        "animations": ["rollsign"],
                        "transitions": [
                            {"default": "query.variant == 0"}
                        ]
                    }
                }
            }
        }
    }

    train_num_controller = {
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

    with open(RP_DIR / "animation_controllers" / "e231_rollsign_controller.json", "w") as f:
        json.dump(rollsign_controller, f, indent=2)

    with open(RP_DIR / "animation_controllers" / "e231_train_number_controller.json", "w") as f:
        json.dump(train_num_controller, f, indent=2)

    # Create rollsign texture (atlas mapping for 80+ destinations)
    # This creates a texture_set.json that maps variant to UV coordinates
    rollsign_texture_set = {
        "textures": {
            "default": "textures/entity/e231_rollsign"
        }
    }

    with open(RP_DIR / "textures" / "entity" / "e231_rollsign.texture_set.json", "w") as f:
        json.dump(rollsign_texture_set, f, indent=2)

    # Create train number texture sets
    for digit_name in ["num_1000", "num_100", "num_10", "num_1", "num_english"]:
        tex_set = {
            "textures": {
                "default": f"textures/entity/e231_{digit_name}"
            }
        }
        with open(RP_DIR / "textures" / "entity" / f"e231_{digit_name}.texture_set.json", "w") as f:
            json.dump(tex_set, f, indent=2)

def update_entity_files_with_rollsign():
    """Update entity files to include rollsign and train number animations"""
    for model_name in MODELS:
        if MODELS[model_name]["type"] in ["bogie", "Es"]:
            continue

        entity_file = RP_DIR / "entity" / f"{model_name}.entity.json"
        if not entity_file.exists():
            continue

        with open(entity_file, "r") as f:
            entity = json.load(f)

        desc = entity["minecraft:client_entity"]["description"]

        # Add rollsign and train number animations
        desc["animations"]["rollsign"] = "animation.e231.rollsign"
        desc["animations"]["train_number"] = "animation.e231.train_number"
        desc["animations"]["rollsign_controller"] = "controller.animation.e231.rollsign"
        desc["animations"]["train_number_controller"] = "controller.animation.e231.train_number"

        # Add to animate list
        if "scripts" not in desc:
            desc["scripts"] = {}
        if "animate" not in desc["scripts"]:
            desc["scripts"]["animate"] = []

        animate = desc["scripts"]["animate"]
        if "rollsign_controller" not in animate:
            animate.append("rollsign_controller")
        if "train_number_controller" not in animate:
            animate.append("train_number_controller")

        # Add rollsign and train number textures
        desc["textures"]["rollsign"] = "textures/entity/e231_rollsign"
        desc["textures"]["num_1000"] = "textures/entity/e231_num_1000"
        desc["textures"]["num_100"] = "textures/entity/e231_num_100"
        desc["textures"]["num_10"] = "textures/entity/e231_num_10"
        desc["textures"]["num_1"] = "textures/entity/e231_num_1"
        desc["textures"]["num_english"] = "textures/entity/e231_num_english"

        # Add rollsign geometry (if not present)
        if "rollsign" not in desc["geometry"]:
            desc["geometry"]["rollsign"] = "geometry.e231_rollsign"

        with open(entity_file, "w") as f:
            json.dump(entity, f, indent=2)

def create_rollsign_geometry():
    """Create geometry for rollsign (simple plane)"""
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
    with open(RP_DIR / "models" / "entity" / "e231_rollsign.geo.json", "w") as f:
        json.dump(geo, f, indent=2)

    # Train number geometries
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
        with open(RP_DIR / "models" / "entity" / f"e231_{digit_name}.geo.json", "w") as f:
            json.dump(geo, f, indent=2)

def main():
    print("Creating Behavior Pack...")
    create_bp_manifest()

    print("Updating Resource Pack manifest...")
    create_rp_manifest()

    print("Creating entity behavior definitions...")
    for model_name, model_info in MODELS.items():
        create_entity_behavior(model_name, model_info)
        create_spawn_rules(model_name, model_info)

    print("Enhancing Resource Pack with rollsign/train number...")
    create_rollsign_geometry()
    enhance_resource_pack()
    update_entity_files_with_rollsign()

    print("Done!")

if __name__ == "__main__":
    main()