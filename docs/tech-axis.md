# 먹이기 전후 비교 실험: 기술축과 부족한 부분

2026-12-07 · 작업 기록 (확정된 결정 아님)

- **전제한 제품 정의:** Agentic Tamagotchi, "내 일상을 먹고 자라며 나를 위해 활동하는 에이전트" (12/4 회의·PDF 제안 기준, 확정 아님)
- **기준 문서:** [feeding-experiment-design.md](feeding-experiment-design.md)(원 설계), [design-review-2026-12-07.md](design-review-2026-12-07.md)(시헌 님 리뷰)
- **ACE·PDE:** 쓰지 않는다. 이 실험의 모든 인풋은 사용자가 직접 고르고 먹이는 데이터다.
- **상태 표기:** 이 문서의 "구현됨"은 앱이 아니라 이 저장소의 실험 스크립트 기준이다. 실제 모델로는 아직 한 번도 돌리지 않았으므로(아래 3장), 결과 품질은 전부 "피지빌리티 확인 중"이다.

## 1. 기술축

### 1.1 컨텍스트 엔진

| 기술 요소 | 인풋 데이터 | 하는 일 | 코드 | 실제 모델 확인 |
| --- | --- | --- | --- | --- |
| 데이터 준비 | 갤러리 사진·스크린샷(JPEG/PNG), 메모(.txt) | 긴 변 1600px 재인코딩으로 EXIF·GPS 제거, 시각 보정(EXIF → 사이드카 → 파일 시각) | 구현됨 `exp/prepare.py` | 해당 없음 (로컬) |
| 동일 이벤트 묶기 | 사진 촬영 시각, 좌표(로컬에서만 사용) | 3시간·1km 이내 사진을 한 이벤트로 묶음 (가정) | 구현됨 `prepare.assign_events` | 해당 없음 (로컬) |
| 멀티모달 추출 | 준비된 항목 1개 | observed / user_stated / inferred claim + evidence + confidence | 구현됨 `run.py extract` | 피지빌리티 확인 중 (이미지 입력 경로 미검증) |
| 스키마 규칙 강제 | 추출 결과 | user_stated는 메모만, preference·intent·relationship은 observed 금지, observed는 0.8 이상 (모두 가정). 고친 내역은 `errors.md` | 구현됨 `run.validate` | 해당 없음 (로컬) |
| 교차 맥락 이해 | Stage까지의 레코드 전체 + 메모리 | 서로 다른 레코드 2개 이상을 잇는 관계와 가설. 같은 이벤트끼리만 이은 것은 버림 | 구현됨 `run.py crosscontext` | 피지빌리티 확인 중 |

### 1.2 컨텍스트 엔진 ↔ 에이전트 엔진 경계: 메모리

| 기술 요소 | 하는 일 | 코드 | 실제 모델 확인 |
| --- | --- | --- | --- |
| User Context Memory | `memory_item`·`memory_evidence`(SQLite). claim마다 new / reinforce / contradict / ignore를 LLM이 고르고 코드가 적용 | 구현됨 `exp/memory.py` | 판단 품질은 피지빌리티 확인 중 |
| 강도 계산 | 독립 이벤트 수, 소스 다양성, 사용자 진술, 피드백으로 계산 (공식은 가정, `memory.py` 상단) | 구현됨 | 해당 없음 |
| 변경 이력 | 상충 시 지우지 않고 `status=contradicted` + `memory_history` | 구현됨 | 해당 없음 |
| Agent Activity Memory | 활동 결과를 `activity` 테이블에 따로 저장. User Context Memory의 근거로는 쓰지 않음 | 구현됨 | 해당 없음 |
| User Feedback | 맞음·틀림 표시를 근거로 기록, 틀림은 contradicted | 구현됨 `run.py feedback` | 해당 없음 |
| Stage 스냅숏 | `snapshots/stage{0..3}.json` (항목 + 교차 관계) | 구현됨 | 해당 없음 |

### 1.3 에이전트 엔진

