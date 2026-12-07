# Playce 먹이기 전후 비교 실험

사용자가 직접 고른 사진·메모·스크린샷을 에이전트에게 먹였을 때 이해와 자율 활동이 달라지는지 비교하는 앱 밖 실험 스크립트다. playce 서버와 분리되어 있고, ACE·PDE는 쓰지 않는다.

- 설계: [docs/feeding-experiment-design.md](docs/feeding-experiment-design.md)
- 리뷰: [docs/design-review-2026-12-07.md](docs/design-review-2026-12-07.md)
- 기술축·부족한 부분·리뷰 반영 상태: [docs/tech-axis.md](docs/tech-axis.md)

> **개인 데이터는 커밋하지 않는다.** `samples/`(사진·메모·매니페스트)와 `runs/`(추출 결과·메모리·활동 결과)는 `.gitignore`로 막혀 있다. 이 저장소는 public이다.

## 준비

Python 3.12, Pillow, 로그인된 claude CLI가 필요하다. 모델은 `PLAYCE_EXP_MODEL`(기본 `opus`)로 모든 조건에 똑같이 쓴다.

```
python -I tests/test_offline.py                 # 가짜 모델로 전체 단계 점검
python -I tools/probe_image_input.py            # 합성 이미지로 이미지 입력 경로 확인
```

## 순서

```
# 1) 후보 목록(이미지는 열지 않음) → samples/manifest.csv 에 고른 항목 기입
python -I exp/prepare.py candidates "<Takeout 폴더>" samples/
python -I exp/prepare.py prepare samples/manifest.csv samples/

# 2) 보내기 전 확인: 무엇을 어디로 보내는지 목록만 출력
PLAYCE_EXP_DRY_RUN=1 python -I exp/run.py extract --stage 1

# 3) Step 1~3: 추출·누적·교차 맥락
python -I exp/run.py extract --stage 1
python -I exp/run.py crosscontext --stage 1
python -I exp/run.py extract --stage 2
python -I exp/run.py crosscontext --stage 2

# 4) Step 4: 조건별 활동 (각 3회)
python -I exp/run.py activities --condition A --stage 0
python -I exp/run.py activities --condition P --stage 1
python -I exp/run.py activities --condition P --stage 2
python -I exp/run.py activities --condition B --stage 2
python -I exp/run.py activities --condition C --stage 2
python -I exp/run.py activities --condition P --stage 2 --continuity   # P1

# 5) 피드백(Stage 3)과 평가
python -I exp/run.py feedback samples/feedback.csv
python -I exp/run.py activities --condition P --stage 3
python -I exp/run.py evalsheets
python -I exp/run.py stats
```

`samples/manifest.csv` 열: `id,source,file,captured_at,note` (source는 gallery·note·scrap, note는 정답 비교용 한 줄이며 모델에 넣지 않는다).
