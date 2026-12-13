#!/usr/bin/env bash
set -euo pipefail
scene="$SCENE_DIR"
test ! -e "$WORK_DIR"
mkdir -p "$WORK_DIR/logs" "$WORK_DIR/outputs"
python3 /opt/splat/scripts/patch_torch_cpp_extension.py
python3 /opt/splat/scripts/patch_nerfstudio_checkpoint.py
source /opt/splat/bin/pipeline_common.sh
source /opt/splat/bin/nerfstudio_command_helpers.sh
source /opt/splat/bin/nerfstudio_output_helpers.sh
source /opt/splat/bin/nerfstudio_training_helpers.sh
source /opt/splat/bin/nerfstudio_export_helpers.sh
# Keep the maintained training, evaluation and export phase owners; reuse their native CLI.
run_nerfstudio_entrypoint() {
 local module="$2"; shift 2
 python3 /opt/splat/runtime/shared_cached_entrypoint.py "$module" "$@"
}
nvidia-smi --query-gpu=timestamp,uuid,utilization.gpu,memory.used --format=csv -l 2 > "$WORK_DIR/logs/training-device.csv" &
monitor=$!
trap 'kill "$monitor" 2>/dev/null || true; wait "$monitor" 2>/dev/null || true' EXIT
python3 -u /opt/splat/runtime/stage_training_inputs.py
python3 -u - <<'READY'
import hashlib,json,os
from pathlib import Path
import torch
from ingestion.workflows.splat_execution_budget import container_cpu_budget
scene=Path(os.environ['SCENE_DIR']);work=Path(os.environ['WORK_DIR']);model=scene/os.environ['TRAIN_MODEL_RELATIVE'];ready=model.parent
assert json.loads((ready/'camera-registration.json').read_text())['status']=='registration_screen_passed'
assert json.loads((ready/'trainer-parser-ready.json').read_text())['status']=='native_training_input_ready'
cache=json.loads((ready/'full-cache-ready.json').read_text());assert cache['status']=='training_image_cache_qualified_without_gpu_or_page_locking'
assert cache['training_ram_budget_bytes']<int(os.environ['TRAIN_HOST_MEMORY_BYTES'])
proof=json.loads(os.environ['SPLAT_INPUT_MODEL_HASHES_JSON'])
for name,record in proof.items():
 digest=hashlib.sha256()
 with (model/name).open('rb') as stream:
  while chunk:=stream.read(8*1024*1024):digest.update(chunk)
 assert digest.hexdigest()==record['sha256']
root=Path('/workspace/video-splat-20261113-modelcache');assert json.loads((root/'training-metrics-ready.json').read_text())['status']=='lpips_evaluation_ready_without_gpu'
assert torch.cuda.is_available()
assert torch.cuda.device_count()==1
assert torch.cuda.get_device_properties(0).total_memory>=int(os.environ['MIN_GPU_MEMORY_MIB'])*2**20
from gsplat_extension import check_forward_backward,load_qualified_extension
library=load_qualified_extension()
import gsplat
check_forward_backward()
result={'container_cpu_budget':container_cpu_budget(),'torch_threads':torch.get_num_threads(),'gpu_memory_mib':torch.cuda.get_device_properties(0).total_memory/2**20,'allocator_configuration':os.environ.get('PYTORCH_CUDA_ALLOC_CONF'),'status':'gpu_forward_backward_passed','device':torch.cuda.get_device_name(0),'capability':list(torch.cuda.get_device_capability(0)),'torch':torch.__version__,'gsplat':gsplat.__version__,'extension_sha256':hashlib.sha256(library.read_bytes()).hexdigest(),'requested_training_steps':int(os.environ['REQUESTED_TRAINING_STEPS']),'training_views':cache['training_views'],'evaluation_views':cache['evaluation_views'],'camera_optimizer':os.environ['CAMERA_OPTIMIZER_MODE'],'image_cache':'cpu_uint8','colmap_model':str(model),'input_model_files':json.loads(os.environ['SPLAT_INPUT_MODEL_HASHES_JSON'])}
(work/'native-gpu-ready.json').write_text(json.dumps(result,indent=2)+chr(10));print(json.dumps(result,indent=2),flush=True)
READY
run_nerfstudio_training "$scene" "$WORK_DIR/outputs" "$WORK_DIR/logs"
config="$WORK_DIR/outputs/$NS_EXPERIMENT_NAME/$NS_METHOD/$NS_TIMESTAMP/config.yml"
test -s "$config"
python3 - <<'CHECKPOINT'
import os,re
from pathlib import Path
w=Path(os.environ['WORK_DIR']);steps=[int(p.stem.split('-')[-1]) for p in w.rglob('step-*.ckpt')]
assert steps and max(steps)==int(os.environ['REQUESTED_TRAINING_STEPS'])-1,steps
CHECKPOINT
python3 /opt/splat/runtime/select_live_final_checkpoint.py "$config" "$((REQUESTED_TRAINING_STEPS - 1))" "$REQUESTED_TRAINING_STEPS"
run_nerfstudio_entrypoint ns-eval nerfstudio.scripts.eval --load-config "$config" --output-path "$WORK_DIR/metrics.json" --render-output-path "$WORK_DIR/renders" 2>&1 | tee "$WORK_DIR/logs/eval.log"
export_nerfstudio_artifacts "$WORK_DIR/outputs" "$WORK_DIR"
python3 -u - <<'VERIFY'
import hashlib,json,math,os
from pathlib import Path
def file_sha(path):
 digest=hashlib.sha256()
 with path.open('rb') as stream:
  while chunk:=stream.read(8*1024*1024):digest.update(chunk)
 return digest.hexdigest()
w=Path(os.environ['WORK_DIR']);metrics=json.loads((w/'metrics.json').read_text());files=list((w/'exports').glob('*.ply'));assert files and all(p.stat().st_size>0 for p in files)
assert any((w/'renders').rglob('*.png'))
assert int(Path(metrics['checkpoint']).stem.split('-')[-1])==int(os.environ['REQUESTED_TRAINING_STEPS'])-1
result={'status':'trained_evaluated_exported_unpublished','requested_steps':int(os.environ['REQUESTED_TRAINING_STEPS']),'actual_checkpoint_step':int(Path(metrics['checkpoint']).stem.split('-')[-1]),'metrics':metrics,'exports':{str(p.relative_to(w)):{'bytes':p.stat().st_size,'sha256':file_sha(p)} for p in files},'render_images':len(list((w/'renders').rglob('*.png'))),'quality':'requires_visual_review','dagster_execution':'native_worker_qualification_only'}
(w/'result.json').write_text(json.dumps(result,indent=2)+chr(10));print(json.dumps(result,indent=2),flush=True)
VERIFY