| 기술 요소 | 하는 일 | 코드 | 실제 모델 확인 |
| --- | --- | --- | --- |
| 활동 후보 생성 | 후보 5개, activity_type(4종) × capability(5종), 관련성·새로움·실행 가능성 점수 | 구현됨 | 피지빌리티 확인 중 |
| 활동 선택 | 세 점수 합이 가장 큰 1개 (가정, 원 설계는 1~2개) | 구현됨 | 해당 없음 |
| 활동 실행 | 결과·grounding·external_sources·follow_up_candidates 저장 | 구현됨 | 피지빌리티 확인 중 |
| 웹 검색 | 모든 조건·모든 활동에 WebSearch를 똑같이 열고, 실제 출처와 모델 지식을 `used_web`·`external_sources`로 구분 | 구현됨 | 피지빌리티 확인 중 (`-p` 모드에서 허용되는지 미확인) |
| 활동 연속성 (P1) | `--continuity`면 같은 조건의 이전 활동 결과 전체를 보여 주고 `previous_activity_refs` 검증 | 구현됨 | 피지빌리티 확인 중 |

### 1.4 런타임 (이번 실험에서는 앱 밖 스크립트)

| 기술 요소 | 내용 | 상태 |
| --- | --- | --- |
| 모델 호출 | claude CLI `-p --input-format stream-json` + `--json-schema`. 빈 임시 폴더에서 실행하고 시스템 프롬프트 교체, MCP·세션 저장 끔 (`exp/llm.py`) | 구현됨, 실제 호출은 막힘(3장) |
| 비교 조건 | A 없음 / B 원본 일괄 / C 구조화 레코드 일괄 / P 순차 누적. 프롬프트는 같고 [나에 대해 알고 있는 것]만 다름 | 구현됨 |
| 기록 | `calls.jsonl`(이미지는 경로로만), `context.jsonl`, `activities.csv`, `errors.md`, `stats`(호출 수·시간·비용·실제 모델 id) | 구현됨 |
| 평가표 | 조건을 가린 `eval_activities.csv` + 키 파일, `eval_context.csv`, `eval_cross.csv` | 구현됨 |
| 앱(playce 서버) 연결 | 없음. 서버는 그룹방 보안 때문에 도구를 모두 막아 둠 | 미착수 (범위 밖) |

검증 방법: `tests/test_offline.py`가 합성 이미지 5개와 가짜 모델로 전체 단계를 돌려 이벤트 묶기, 규칙 보정, 교차 관계 필터, 강도 계산, 네 조건 실행, 피드백, 평가표를 확인한다(통과). 실제 모델 응답 품질은 검증하지 않는다.

## 2. 데이터 현황 (playce-takeout 폴더)

| 종류 | 개수 | 비고 |
| --- | --- | --- |
| Google 포토 Takeout, "2026년의 사진" 폴더 1개 | 파일 14,381개, 약 30.5GB | 2026년 1~12월 |
| 이미지 | 6,746장 (jpg 6,712, png 34 등) | 대부분 Galaxy S23 Ultra |
| 그중 파일명이 Screenshot_* | 462장 | 스크랩 후보 |
| 동영상 | 449개 | 이번 범위 밖 |
| 사이드카 JSON | 7,185개 | 좌표 있음 6,142, 인물 태그 있음 2,385, 설명 있음 18 |
| 메모 | 0개 | |
| 기존 도구 | `tools/`(통계·이벤트 집계 스크립트), `sheets/`(썸네일 시트) | 이 실험 전에 만들어져 있던 것. 손대지 않음 |

### 설계 대비 부족한 데이터

| 소스 | 설계 | 지금 | 부족한 점 |
| --- | --- | --- | --- |
| 갤러리 사진 | 직접 고른 10~12장 | 6,746장 중 고르지 않음 | 고르기가 필요하다. 의도성(리뷰 3.3)이 검증 요소라 본인이 고르는 것을 전제로 한다(가정). 인물 태그가 있는 사진은 빼는 것을 권한다 |
| 메모 | 6~8개 | 0개 | 메모 앱에서 .txt로 복사해 와야 한다. user_stated와 교차 맥락 검증이 메모에 달려 있어 없으면 핵심 비교가 약해진다 |
| 스크랩 | 6~8개 | 스크린샷 462장 중 고르지 않음 | 인스타·유튜브·쇼핑 화면인지는 파일명만으로 모른다. 남의 계정명·대화가 보이는 것은 뺀다 |

`python -I exp/prepare.py candidates <Takeout 폴더> samples/`가 이미지를 열어 보지 않고 이름·시각·좌표 유무·인물 수만으로 후보 목록을 만든다(로컬 처리, 외부 전송 없음).

