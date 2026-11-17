#!/usr/bin/env bash
# Create environment.yml and activate ece253-ocr first. New output directories are required.
set -euo pipefail
DATA=${1:-data/synthetic/l1_repro}
ROOT=${2:-results/L1_repro}
CONFIG_DIR=${3:-$ROOT/configs}
if [[ -e "$ROOT/dev_grid/results.csv" || -e "$CONFIG_DIR/l1_frozen.json" ]]; then
  echo 'Choose new result/config directories; frozen experiments are immutable.' >&2
  exit 1
fi
mkdir -p "$ROOT" "$CONFIG_DIR"
python -m ocr253.lowlight_synth --out "$DATA"
python -m ocr253.lowlight_experiment prepare --data "$DATA" --out "$CONFIG_DIR" > "$ROOT/calibration.log"
python -u -m ocr253.run --manifest "$DATA/dev.csv" --methods-config "$CONFIG_DIR/l1_dev_grid.json" --out "$ROOT/dev_grid" --no-save-images > "$ROOT/dev_grid.log" 2>&1
python -m ocr253.lowlight_experiment freeze --results "$ROOT/dev_grid/results.csv" --config-dir "$CONFIG_DIR" --out "$CONFIG_DIR/l1_frozen.json" > "$ROOT/freeze.log"
python - "$CONFIG_DIR" <<'PY'
import json,sys
from pathlib import Path
out=Path(sys.argv[1])
cfg=json.loads(Path('configs/ocr_pilot.json').read_text())
cfg['config_vars']={'thresholding_method':'2','thresholding_kfactor':'0.34'}
(out/'l1_native_ocr.json').write_text(json.dumps(cfg,indent=2))
(out/'l1_native_control.json').write_text(json.dumps({'methods':[{'label':'Native_Sauvola','method':'untreated','params':{}}]},indent=2))
PY
for SPLIT in dev holdout; do
  RUN=$SPLIT
  if [[ "$SPLIT" == dev ]]; then RUN=dev_final; fi
  python -u -m ocr253.run --manifest "$DATA/$SPLIT.csv" --methods-config "$CONFIG_DIR/l1_frozen.json" --out "$ROOT/$RUN" > "$ROOT/$RUN.log" 2>&1
  python -u -m ocr253.run --manifest "$DATA/$SPLIT.csv" --methods-config "$CONFIG_DIR/l1_native_control.json" --ocr-config "$CONFIG_DIR/l1_native_ocr.json" --out "$ROOT/native_$SPLIT" --no-save-images > "$ROOT/native_$SPLIT.log" 2>&1
done
python -u -m ocr253.lowlight_analysis timing --data "$DATA" --config "$CONFIG_DIR/l1_frozen.json" --root "$ROOT" > "$ROOT/timing.log" 2>&1
python -m ocr253.lowlight_analysis analyze --data "$DATA" --config "$CONFIG_DIR/l1_frozen.json" --root "$ROOT" > "$ROOT/analysis.log" 2>&1
python -m ocr253.lowlight_presentation --root "$ROOT" --config "$CONFIG_DIR/l1_frozen.json"
