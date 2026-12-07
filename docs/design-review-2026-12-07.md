# Playce | Feeding Experiment Design Review

> 시헌 님이 2026-12-07 프로젝트 채팅에 올린 리뷰 원문을 그대로 옮겼다. 반영 상태는 [tech-axis.md](tech-axis.md) 5장에 있다.

**Date:** 2026.12.07  
**Status:** Review & Technical Recommendations  
**Reference:** feeding-experiment-design.md

## 1. 종합 의견

현재 실험 설계는 Playce의 핵심 기술 방향을 실제 구현 가능한 수준으로 구체화했다는 점에서 적절함.

특히 제품 시나리오 확정 이전에 실제 개인화 데이터를 활용하여 Context Extraction, Memory Evolution, Autonomous Activity를 독립적으로 검증하는 접근이 효율적임.

다만 현재 설계는 Memory Engineering의 유효성을 검증하는 데에는 적합하지만, Playce가 지향하는 에이전트의 성장 및 자율적 활동 경험을 검증하기에는 일부 보완이 필요함.

핵심적으로 다음 네 가지 보완을 제안함.

- Context Structuring과 Memory Evolution의 효과를 분리하여 검증
- 개별 데이터의 의미 추출을 넘어 Cross-context Understanding 검증
- 데이터의 반복 등장뿐 아니라 의미적 관계와 사용자 의도를 고려한 Memory Update
- 에이전트의 활동 결과가 이후 활동에 활용되는 Activity Continuity 검증

## 2. 기존 설계에서 유지할 사항

| 항목 | 유지 방향 |
|---|---|
| 실험 범위 | Context Extraction, Memory Evolution, Autonomous Activity 중심의 P0 검증 |
| 입력 데이터 | 실제 Gallery, Notes, Scrap 활용 |
| Context Schema | 관찰된 사실과 추론된 정보 구분 |
| Memory Store | SQLite 기반 경량 구현 |
| 비교 실험 | 개인화 없는 에이전트 및 원본 데이터 직접 입력 방식과 비교 |
| 구현 환경 | 기존 Playce 서버와 분리된 독립 실험 스크립트 |
| PDE / ACE | 초기 실험의 필수 의존성에서 제외 |
| UI / 3D / Social | 초기 실험 범위에서 제외 |

초기에는 복잡한 시스템 구축보다 실제 데이터를 기반으로 기술적 가능성과 한계를 확인하는 데 집중.

## 3. 실험 설계 보완 사항

### 3.1 Context Structuring과 Memory Evolution 효과 분리

현재 비교 조건은 원본 데이터 직접 입력 방식과 구조화 및 순차적 Memory Update 방식을 비교하고 있음.

다만 Proposed 방식에서 성능 향상이 발생하더라도 Context Structuring과 Memory Evolution 중 어떤 요소가 개선에 기여했는지 구분하기 어려움.

다음과 같이 비교 조건 확장을 제안함.

| Condition | Input | Validation |
|---|---|---|
| Baseline A | 개인화 데이터 없음 | 기본 에이전트 성능 |
| Baseline B | 원본 데이터 일괄 입력 | 개인화 데이터 제공 효과 |
| Baseline C | 구조화된 Context 일괄 입력 | Context Structuring 효과 |
| Proposed | 구조화된 Context의 순차적 Memory Update | Memory Evolution 효과 |

Baseline C는 Proposed와 동일한 Context Extraction 결과를 사용하되, 순차적 Memory Update를 수행하지 않는 조건으로 구성.

모델, 원본 데이터 범위, 활동 실행 조건, 외부 도구 사용 가능 범위는 최대한 동일하게 유지.

#### 검증 질문

- 개인화 데이터 제공만으로 어느 정도의 개선이 발생하는가?
- 원본 데이터보다 구조화된 Context가 에이전트 활동에 효과적인가?
- 순차적인 Memory Update가 단순 Context 누적보다 유효한가?
- Context Engine을 별도로 구축할 기술적 필요성이 있는가?

### 3.2 Cross-context Understanding

개별 사진이나 메모에서 관심사 및 취향을 추출하는 것만으로는 일반적인 멀티모달 분석 및 개인화 기술과 차별화하기 어려움.

서로 다른 데이터 소스에 분산된 컨텍스트를 연결하여 개별 데이터에서는 확인하기 어려운 의미를 발견할 수 있는지 검증 필요.

