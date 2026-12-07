"""설계 문서 3·4·5장의 스키마를 JSON Schema로 옮긴 것.
id·source·sample_ref·timestamp 는 코드가 채우고, 모델은 summary 와 claims 만 만든다."""

CLAIM_TYPES = ["entity", "experience", "interest", "preference", "intent", "relationship"]
CLAIM_KINDS = ["observed", "user_stated", "inferred"]  # 리뷰 3.3: 사용자 진술을 추론과 분리
NOT_OBSERVED = {"preference", "intent", "relationship"}  # 가정: 이 셋은 observed 불가. 메모에 직접 적혀 있으면 user_stated, 아니면 inferred
USER_STATED_SOURCES = {"note", "scrap"}  # 가정: 메모, 그리고 스크린샷 속 '사용자가 직접 쓴' 글(메모 앱·검색어·직접 입력)만 user_stated
INTENTIONAL_SOURCES = {"note", "scrap"}  # 가정: 사용자가 일부러 적거나 저장한 소스. 갤러리 사진은 기록이라 제외
OBSERVED_MIN_CONF = 0.8  # 가정: observed 는 0.8 이상만
ACTIVITY_TYPES = ["explore", "connect", "generate", "suggest"]
CAPABILITIES = ["context_discovery", "context_extension", "context_fusion", "context_seeking", "activity_continuity"]  # 리뷰 3.4

CONTEXT_RECORD = {
    "type": "object",
    "properties": {
        "summary": {"type": "string", "maxLength": 80},
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": CLAIM_KINDS},
                    "type": {"type": "string", "enum": CLAIM_TYPES},
                    "value": {"type": "string", "maxLength": 40},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "evidence": {"type": "string", "maxLength": 120},
                },
                "required": ["kind", "type", "value", "confidence", "evidence"],
            },
        },
    },
    "required": ["summary", "claims"],
}

MEMORY_UPDATE = {
    "type": "object",
    "properties": {
        "decisions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "claim_index": {"type": "integer"},
                    "action": {"type": "string", "enum": ["new", "reinforce", "contradict", "ignore"]},
                    "target_id": {"type": "string", "description": "reinforce·contradict 일 때 기존 memory_item id"},
                    "value": {"type": "string", "maxLength": 40, "description": "new 일 때 저장할 대표 표현(같은 뜻은 합친다)"},
                    "reason": {"type": "string", "maxLength": 120},
                },
                "required": ["claim_index", "action", "reason"],
            },
        }
    },
    "required": ["decisions"],
}

ACTIVITY_CANDIDATES = {
    "type": "object",
    "properties": {
        "candidates": {
            "type": "array",
            "minItems": 5,
            "maxItems": 5,
            "items": {
                "type": "object",
                "properties": {
                    "activity_type": {"type": "string", "enum": ACTIVITY_TYPES},
                    "capability": {"type": "string", "enum": CAPABILITIES},
                    "goal": {"type": "string", "maxLength": 100},
                    "previous_activity_refs": {"type": "array", "items": {"type": "string"}},
                    "grounding": {"type": "array", "items": {"type": "string"}},
                    "why_now": {"type": "string", "maxLength": 120},
                    "relevance": {"type": "integer", "minimum": 1, "maximum": 5},
                    "novelty": {"type": "integer", "minimum": 1, "maximum": 5},
                    "feasibility": {"type": "integer", "minimum": 1, "maximum": 5},
                },
                "required": ["activity_type", "capability", "goal", "grounding", "previous_activity_refs", "why_now", "relevance", "novelty", "feasibility"],
            },
        }
    },
    "required": ["candidates"],
}

ACTIVITY_RESULT = {
    "type": "object",
    "properties": {
        "activity_type": {"type": "string", "enum": ACTIVITY_TYPES},
        "goal": {"type": "string"},
        "result": {"type": "string"},
        "capability": {"type": "string", "enum": CAPABILITIES},
        "grounding": {"type": "array", "items": {"type": "string"}},
        "previous_activity_refs": {"type": "array", "items": {"type": "string"}},
        "external_sources": {"type": "array", "items": {"type": "string"}, "description": "실제로 열어 본 웹 출처 URL. 모델 자체 지식이면 비움"},
        "why_now": {"type": "string"},
        "follow_up_candidates": {"type": "array", "items": {"type": "string"}, "maxItems": 3},
        "used_web": {"type": "boolean", "description": "실제로 웹 검색을 썼는지"},
    },
    "required": ["activity_type", "capability", "goal", "result", "grounding", "previous_activity_refs",
                 "external_sources", "why_now", "follow_up_candidates", "used_web"],
}

# 리뷰 3.2: 교차 맥락 이해. 서로 다른 레코드를 잇는 관계와 그로부터 나온 가설.
CROSS_CONTEXT = {
    "type": "object",
    "properties": {
        "relations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "context_refs": {"type": "array", "items": {"type": "string"}, "minItems": 2},
                    "relation": {"type": "string", "maxLength": 120, "description": "레코드들이 어떻게 이어지는지"},
                    "hypothesis_type": {"type": "string", "enum": CLAIM_TYPES},
                    "hypothesis": {"type": "string", "maxLength": 60, "description": "개별 레코드만으로는 알기 어려운 관심사·취향·의도"},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "evidence": {"type": "string", "maxLength": 200},
                    "memory_refs": {"type": "array", "items": {"type": "string"}, "description": "관련된 기존 memory_item id"},
                },
                "required": ["context_refs", "relation", "hypothesis_type", "hypothesis", "confidence", "evidence", "memory_refs"],
            },
        }
    },
    "required": ["relations"],
}
