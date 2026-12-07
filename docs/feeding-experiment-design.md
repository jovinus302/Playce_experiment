# Playce 먹이기 전후 비교 실험 설계

2026-12-07 · 초안 (코드 수정 없음, 확정된 결정 아님)

## 1. 목적과 전제

- **검증 질문:** 사용자가 직접 고른 일상 데이터를 순서대로 먹였을 때, 에이전트의 이해와 자율 활동 결과가 실제로 달라지고 더 나아지는가. (PDF "Playce Concept & Technical Direction" 12/04, 5.1)
- **전제한 제품 정의:** Agentic Tamagotchi, 즉 "내 일상을 먹고 자라며 나를 위해 활동하는 에이전트". 12/4 컨셉 회의와 PDF의 제안 기준이며, 확정된 정의가 아니다.
- **범위:** 컨텍스트 추출 → 메모리 누적 → 자율 활동 → 전후 비교. PDF의 기술 P0에 해당한다.
- **범위 밖:** 오브젝트·방 표현(P1), 앱 UI, 백그라운드 상시 실행, 멀티 에이전트(P2), 소셜.
- **ACE·PDE:** 이 실험은 둘 없이 성립한다. PDE 제공 범위 확인은 별도 항목으로 병행하고, 결과가 나와도 이번 비교에는 넣지 않는다.

## 2. 인풋 데이터

데이터 제공자는 실험자 본인 1명이다(가정: 시헌 님 본인 데이터). 개인정보가 들어가므로 다른 사람 얼굴·대화가 보이는 항목은 빼거나 가린다.

| 소스 | 개수 | 수집 방법 | 형식 | 기대하는 정보 |
| --- | --- | --- | --- | --- |
| 갤러리 사진 | 10~12 | 폰에서 직접 골라 PC로 복사. 앱 Photo Picker는 이번 범위 밖 | JPEG, 긴 변 1600px로 축소(현상소 업로드 규칙과 같음) | 장소, 활동, 사물, 함께한 사람 수, 이벤트 |
| 메모 | 6~8 | 메모 앱 내용을 텍스트로 복사 | .txt (UTF-8) | 계획, 관심사, 아이디어, 의도 |
| 스크랩(스크린샷) | 6~8 | 인스타·유튜브·쇼핑 등 화면 캡처. 링크 크롤링은 하지 않음 | PNG/JPEG | 취향, 관심 콘텐츠, 추구미 |
| 합계 | 22~28 | | | PDF 6.2의 "20~30개" 범위 |

- **먹이는 순서(가정):** 사진 → 메모 → 스크랩. PDF Stage 1(사진·메모), Stage 2(스크랩)와 맞춘다. 각 묶음 안에서는 촬영·작성 시각 순서로 넣는다.
- **매니페스트:** `samples/manifest.csv`에 `id, source, file, captured_at, 실험자 한 줄 설명` 기록. 한 줄 설명은 정답 비교용이며 모델에는 넣지 않는다.

## 3. Context Schema

PDF 6.1의 Initial Context Schema를 구체화했다. 항목 하나를 넣으면 레코드 1개와 그 안의 주장(claim) 여러 개가 나온다.

### 레코드

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| `id` | string | `ctx_<source>_<n>` |
| `source` | enum | `gallery` · `note` · `scrap` |
| `sample_ref` | string | 매니페스트 id |
| `timestamp` | string (ISO 8601) | 촬영·작성 시각. 없으면 넣은 시각과 `timestamp_kind: "fed"` |
| `summary` | string ≤ 80자 | 이 항목이 무엇인지 한 문장 |
| `claims` | Claim[] | 아래 |

### Claim (관찰과 추론을 같은 형식으로, `kind`로 구분)

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| `kind` | enum | `observed`(보이거나 적힌 사실) · `inferred`(그로부터 추론한 것) |
| `type` | enum | `entity` · `experience` · `interest` · `preference` · `intent` · `relationship` |
| `value` | string ≤ 40자 | 예: "러닝", "제주 바다", "미니멀 인테리어" |
| `confidence` | number 0~1 | `observed`는 0.8 이상만 허용(가정) |
| `evidence` | string ≤ 120자 | 어떤 부분에서 그렇게 봤는지. `inferred`는 근거가 된 `observed` 값을 적는다 |

- `entity`·`experience`는 주로 `observed`, `preference`·`intent`·`relationship`은 `inferred`로만 허용한다(가정). 추론이 사실로 굳는 것을 막기 위해서다.
- 사람은 이름·얼굴 특징을 적지 않고 "동행 2명"처럼 수와 관계로만 적는다.

### 예시