#### 예시

| Source | Context |
|---|---|
| Gallery | 여행 중 촬영한 건축물 |
| Notes | 집을 꾸미고 싶은 계획 |
| Scrap | 저장한 가구 및 인테리어 디자인 |

**Cross-context Understanding**

- 서로 다른 데이터에서 공통된 공간 미학 발견
- 사용자의 현재 관심사와 잠재적 의도 연결
- 기존 경험과 향후 계획 간 관계 파악

**Autonomous Activity**

- 사용자 취향과 관련된 새로운 디자인 트렌드 탐색
- 기존 컨텍스트와 외부 정보를 결합한 새로운 컬렉션 구성

위 예시는 특정 제품 시나리오를 확정하기 위한 것이 아니라 Cross-context Understanding의 기술적 의미를 설명하기 위한 것임.

#### 구현 방향

- 서로 다른 Context Record 간 의미적 관계 분석
- 복수의 데이터 소스를 근거로 사용자 관심사 및 취향 가설 생성
- 기존 Memory Item 간 관계 발견
- 복수 컨텍스트를 활용한 새로운 Activity Goal 생성
- 추론 결과와 원본 데이터 간 근거 연결

초기에는 LLM 기반 관계 분석으로 구현하고, 복잡한 Knowledge Graph 또는 Scene Graph 도입은 필요성이 확인된 이후 검토.

#### Expected Output

- 개별 데이터에서는 확인하기 어려운 사용자 관심사 및 의도
- 서로 다른 데이터 소스 간 의미적 연결 결과
- 복수 컨텍스트에 기반한 에이전트 활동 결과
- 추론 근거 및 잘못된 연결 사례

### 3.3 Memory Evolution 개선

현재 Memory Strength는 support_count를 기반으로 다음과 같이 증가하도록 설계되어 있음.

`strength = 1 - 0.5 ^ support_count`

반복적으로 등장하는 정보를 강화하는 초기 구현 방식으로는 적절하나, 동일한 이벤트에서 발생한 복수 데이터와 독립적인 경험에서 반복적으로 등장한 데이터가 동일하게 처리되는 한계가 있음.

예를 들어 동일한 장소에서 하루 동안 촬영한 사진 10장과 6개월 동안 지속적으로 수집한 관련 사진 10장은 사용자 관심사를 판단하는 근거로서 의미가 다름.

#### Memory Update 고려 요소

| Factor | Description |
|---|---|
| Frequency | 컨텍스트의 반복 등장 빈도 |
| Diversity | 서로 다른 데이터 소스에서의 등장 여부 |
| Recency | 최근에도 유효한 관심사인지 여부 |
| Intentionality | 사용자가 의도적으로 선택하거나 저장한 데이터인지 여부 |
| Independence | 서로 독립적인 경험에서 확보된 근거인지 여부 |
| Explicit Feedback | 사용자가 직접 확인하거나 수정한 정보인지 여부 |

#### 초기 구현 권장 사항

- 동일 이벤트에서 발생한 중복 데이터는 독립적인 선호 근거로 계산하지 않음
- Gallery, Notes, Scrap 등 서로 다른 소스에서 확인되는 공통 관심사를 별도로 기록
- 사용자 명시적 진술과 에이전트의 추론을 구분
- 사용자 피드백을 통해 기존 가설을 강화하거나 수정
- 상충 정보가 발생했을 때 기존 정보를 삭제하기보다 변경 이력 및 근거 유지

Preference 및 Intent를 항상 inferred로 분류하는 기존 규칙도 수정 필요.

사용자가 Notes에서 직접 명시한 선호나 계획은 추론이 아닌 사용자 진술로 관리해야 함.

#### Claim 구분 제안

| Kind | Description |
|---|---|
| observed | 원본 데이터에서 직접 확인 가능한 사실 |
| user_stated | 사용자가 명시적으로 표현한 선호, 관심사, 의도 |
| inferred | 복수 컨텍스트 또는 관찰 사실을 기반으로 에이전트가 추론한 정보 |

초기부터 정교한 Memory Scoring Algorithm을 구축하기보다는 근거의 독립성, 출처, 사용자 진술 여부를 구분하는 수준에서 검증.

### 3.4 Autonomous Activity 구체화

현재 Activity Type은 Explore, Connect, Generate, Suggest로 구성되어 있음.

