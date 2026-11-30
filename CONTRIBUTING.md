# Contributing to RTM to Minecraft Bedrock mcaddon Converter

## Adding Support for New Train Packs

1. Place the RTM pack as a ZIP file
2. Run the conversion pipeline:
   ```bash
   python3 rtm_to_mcaddon.py /path/to/pack.zip -n "TrainName"
   ```
3. Test the generated mcaddon in Minecraft Bedrock
4. Report issues with specific train packs

## Supported Train Types

- [x] E231 Series (JR East Commuter)
- [x] E233 Series (JR East)
- [ ] [Add new train series]

## Extending the Converter

### Adding New Train Series

1. Add model configurations to `MODELS` in `create_bp_and_enhance_rp.py`
2. Add rollsign destinations to the appropriate destination list
3. Add train number digit mappings
4. Update the MTC render controller if needed

### Adding New Features

- **Doors**: Use door animations with `v.door_left` / `v.door_right` variables
- **Pantographs**: Use pantograph animations with sigmoid interpolation
- **Lights**: Use headlight glow texture arrays (k0-k4, h0-h4)
- **Rollsigns**: Use `e231_rollsign` animation and `rollsign` texture
- **Train Numbers**: Use `train_number` animation and digit textures

## Testing

Before submitting changes, verify:

- [ ] Generated mcaddon installs without errors
- [ ] All models load correctly
- [ ] Textures resolve properly
- [ ] Animations don't error
- [ ] Render controllers are applied

## Code Style

- Python 3.10+
- JSON with proper formatting
- No absolute paths in output
- Use descriptive variable names

## Pull Request Checklist

- [ ] Tested with multiple train packs
- [ ] Documentation updated
- [ ] No hardcoded train-specific values (except in MODELS)
- [ ] All generated files are valid JSON