```json
{
  "id": "ctx_gallery_3",
  "source": "gallery",
  "sample_ref": "g03",
  "timestamp": "2026-11-22T08:10:00+09:00",
  "summary": "한강변에서 아침 러닝 후 찍은 운동화와 기록 화면",
  "claims": [
    { "kind": "observed", "type": "experience", "value": "아침 러닝 5km", "confidence": 0.9, "evidence": "러닝 앱 화면에 5.02km, 07:42 시작" },
    { "kind": "observed", "type": "entity", "value": "한강", "confidence": 0.8, "evidence": "배경의 강변 자전거도로와 다리" },
    { "kind": "inferred", "type": "interest", "value": "러닝", "confidence": 0.6, "evidence": "observed: 아침 러닝 5km" }
  ]
}
```

## 4. 메모리 구조와 업데이트 규칙

저장은 SQLite 파일 하나(가정: 실험용 별도 파일, playce 서버 DB와 분리).

| 테이블 | 내용 |
| --- | --- |
| `context` | 3장 레코드 원본(JSON) |
| `memory_item` | 누적된 관심사·취향·의도 가설. `id, type, value, strength(0~1), support_count, first_seen, last_seen, status(active·weak·contradicted)` |
| `memory_evidence` | `memory_item` ↔ `context` claim 연결 |
| `snapshot` | Stage가 끝날 때마다 `memory_item` 전체를 JSON으로 저장 |

**업데이트 (항목 하나 먹일 때마다):**
1. 새 레코드의 claim과 기존 `memory_item`을 LLM에 함께 주고, claim마다 `new` · `reinforce(id)` · `contradict(id)` · `ignore` 중 하나를 고르게 한다(구조화 출력).
2. `reinforce`면 `support_count+1`, `strength`를 올린다(가정: `1 - 0.5^support_count`).
3. `contradict`면 지우지 않고 `status=contradicted`로 두고 근거를 남긴다.
4. 같은 뜻의 다른 표현("달리기"·"러닝")은 1단계에서 LLM이 합친다. 임베딩 검색은 항목이 100개를 넘을 때만 검토한다(이번 규모에서는 불필요하다고 가정).

## 5. 활동 플래너

PDF 6.3의 Activity Type 4개를 그대로 쓴다.

| 타입 | 하는 일 | 이번 실험의 실행 수단 |
| --- | --- | --- |
| Explore | 관심사 관련 새 정보 찾기 | 웹 검색 도구. 열 수 없으면 모델 지식만으로 하고 그 사실을 기록 |
| Connect | 서로 다른 컨텍스트 사이 관계 발견 | 메모리만 사용 |
| Generate | 새 콘텐츠 만들기(짧은 글, 추천 목록, 계획 초안) | 모델 생성 |
| Suggest | 다음에 먹이면 좋을 것 제안 | 메모리만 사용 |

**한 번 실행할 때:** 활동 후보 5개 생성 → 관련성·새로움·실행 가능성 점수로 1~2개 선택 → 실행 → 결과 저장.

**출력 형식:**

```json
{
  "activity_type": "connect",
  "goal": "러닝과 제주 바다 사진을 잇는 주말 계획 찾기",
  "result": "…",
  "grounding": ["mem_12", "mem_4"],
  "why_now": "11월 사진 3장에 연속으로 러닝이 나와서"
}
```

`grounding`이 비어 있는 결과는 개인화되지 않은 것으로 센다.

## 6. 실험 절차

**비교 조건 (PDF 8.1):** 모델·프롬프트·활동 실행 횟수를 모두 같게 둔다.

| 조건 | 에이전트에게 주는 것 |
| --- | --- |
| Baseline A | 아무것도 없음 |
| Baseline B | 원본 데이터 전체를 한 번에(사진·스크린샷은 이미지로, 메모는 텍스트로) |
| Proposed | 3장 스키마로 추출 → 4장 메모리에 한 항목씩 누적한 결과 |

**단계 (PDF 6.2):**

| Stage | Proposed에 들어간 데이터 | 실행 |
| --- | --- | --- |
| 0 Cold Start | 없음 (= Baseline A) | 활동 3회 |
| 1 Initial Feeding | 사진 + 메모 | 스냅숏, 활동 3회 |
| 2 Context Accumulation | + 스크랩 | 스냅숏, 활동 3회 |
| 3 Feedback | Stage 2 결과에 실험자가 맞음·틀림 표시 후 반영 | 스냅숏, 활동 3회 |

Baseline B는 Stage 2와 같은 데이터로 활동 3회를 돌려 Proposed Stage 2와 비교한다.

**일정 (가정, PDF 12/08–12/10 기준):**
- 12/8: 데이터 22~28개 모으기, 이미지 입력 경로 확인, 추출 프롬프트로 Stage 1 추출
- 12/9: 메모리 업데이트, Stage 0~2 실행, Baseline B 실행
- 12/10: Stage 3 피드백, 평가표 작성, 데모용 전후 비교 정리

## 7. 평가 기준과 기록