## 3. 부족한 부분과 미확인 사항

| 항목 | 상태 | 내용 |
| --- | --- | --- |
| 이미지 입력 경로 (T02) | 막힘 | 합성 이미지로 `tools/probe_image_input.py`를 돌렸으나 claude CLI가 "로그인 기간 만료" 오류로 응답하지 않았다. `claude auth login` 후 다시 돌리면 된다. 대체 경로인 API 직접 호출은 API 키가 없고 `anthropic` 패키지도 설치돼 있지 않다 |
| 이미지 + 구조화 출력 동시 지원 | 미확인 | 위와 같은 이유로 확인하지 못했다 |
| `-p` 모드 WebSearch | 미확인 | `--allowedTools WebSearch`로 열어 두었다. 안 되면 결과에 `used_web=false`로 남는다 |
| 외부 모델 전송 | 확인 필요 | 사진·메모가 claude CLI를 통해 Anthropic으로 간다. 보내기 전에 dry-run(`PLAYCE_EXP_DRY_RUN=1`) 목록으로 확인받는다 |
| 저장소 공개 범위 | 확인 필요 | Playce_experiment는 public이다. 사진·메모·추출 결과·메모리는 `.gitignore`로 막았지만, 설계·리뷰 문서에도 내부 과제 정보가 있다 |
| Baseline B 비용 | 미확인 | 활동 한 번마다 원본 이미지 20여 장을 다시 보낸다. 후보 생성과 실행이 각각 한 번씩이라 B가 가장 비싸다 |
| 이벤트 묶기 기준 | 가정 | 3시간·1km. 사진을 실제로 고른 뒤 묶인 결과를 보고 조정한다 |
| 강도 공식 | 가정 | 정교한 점수보다 근거 구분이 목적(리뷰 3.3). Recency는 기록만 하고 점수에 넣지 않았다 |
| 개별 추론 vs 교차 추론 비교 | 부분 | 교차 관계는 `eval_cross.csv`로 따로 평가하지만, 같은 가설이 개별 레코드에서 이미 나왔는지 자동 비교는 하지 않는다 |
| Feeding Motivation (T12) | 부분 | 평가표에 열만 있다. 측정 방식은 정하지 않았다 |
| 평가자 편향 | 남음 | 평가자가 데이터 주인 1명(가정). 조건 이름을 가려 줄인다 |
| PDE 범위 확인 (T13) | 미착수 | 이 실험과 별도 병행 항목이다 |

## 4. 실험 조건이 검증하는 것

| 비교 | 보는 것 |
| --- | --- |
| A vs B | 개인 데이터를 주기만 해도 나아지는가 |
| B vs C | 원본보다 구조화된 레코드가 활동에 나은가 (컨텍스트 엔진을 따로 둘 이유) |
| C vs P | 순차 누적·교차 맥락·이벤트 독립성 처리가 단순 일괄보다 나은가 |
| P Stage 0→1→2→3 | 먹일수록, 피드백할수록 이해와 활동이 달라지는가 |
| P vs P `--continuity` | 이전 활동을 이어 받으면 반복이 줄고 더 구체적이 되는가 (P1) |

차이가 없으면 "현재 조건에서 개선을 확인하지 못함"으로 기록한다(리뷰 5.3).

## 5. 리뷰 항목별 반영 상태

