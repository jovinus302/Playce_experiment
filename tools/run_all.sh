#!/usr/bin/env bash
# 표본 선택부터 활동·평가표까지 한 번에 (Stage 3 피드백 제외: 실험자 표시가 필요).
# 사용: bash tools/run_all.sh [run 이름]   (중간에 멈추면 다시 실행: 추출은 캐시로 이어 간다)
set -euo pipefail
RUN=${1:-main}
export PYTHONIOENCODING=utf-8
cd "$(dirname "$0")/.."
step() { echo; echo "=== $(date +%H:%M:%S) $*"; }

if [ ! -f samples/manifest.resolved.json ] || [ samples/manifest.csv -nt samples/manifest.resolved.json ]; then
  step prepare; python -I exp/prepare.py prepare samples/manifest.csv samples/ | tail -1
fi
step "extract stage1";  python -I exp/run.py extract --stage 1 --run "$RUN" --workers 6
step "cross stage1";    python -I exp/run.py crosscontext --stage 1 --run "$RUN"
step "extract stage2";  python -I exp/run.py extract --stage 2 --run "$RUN" --workers 6
step "cross stage2";    python -I exp/run.py crosscontext --stage 2 --run "$RUN"
step "activities";      python -I exp/run.py activities --condition A --stage 0 --run "$RUN"
python -I exp/run.py activities --condition P --stage 1 --run "$RUN"
python -I exp/run.py activities --condition P --stage 2 --run "$RUN"
python -I exp/run.py activities --condition C --stage 2 --run "$RUN"
python -I exp/run.py activities --condition B --stage 2 --run "$RUN"
python -I exp/run.py activities --condition P --stage 2 --continuity --run "$RUN"
step evalsheets; python -I exp/run.py evalsheets --run "$RUN"
step stats;      python -I exp/run.py stats --run "$RUN"
step done
