# RTM to Minecraft Bedrock mcaddon Converter

Convert RTM (Real Train Mod) train packs for Minecraft Java Edition into Minecraft Bedrock Edition mcaddon packages compatible with the **MTC (Miniature Train Community)** standard.

## Overview

This project converts RTM train models (MQO format) into Bedrock-compatible polymeshes using the Meshy conversion pipeline, then packages them as MTC-standard resource packs and behavior packs for Minecraft Bedrock.

## Pipeline

1. **MQO → OBJ → Bedrock Geometry**: Convert Metasequoia MQO files to Meshy-compatible geo.json, preserving UVs, materials, and textures
2. **MTC Standard**: Generate complete MTC-format resource pack with:
   - Entity definitions with proper geometry identifiers
   - Render controllers (phantom distance culling, headlight glow texture arrays)
   - Animations (doors, wipers, pantographs, tilt, headlights)
   - Animation controllers with pre_animation scripts
   - Texture sets and materials
3. **Behavior Pack**: Create entity spawn definitions with rideable seats, collision boxes, and variant switching
4. **mcaddon Packaging**: Package RP + BP as installable .mcaddon file

## Supported Features

| Feature | Status |
|---------|--------|
| MQO parsing (materials, objects, vertices, faces, UVs) | ✅ |
| Texture resolution with fuzzy matching | ✅ |
| MTC render controllers | ✅ |
| Animation system (door, wiper, pantograph, notch, speed) | ✅ |
| Headlight/tunnel glow texture arrays (k0-k4, h0-h4) | ✅ |
| Rollsign/destination signs (80+ destinations) | ✅ |
| Train number displays (thousands/hundreds/tens/ones/English) | ✅ |
| Behavior pack with entity spawning | ✅ |
| Rideable train with seats | ✅ |
| mcaddon packaging | ✅ |

## Usage

### Convert an RTM Pack

```bash
python3 rtm_to_mcaddon.py "/path/to/train_pack.zip" -n "MyTrainPack"
```

Or point to an extracted directory:

```bash
python3 rtm_to_mcaddon.py "/path/to/extracted_train_pack" -n "MyTrainPack"
```

### Output Structure

```
output_mcaddon/
├── MyTrainPack.mcaddon          # Installable mcaddon file
├── resource_pack/                # MTC-standard resource pack
│   ├── manifest.json
│   ├── models/entity/*.geo.json
│   ├── entity/*.entity.json
│   ├── animations/*.animation.json
│   ├── animation_controllers/*.json
│   ├── render_controllers/*.rc.json
│   ├── textures/entity/*.png
│   ├── textures/entity/*.texture_set.json
│   ├── materials/entity.material
│   └── texts/*.lang
└── behavior_pack/                # Behavior pack
    ├── manifest.json
    ├── entity/*.entity.json
    └── spawn_rules/*.spawn_rules.json
```

## MTC Standard Compatibility

This converter produces output compatible with the **MTC (Miniature Train Community)** standard, including:

- `phantom` render controller with distance culling (`< 64.0`)
- `mtc_hlglow` render controller with 10-texture array for headlight glow
- Tilt common animations for track banking
- Variant-based car switching (1-15 for cars)
- Mark variant system for headlight/tail light states

## File Format Notes

### MQO Parser
Handles Metasequoia MQO format with:
- Space-separated material colors `col(r g b a)`
- Multi-line object blocks with brace matching
- Vertex/face/UV block parsing with indentation support
- Windows path resolution with fuzzy matching (underscore insertion)

### Render Controllers
Generated render controllers follow MTC conventions:
- `controller.render.phantom` - base rendering with distance culling
- `controller.render.mtc_hlglow_s1` - headlight glow with texture array

### Animation Controllers
- `tilt_common` - track tilt (roll/pitch/dh/db) shared across all cars
- Per-model controllers for doors, wipers, lights
- Pre_animation scripts with variable interpolation

## License

MIT

## Author

Created by Claude Code (Anthropic) with assistance from MTC and haifu train pack references.