기술적으로 합리적인 분류이나, 단순히 개인화된 정보를 탐색하고 추천하는 수준에 머무를 경우 일반적인 개인화 에이전트와 차별화하기 어려움.

Playce의 에이전트가 성장하면서 수행할 수 있는 활동을 다음 Capability 관점에서 검증할 필요가 있음.

| Capability | Description |
|---|---|
| Context Discovery | 사용자가 미처 인식하지 못한 관심사 및 컨텍스트 발견 |
| Context Extension | 기존 관심사와 관련된 새로운 정보 및 트렌드 탐색 |
| Context Fusion | 서로 다른 컨텍스트와 외부 정보를 결합하여 새로운 결과 생성 |
| Context Seeking | 부족한 컨텍스트를 판단하고 추가 Feeding 유도 |
| Activity Continuity | 이전 활동 결과를 기반으로 후속 활동 수행 |

기존 Activity Type은 유지하되, 각 활동을 통해 어떤 Capability를 검증할 것인지 명확하게 정의.

### 3.5 Activity Continuity

에이전트가 매번 독립적으로 새로운 활동을 수행하는 것이 아니라, 이전 활동 결과가 이후 활동에 활용되는 구조가 필요함.

이는 에이전트가 단순히 사용자 정보를 기억하는 것을 넘어 자신이 수행한 활동과 발견을 축적하며 성장하는 경험과 연결됨.

#### Activity Loop

```text
User Context
    ↓
Agent Memory
    ↓
Activity Planning
    ↓
Autonomous Execution
    ↓
Activity Result
    ↓
Activity Memory Update
    ↓
Follow-up Activity Planning
```

#### Memory 구분 제안

| Memory Type | Description |
|---|---|
| User Context Memory | 사용자의 경험, 관심사, 취향 및 의도 |
| Agent Activity Memory | 에이전트가 수행한 활동, 탐색 결과 및 생성 결과 |
| User Feedback | 에이전트의 이해 및 활동에 대한 사용자 평가 |

사용자에 대한 사실과 에이전트가 자체적으로 발견한 외부 정보를 구분하여 관리.

에이전트가 생성한 결과를 사용자 취향의 확정된 근거로 다시 사용하는 것은 방지해야 함.

#### Activity Result 추가 필드 제안

```json
{
  "activity_id": "act_001",
  "activity_type": "explore",
  "goal": "...",
  "result": "...",
  "grounding": ["mem_12", "mem_4"],
  "previous_activity_refs": [],
  "external_sources": [],
  "why_now": "...",
  "follow_up_candidates": [],
  "user_feedback": null
}
```

#### 검증 질문

- 이전 활동에서 발견한 정보를 이후 활동에 활용하는가?
- 동일한 탐색 및 추천을 반복하지 않는가?
- 활동 결과가 누적되면서 더 구체적이고 새로운 활동을 수행하는가?
- 추가 Feeding 없이도 기존 컨텍스트를 기반으로 활동을 발전시킬 수 있는가?

## 4. Technical Implementation Plan

### Step 1. Multimodal Context Extraction

**Target:** 12/08 오전

실제 Gallery, Notes, Scrap 데이터를 기반으로 어떤 의미까지 추출할 수 있는지 확인.

#### Action Items

- 실제 사용자 데이터 20~30개 확보
- Claude CLI 이미지 입력 가능 여부 확인
- 이미지 입력이 지원되지 않을 경우 API 등 대체 경로 확인
- 공통 Context Schema 기반 Structured Output 구현
- observed, user_stated, inferred 구분
- 데이터별 추출 결과 및 오류 사례 확인

#### Deliverables

- Sample Dataset
- Context Extraction Script
- Structured Context Records
- 데이터별 활용 가능성 및 한계

### Step 2. Cross-context Understanding

**Target:** 12/08 오후

서로 다른 데이터 소스에서 공통 관심사, 취향 및 의도를 발견할 수 있는지 검증.

#### Action Items

- Gallery, Notes, Scrap 간 의미적 관계 분석
- 복수 컨텍스트 기반 관심사 및 취향 가설 생성
- 각 가설의 근거가 되는 Context Reference 기록
- 개별 데이터 기반 추론과 복수 데이터 기반 추론 비교

#### Deliverables

- Cross-context Understanding 결과
- Context Relationship Records
- 사용자 관심사 및 취향 가설
- 잘못된 관계 및 과도한 추론 사례

### Step 3. Incremental Memory Evolution

