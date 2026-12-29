# Optional integrations

The toolkit is complete without any of these. If one is missing, do not install it unasked and do not promise it.

| Tool | Use | How to check first |
|---|---|---|
| A character rig such as Woodplank | actors with your own rig | `vd.py rig <file>` names the adapter that fits. See [characters](characters.md). |
| MCprep (Blender add-on) | preparing an exported Minecraft world in your own Blender, then saving it as .blend for a stage with `"set": "import"` | Ask the person. The toolkit starts Blender with factory settings, so add-ons are never loaded or changed here. |
| World exporters (Mineways, jMc2Obj, ...) | an .obj of your own world for `"set": "import"` | Ask for the exported file. |
| Blender MCP server | looking at the built scene in an open Blender | Open a **copy** of `build/scene.blend`. Changes made by hand are not read back; put them into `project.json`. |
| Other Blender skills | extra mesh or rig checks | Read the help of their tools before calling them; never guess arguments. |

Worlds, skins and texture packs keep the rights of their makers. Check that the person may publish them.

## Own world as a stage

```json
{"id": "town", "set": "import", "options": {"file": "world/town.blend", "collection": "Town", "scale": 1.0, "at": [0, 0, 0], "rotate_z": 0}}
```

- One block should be one metre. Put the place where the actors stand near 0, 0, 0 with the ground at height 0.
- Textures switch to sharp pixels (`"nearest": true`).
- A .blend brings its collection or all its objects, without cameras. Scripts inside it stay off.
- Large worlds: export only what the camera sees.
