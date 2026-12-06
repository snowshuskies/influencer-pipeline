#!/bin/sh
# dev only: stands in for blender.exe on Linux (uses the pip "bpy" module)
# args: --background --factory-startup --python SCRIPT -- ...
script="$4"; shift 4
exec /tmp/bvenv/bin/python -u "$script" "$@"