**Target:** 12/09 오전

신규 데이터 Feeding에 따라 기존 사용자 이해가 강화되거나 수정되는 구조 구현.

#### Action Items

- SQLite 기반 Agent Memory 구현
- 신규 Context와 기존 Memory 간 관계 분석
- new / reinforce / contradict / ignore 처리
- 동일 이벤트 및 중복 근거 구분
- Feeding 단계별 Memory Snapshot 생성
- 사용자 피드백 기반 Memory Update

#### Deliverables

- Memory Update Script
- Stage별 Memory Snapshot
- Feeding에 따른 관심사 및 취향 변화
- 기존 가설의 강화 및 수정 사례

### Step 4. Autonomous Activity

**Target:** 12/09 오후

에이전트가 사용자 컨텍스트를 기반으로 활동 목적을 설정하고 실제 결과를 생성하는 구조 구현.

#### Action Items

- Memory 기반 Activity Candidate 생성
- 관련성, 신규성, 실행 가능성 기반 활동 선택
- Web Search 등 제한된 Tool Execution
- 기존 컨텍스트와 외부 정보 연결
- Activity Result 및 근거 저장
- 이전 Activity Result를 활용한 후속 활동 실행

#### Deliverables

- Activity Planner
- Activity Execution Script
- 실제 탐색 및 생성 결과
- Activity Continuity 검증 사례

### Step 5. Comparative Evaluation

**Target:** 12/10

개인화 데이터 제공, Context Structuring, Memory Evolution에 따른 결과 차이를 비교.

#### Action Items

- Baseline A / B / C / Proposed 비교
- Feeding 단계별 Memory 및 활동 결과 비교
- Cross-context Reasoning 사례 평가
- 사용자 피드백에 따른 결과 변화 확인
- 에이전트 활동의 연속성 평가
- 실패 사례 및 기술적 한계 정리

#### Deliverables

- Comparative Evaluation Report
- Feeding 전후 비교 결과
- 대표 Autonomous Activity 사례
- 기술적 한계 및 후속 검증 항목
- 리뷰용 Demo 결과

## 5. Evaluation Framework

### 5.1 기존 평가 항목

| Metric | Evaluation Question |
|---|---|
| Context Accuracy | 원본 데이터의 의미를 정확히 추출하는가? |
| Preference Understanding | 사용자의 취향과 관심사를 적절히 이해하는가? |
| Context Grounding | 활동 결과가 실제 사용자 컨텍스트에 근거하는가? |
| Personal Relevance | 결과가 사용자에게 적합한가? |
| Novelty | 새로운 정보 및 결과를 제공하는가? |
| Actionability | 실제 활동이나 경험으로 연결될 수 있는가? |
| Surprise Value | 예상하지 못했지만 의미 있는 결과인가? |

### 5.2 추가 평가 항목

| Metric | Evaluation Question |
|---|---|
| Cross-context Reasoning | 서로 다른 데이터에서 새로운 의미를 발견하는가? |
| Memory Evolution | 신규 정보에 따라 기존 이해를 적절히 수정하는가? |
| Goal Relevance | 에이전트가 스스로 설정한 활동 목적이 의미 있는가? |
| Activity Continuity | 이전 활동 결과가 이후 활동에 활용되는가? |
| Feeding Motivation | 활동 결과를 보고 데이터를 추가로 제공하고 싶어지는가? |

Feeding Motivation은 기술 성능 지표가 아닌 제품 가설 검증 지표로 별도 관리.

### 5.3 실험 조건 및 결과 해석

- 동일 모델 및 가능한 한 동일한 활동 실행 조건 유지
- 비교 조건별 동일한 원본 데이터 범위 적용
- 웹 검색 가능 여부 및 외부 도구 사용 조건 통일
- 실제 검색 결과와 모델 자체 지식 기반 결과 구분
- 활동 결과의 근거가 실제 원본 데이터와 일치하는지 확인
- 평가 시 조건 이름을 가리고 결과 중심으로 평가
- 실행 시간, 모델 호출 횟수 및 비용 기록

초기 실험은 사용자 1명과 조건별 소수의 활동 결과를 기반으로 하므로 기술적 우위를 일반화하기 위한 실험이 아니라 기술 방향의 유효성과 가능성을 확인하는 탐색적 실험으로 정의.

