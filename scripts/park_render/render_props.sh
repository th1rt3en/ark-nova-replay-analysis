#!/bin/bash
# Render every park prop at the yaw its place needs (props_places.json), then pack them:
#   bash render_props.sh && python3 pack_props.py out_props props_places.json ../../web <version>
# The scene of a prop is NAME in scene_props.py (picnic_table, bench_iron, ...); the sprite name is <scene>__<place>.
cd "$(dirname "$0")"; mkdir -p out_props
python3 - <<'PY' | xargs -P 2 -L 1 sh -c 'python3 scene_props.py $0 $1 out_props/$2 16'
import json
for it in {i['sprite']: i for i in json.load(open('props_places.json'))}.values():
    print(it['sprite'].split('__')[0], it['yaw'], it['sprite'])
PY