PDF 8.2의 기준을 1~5점으로 매긴다. 평가자는 데이터 주인(가정: 실험자 본인 1명)이며, 조건 이름을 가린 채 매긴다.

| 기준 | 무엇을 보나 | 어디에 매기나 |
| --- | --- | --- |
| Context Accuracy | 추출된 `observed` claim이 맞는가 | 레코드별 맞음/틀림 → 정확도 % |
| Preference Understanding | 상위 `memory_item` 10개가 내 취향과 맞는가 | 스냅숏 |
| Context Grounding | 결과가 실제 내 데이터에 근거하나 | 활동 결과 |
| Personal Relevance | 나에게 맞는가 | 활동 결과 |
| Novelty | 몰랐던 것인가 | 활동 결과 |
| Actionability | 실제로 해볼 수 있나 | 활동 결과 |
| Surprise Value | 예상 못 했지만 의미 있나 | 활동 결과 |

**기록 산출물:** `snapshots/stage{0..3}.json`, `activities.csv`(조건·Stage·타입·결과·grounding·점수), `errors.md`(틀린 추출과 엉뚱한 추론 사례). 접더라도 무엇을 확인했는지 남기기 위한 것이다.

**성공으로 볼 기준(가정):** Proposed Stage 2가 Baseline B보다 Grounding·Relevance 평균이 높고, Stage 0→2에서 Surprise Value가 오르는 것. 차이가 없으면 "구조화 메모리의 효과 없음"을 결과로 기록한다.

## 8. 구조상 위치와 기존 코드

| 단계 | 구조상 위치 | 지금 있는 것 |
| --- | --- | --- |
| 추출 | 컨텍스트 엔진 | 없음. 모델이 사진을 본 적이 없음 |
| 메모리 | 컨텍스트 엔진 ↔ 에이전트 엔진 경계 | 없음 |
| 활동 플래너 | 에이전트 엔진 | 없음 |
| 실행 | 앱 밖 실험 스크립트 | claude CLI 호출(`server/infrastructure/claude-cli.ts`), 구조화 출력(`--json-schema`), SQLite 사용 경험 |

실험은 playce 서버에 넣지 않고 별도 스크립트로 돌리는 것을 권한다. 서버는 그룹방 보안 때문에 모든 도구를 막아 두었고(`--tools ""`), 그 규칙을 실험 때문에 바꿀 필요가 없다.

**먼저 확인할 기술 항목:**
1. 이미지 입력: claude CLI `-p --input-format stream-json`으로 이미지 블록을 보낼 수 있는지(가정, 미검증). 안 되면 API를 직접 호출한다.
2. Explore용 웹 검색: 실험 스크립트에서만 웹 검색 도구를 연다. 안 되면 Explore를 모델 지식만으로 돌리고 표시한다.
3. 비용·시간: 항목 28개 × 추출 1회 + 업데이트 1회 + 활동 12~15회 × 3조건. 규모가 작아 하루 안에 끝난다고 가정한다.

## 9. 리스크, 열린 질문, 기록

**리스크**
- 데이터 1명 분량이라 결과를 일반화할 수 없다. 데모에서는 "한 사람 데이터로 본 경향"이라고 말한다.
- 사진이 외부 모델로 나간다. 다른 사람이 보이는 사진은 뺀다.
- Explore의 웹 검색 결과 저작권·출처 표기(PDF P1 "외부 데이터 활용 제약").
- 평가자가 데이터 주인이라 점수가 후할 수 있다. 조건 이름을 가려 줄인다.

**열린 질문**
- 활동 결과를 오브젝트로 어떻게 보여줄지(P1, 이번 범위 밖).
- 먹이는 순서를 바꾸면 결과가 달라지는지(이번에는 고정).
- "성장"을 사용자에게 무엇으로 보여줄지. 메모리 항목 수인지, 활동의 질인지.

**조사한 것:** PDF "Playce Concept & Technical Direction"(12/04), r2pvault 12/2·12/4·12/7 회의 정리, playce main(e92cc23) `claude-cli.ts`·`darkroom.ts`·`collage.ts`·`prompts.ts`.

**이번 설계에서 버린 안과 이유**
- 링크를 받아 본문 크롤링: 로그인 벽, 남의 데이터를 끌어오는 법적 리스크(12/4). 스크린샷으로 대체.
- ACE·PDE를 인풋에 포함: 12/2 "PDE 유용성 낮음", 12/7 "ACE는 컨텍스트에 별로 중요하지 않음". 범위 확인만 따로 한다.
- 앱 안에서 바로 구현: 표현(P1)보다 이해·활동 변화(P0) 검증이 먼저고, 3일 안에 하려면 앱 밖 스크립트가 빠르다.
- 벡터 DB 도입: 28개 규모에서는 LLM이 직접 비교해도 충분하다고 가정.
