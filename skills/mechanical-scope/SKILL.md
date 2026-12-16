---
name: mechanical-scope
description: 연구실의 조사·리서치 작업 전부를 맡는 묶음(mechanical 시리즈, mechanical-pen의 짝) — 학술 문헌 조사·선행연구 정리·참고문헌 관리·인용 원문 대조, 일반 주제·공모전 근거 조사 보고서(여러 갈래 동시 조사), 연구 아이디어·가설 세우기·주장 근거 비판 점검, 공모전·사업 시장 규모·경쟁 서비스 조사. "조사", "리서치", "문헌", "선행연구", "참고문헌", "레퍼런스 찾아", "인용 확인", "사례 조사", "근거 보강", "딥리서치", "아이디어", "가설", "시장성", "경쟁사"를 말하면 스킬 이름을 듣지 않아도 먼저 이 스킬을 불러 아래 안내표의 모듈 SKILL.md를 읽고 따른다.
---

# mechanical-scope (2026-12-11 조사 스킬 합침)

2026-12-11 사용자 지시: "mechanical-pen 처럼 이거도 하나의 리서치 스킬로 융합해서 더 디벨롭" → 실제로 쓴 조사 스킬만 모아 하나로 합침.
스킬 폴더: 보통 `~/.claude/skills/mechanical-scope`. 아래에서 `<SKILL>`은 이 폴더를 가리킨다.
조사 기록과 실험 자료는 스킬 폴더 안에 두지 않고 스킬 폴더 밖(예: 스킬 폴더와 같은 위치의 `research_runs\`)에 둔다.

## 쓰는 법
1. 아래 표에서 상황에 맞는 모듈의 `modules/<모듈>/SKILL.md`를 **Read로 먼저 읽는다**(이 파일은 안내판이다).
2. 모듈 안의 `references/`·`scripts/`·`assets/` 경로는 그 모듈 폴더 기준이다.
3. 모듈 본문에 원래 스킬 이름(예: `claude-scientific-writer:citation-management`)이 나오면 이 폴더의 같은 이름 모듈로 읽는다. 원본 스킬은 설정에서 꺼 두었다.
4. 응답에 쓰는 조합을 한 줄로 밝힌다(예: "mechanical-scope(literature-review → citation-management)").

**조사 실행 절차(2026-12-11)**: `deep-research`·`literature-review`로 하는 조사(검색 3번 이상)는 `references/scope_pipeline.md`(뷰어 띄우기·화면 설계·개발 기록은 `references/scope_viewer.md`)를 먼저 읽고 그 절차로 돈다 — 조사 시작 때 사용자에게 묻지 않고 바로 `scripts/scope_viewer.py`로 Liner 형식 팝업 창(기본: Liner 크기 약 860×650, Claude 앱 창 바깥 빈자리 — 자리가 없으면 다른 모니터, 2026-12-13)을 띄우고, 추론·되묻기·하위 과제·검색·출처 선별·문장별 근거·검증을 `scripts/scope_log.py`로 기록한다. 모듈 본문의 절차와 겹치면 기록 방식은 이 문서를 따르고, 내용(검색 DB·인용 형식)은 모듈을 따른다.

| 상황 | 모듈(순서대로) | 비고 |
|---|---|---|
| 학술 문헌 조사·선행연구 정리(논문·연구계획서·보고서용) | `literature-review` → `citation-management` | 무료 DB(PubMed·arXiv·Semantic Scholar·OpenAlex·Crossref). 실존을 확인한 문헌만 쓴다 |
| 일반 주제·공모전 근거 조사 보고서(사례·제도·현황·법규) | `deep-research` | 주제를 3–5갈래로 나눠 하위 에이전트로 동시 조사한 뒤 보고서로 묶음 |
| 참고문헌 정리·서지 형식·DOI 확인 | `citation-management` | 투고 직전 인용 실존 검증은 `academic-research-skills:academic-paper`(citation-check 모드)를 그대로 쓴다(그 스킬의 한 모드라 떼어 오지 않음) |
| 다음 연구 주제·후속 연구·막혔을 때 관점 전환 | `brainstorming-research-ideas` → 새 조합이 필요하면 `creative-thinking-for-research` → `hypothesis-generation` | 사용자 자료·장비(이 PC는 GPU 없음, 연구실 서버 RTX 5090 1장)·기간 안에서 실행 가능한지 함께 표시 |
| 가설·판정·계산이 맞는지, 근거 등급 점검 | `scientific-critical-thinking` | 남의 논문 심사가 아니라 내 주장 점검용 |
| 공모전·사업 시장 규모·수익 모델 | `market-research-reports` | 원래 꺼 두었던 스킬(10-06 1회 사용). 공모전 시장성 근거가 필요할 때만 |
| 경쟁 서비스·무료 공공 대체재 비교 | `competitive-brief` | 공모전·사업계획서 차별성 근거 |

## 실제 사용 기록(2026-12-11 대화 기록 166개 분석, 겹친 기록 제외)
- 스킬 호출: `deep-research` 6, `literature-review` 5, `brainstorming-research-ideas` 3, `scientific-critical-thinking` 3, `hypothesis-generation` 2, `citation-management`·`creative-thinking-for-research`·`market-research-reports`·`competitive-brief` 각 1.
- 스킬 없이 직접 한 조사가 훨씬 많다: `WebSearch` 1,587회, `WebFetch` 2,063회, 조사용 일반 에이전트 약 45건.
- 그 에이전트 조사에서 되풀이된 유형(다음 개발 대상): ① 주제 갈래 나눠 동시 조사, ② 원문 확보·대조(미확인 참고문헌 대조, 기존 참고문헌 검증·대체), ③ 연구실·저자 논문 틀 분석, ④ 공모전 근거(법규·시장성·오경보 비용·현장 피해 자료), ⑤ 모범 사례 수집(포스터·사진·발표 자료).
- 뺀 것: `academic-research-skills:deep-research`, `ai-research-workflows:researching`(둘 다 사용 0회, 설정에서 끔). `verifying-external-behavior`는 API 확인용이라 이 묶음에 넣지 않고 따로 둔다.

## 공통 규칙(사용자 확정, mechanical-pen과 같음)
- 응답·진행 안내는 한국어, 스크립트는 함수 정의(def) 없이 인라인, 원본 덮어쓰기 금지.
- 사실 문장은 원문을 확인한 근거가 있을 때만(근거 대장). 요약 노트·이전 원고·검색 결과 요약은 단서일 뿐이다.
- 수치는 원문·결과 파일에서만 옮기고, 지어내지 않는다.
- 사용자 이름·이메일·과제명을 외부 검색어·요청에 넣지 않는다.

## 공개 저장소 판
- `deep-research` 모듈은 Claude 앱 내장 스킬(`anthropic-skills:deep-research`)을 고치지 않고 복사한 것이고 라이선스 파일이 없어 공개 저장소에는 넣지 않았다. 표에서 `deep-research`를 가리키면 Claude 앱의 `anthropic-skills:deep-research`를 쓴다.

## 출처
각 모듈 폴더의 `SOURCE.txt`(원래 플러그인·판)와 `LICENSE`(원저작자)를 옮기거나 배포할 때 함께 둔다.