성능 차이가 확인되지 않는 경우에도 구조화된 Memory의 효과가 없다고 단정하지 않고, 현재 실험 조건에서는 개선 효과를 확인하지 못한 것으로 기록.

## 6. Action Items

| ID | Action Item | Deliverable | Priority |
|---|---|---|---|
| T01 | 실제 Gallery, Notes, Scrap 확보 | Sample Dataset | P0 |
| T02 | 이미지 입력 경로 확인 | Multimodal Input Validation | P0 |
| T03 | Context Extraction 구현 | Structured Context Records | P0 |
| T04 | Cross-context Understanding 구현 | Context Relationship 및 추론 결과 | P0 |
| T05 | Memory Update 구현 | Incremental Memory Store | P0 |
| T06 | 중복 근거 및 사용자 진술 구분 | Memory Update Rule | P0 |
| T07 | Activity Planner 구현 | Context-driven Activity Goal | P0 |
| T08 | 외부 정보 탐색 및 결과 생성 | Autonomous Activity Result | P0 |
| T09 | Baseline C 추가 | Context Structuring 비교 결과 | P0 |
| T10 | Activity Continuity 검증 | 후속 활동 및 Activity Memory | P1 |
| T11 | 사용자 피드백 반영 | Memory Correction Result | P1 |
| T12 | Feeding Motivation 확인 | 초기 사용자 반응 | P1 |
| T13 | PDE 제공 데이터 범위 확인 | 데이터 활용 가능성 및 제약 | Parallel |
| T14 | 비교 평가 및 실패 사례 정리 | Technical Validation Report | P0 |

P0 항목을 우선 구현하고, Activity Continuity 및 사용자 피드백은 초기 구현 결과와 일정에 따라 병행.

## 7. Expected Demo

이번 기술 검증에서 보여줘야 하는 것은 단순한 데이터 분석 결과나 개인화 추천 결과가 아닌 에이전트의 이해, 성장, 활동 변화임.

### Understanding

- 실제 Gallery, Notes, Scrap의 의미를 이해
- 서로 다른 데이터에서 공통 관심사 및 잠재적 의도 발견
- 사용자 이해에 대한 근거 제시

### Growing

- 신규 데이터 Feeding에 따라 기존 사용자 이해가 발전
- 새로운 관심사 발견 및 기존 가설 수정
- 단순 원본 데이터 입력 대비 Memory Evolution의 유효성 확인

### Acting

- 축적된 컨텍스트를 기반으로 활동 목적을 스스로 설정
- 새로운 정보 및 트렌드 탐색
- 기존 컨텍스트와 외부 정보를 결합하여 새로운 결과 생성
- 가능할 경우 이전 활동 결과를 활용한 후속 활동 수행

## 8. Conclusion

현재 실험 설계의 전체 구조는 유지하는 것이 적절함.

다만 단순히 데이터를 먹일수록 에이전트가 사용자를 더 잘 이해하는지를 확인하는 것에서 나아가, 축적된 컨텍스트가 에이전트의 새로운 활동과 발견으로 이어지는지를 검증해야 함.

Playce의 초기 핵심 기술은 다음 세 가지 관점으로 정리할 수 있음.

- **Cross-context Understanding:** 서로 다른 일상 데이터를 연결하여 사용자를 이해하는 기술
- **Incremental Memory Evolution:** 지속적인 Feeding을 통해 사용자 이해가 발전하는 기술
- **Context-driven Autonomous Activity:** 축적된 이해를 기반으로 에이전트가 스스로 새로운 활동을 수행하는 기술

위 기술 요소의 유효성을 우선 확보한 후 Room, Object, Monument, Social Interaction 등 제품 경험으로 확장하는 방향이 적절함.

## 9. Open Issues

- 실제 이미지 입력 및 구조화 출력 지원 여부
- 기존 Claude CLI 기반 구현과의 호환성
- Web Search 도구 활용 가능 범위
- 개인화 데이터의 외부 모델 전송 및 보안 제약
- Memory Evolution의 실질적 개선 효과
- 에이전트 활동의 품질 및 사용자 가치
- Activity Continuity의 구현 범위
- 사용자 Feeding Motivation 및 지속적인 재방문 가능성

본 문서는 기존 feeding-experiment-design.md에 대한 기술 검토 및 보완 제안임. 세부 구현 방식, 추가 비교 조건, 일정 및 우선순위는 확정된 결정이 아니며 실제 구현 결과에 따라 조정 필요.