| 리뷰 | 반영 | 어디에 |
| --- | --- | --- |
| 3.1 Baseline C | 반영 | `--condition C`: P와 같은 추출 결과를 누적·교차 없이 일괄 |
| 3.1 조건 동일성 | 반영 | 모델 별칭·프롬프트·도구를 조건 간 동일하게, 다른 것은 컨텍스트 한 곳 |
| 3.2 Cross-context | 반영 | `crosscontext` 단계, `context_relation` 테이블, `origin=cross_context` 가설(피드백 전 강도 최대 0.7, 가정) |
| 3.3 observed / user_stated / inferred | 반영 | 스키마와 추출 프롬프트, `validate` |
| 3.3 Frequency | 반영 | `support_count` |
| 3.3 Diversity | 반영 | `source_count`, 소스당 +0.1 (가정) |
| 3.3 Independence | 반영 | `event_id`, `independent_events` |
| 3.3 Intentionality | 부분 | 메모 진술은 user_stated로 최소 0.6. 스크랩의 "의도적 저장"은 점수에 따로 넣지 않음 |
| 3.3 Recency | 부분 | `last_seen` 기록만 |
| 3.3 Explicit Feedback | 반영 | `feedback` |
| 3.3 변경 이력 유지 | 반영 | `memory_history`, contradicted 상태 |
| 3.4 Capability 5종 | 반영 | 후보·결과에 `capability` 필드 |
| 3.5 Activity Memory 분리 | 반영 | `activity` 테이블, User Context Memory 근거로 안 씀 |
| 3.5 결과 필드 | 반영 | activity_id, previous_activity_refs, external_sources, follow_up_candidates, user_feedback |
| 3.5 Activity Continuity | 반영 (P1) | `--continuity` |
| 4 Step 1~5 일정 | 제안으로 기록 | 12/8~10 일정은 로그인 복구와 데이터 확보(T01)에 달려 있다 |
| 5.2 추가 평가 항목 | 반영 | 평가표에 goal_relevance, continuity, feeding_motivation 열, `eval_cross.csv` |
| 5.3 웹 검색 조건 통일 | 반영 | 모든 실행에 WebSearch. 원 설계의 "Explore만 웹" 대신 |
| 5.3 비용·시간 기록 | 반영 | `stats` |

### T01~T14

| ID | 상태 |
| --- | --- |
| T01 데이터 확보 | 진행 중: 사진·스크린샷은 Takeout에 있음, 고르기와 메모가 필요 |
| T02 이미지 입력 경로 | 막힘: claude CLI 로그인 만료 |
| T03 추출 | 스크립트 구현됨, 실데이터 미실행 |
| T04 교차 맥락 | 스크립트 구현됨, 실데이터 미실행 |
| T05 메모리 업데이트 | 스크립트 구현됨, 실데이터 미실행 |
| T06 중복 근거·사용자 진술 | 스크립트 구현됨 (오프라인 테스트 통과) |
| T07 활동 플래너 | 스크립트 구현됨, 실데이터 미실행 |
| T08 외부 탐색·생성 | 스크립트 구현됨, WebSearch 미확인 |
| T09 Baseline C | 스크립트 구현됨 |
| T10 Activity Continuity | 스크립트 구현됨 (P1) |
| T11 피드백 | 스크립트 구현됨 |
| T12 Feeding Motivation | 평가표 열만 |
| T13 PDE 범위 | 미착수 (병행, 이 저장소 범위 밖) |
| T14 비교 평가 | 평가표 생성까지 구현, 보고서 미착수 |

## 6. 시도했다가 바꾸거나 버린 것

| 무엇 | 왜 |
| --- | --- |
| claude CLI로 합성 이미지 입력 확인 | 버린 것은 아니고 보류. 로그인 만료로 응답이 없었다 |
| preference·intent를 항상 inferred로 두는 규칙 | 리뷰 3.3에 따라 메모에 직접 적힌 것은 user_stated로 바꿨다 |
| `strength = 1 - 0.5^support_count` | 같은 날 사진 여러 장이 독립 근거로 세지는 문제(리뷰 3.3). 독립 이벤트 수 기준으로 바꿨다 |
| Explore에만 웹 검색 열기 | 조건·활동마다 도구 범위가 달라지면 비교가 흐려진다(리뷰 5.3). 모든 실행에 같은 도구를 열었다 |
| 제가 사진을 열어 보고 대신 골라 주기 | 사진 내용이 모델로 나가는 일이라 확인 전에는 하지 않았다. 의도성 검증을 위해서도 본인이 고르는 편이 맞다 |
| Takeout 전체를 먹이기 | 설계 범위(20~30개)와 다르고 비용과 개인정보 부담이 크다. 다만 좌표·시각 통계는 로컬에서만 쓸 수 있어 후속 후보로 남긴다 |
| 지식 그래프·임베딩 검색 | 20~30개 규모에서는 LLM 직접 비교로 충분하다고 가정(원 설계·리뷰 3.2) |
| 링크 본문 크롤링 | 로그인 벽과 법적 리스크(12/4). 스크린샷으로 대체(원 설계) |
| ACE·PDE 인풋 | 컨텍스트 소스로 신뢰하지 않음(팀장 피드백), 유용성 낮음(12/2) |
