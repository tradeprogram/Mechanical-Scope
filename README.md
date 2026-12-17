<p align="center">
  <img src="Mechanical-Scope.png" alt="Mechanical Scope 로고" width="360">
</p>

# Mechanical Scope

Mechanical Scope는 한국어 조사·리서치 작업을 하나로 묶은 Claude Code 스킬입니다. 글쓰기를 맡는 [Mechanical Pen](https://github.com/tradeprogram/Mechanical-Pen)의 짝으로, 글을 쓰기 전 단계인 문헌·사례 조사를 맡습니다.

AI가 만든 조사 보고서는 같은 곳에서 자주 틀립니다.
- 원문에 없는 문장을 인용처럼 붙이기
- 있지 않은 논문이나 DOI를 근거로 대기
- 초록만 읽고 본문을 읽은 것처럼 쓰기
- 여러 출처를 이으면서 원문에 없는 연결과 추정을 끼워 넣기

따라서 Mechanical Scope는 답의 사실 문장마다 원문 구절을 붙이고, 그 구절이 실제 원문에 있는지 스크립트로 대조합니다. 원문 대조를 통과한 구절이 없는 문장은 답에서 자동으로 빠집니다.

![Mechanical Scope 아키텍처](docs/architecture.png)

## 조사 실행 절차

문헌 조사와 사례 조사는 모두 `references/scope_pipeline.md`의 절차로 진행합니다.

1. **되묻기**: 논문 갈래가 있고 범위가 모호할 때만 주제, 시기, 논문 유형을 한 번 묻습니다. 공모전, 보도, 기관 자료 같은 웹 갈래는 묻지 않고 검색을 시작합니다.
2. **계획**: 질문을 하위 과제 네다섯 개로 나눕니다. 기본 갈래는 논문, 공모전 수상 사례, 기관·정책 자료, 언론 보도, 기업·연구실 사례입니다.
3. **동시 수집**: 하위 과제마다 조사원 에이전트를 하나씩 띄워 동시에 찾습니다.
   - 논문은 OpenAlex, Semantic Scholar, Crossref, arXiv, PubMed 같은 무료 DB를 씁니다.
   - 국내 논문은 KCI, KoreaScience, ScienceON, DBpia를 함께 찾고, 구절은 번역하지 않고 한국어 원문 그대로 옮깁니다.
   - 조사원은 구절을 기록하기 직전에 `check --dry`로 원문과 미리 대조합니다. 맞지 않는 구절은 원문에서 가장 가까운 문장으로 통째로 바꾸고, 비슷한 문장이 없으면 지웁니다.
   - 조사원이 이 단계를 건너뛰어도 기록 스크립트(`scope_log.py`)가 같은 대조를 돌려, 원문에 없는 구절은 기록하지 않습니다.
4. **기계 점검**: `scope_check.py check`가 중복 문헌을 묶고, DOI가 실제로 있는지 확인하고, 구절을 원문과 대조합니다. 제목만 본 논문은 초록을, 채택 논문 상위 4편은 공개 전문을 받아 다시 대조합니다.
5. **작성**: 문장마다 근거 구절 번호를 붙여 기록합니다. 답의 틀에는 사실 문장을 직접 쓰지 않고 `{s1}`처럼 문장 번호만 둡니다.
6. **검증**
   - `lint`가 문장의 숫자, 연도, 이름, 기관명 가운데 근거 구절에 없는 것을 찾습니다.
   - 작성자와 다른 검증 에이전트 2개가 서로의 판정을 보지 않고 문장마다 지지, 부분 지지, 불지지를 판정합니다. 두 판정이 다르면 엄한 쪽을 따릅니다.
   - 부분 지지 문장은 구절 범위로 다시 쓰고 한 번만 다시 판정합니다.
7. **답**: 검증된 문장과 인용 번호 [n], 참고문헌을 붙여 보고서로 저장합니다.
   - 답 끝의 검증 집계(지지 수, 원문 대조 수, 읽은 범위, DOI 실재)는 모델이 쓰지 않고 기록에서 계산해 채웁니다.
   - "찾지 못했다"고 쓴 줄에는 실제로 한 검색(검색처, 검색어, 결과 수)을 붙입니다. 맞는 검색 기록이 없으면 빨간색으로 표시합니다.

## 원문 대조 규칙

- 구절은 원문 그대로여야 합니다. 띄어쓰기와 기호 차이는 일치로 봅니다.
- 숫자는 예외입니다. 구절의 숫자는 원문에 그대로 있어야 하고, 소수점과 쉼표를 바꿔 쓴 차이만 같은 값으로 봅니다. 숫자 하나라도 원문에 없으면 나머지 글이 같아도 불일치로 판정합니다.
- 원문은 OpenAlex 초록, 원문 페이지, Semantic Scholar와 Crossref 초록, DOI 착륙 페이지, 공개 PDF 전문 순서로 찾습니다.
- 또한 1차 대조에 실패한 구절은 그 문헌의 공개 전문을 받아 한 번 더 대조합니다.
- 제목만 본 문헌에서는 구절을 만들지 않습니다. 문헌의 읽은 범위(`full`, `abstract`, `page`, `metadata`)는 실제로 읽은 만큼만 적습니다.
- 원문 대조를 통과한 구절이 없는 문장은 화면, 보고서, `lint`가 똑같이 답에서 뺍니다. 요약 문장은 근거 문장이 모두 빠지면 함께 빠집니다.
- 여러 문장을 묶는 요약 문장은 근거 문장에 없는 내용이 섞여 부분 지지를 받으면 답에서 뺍니다. 근거 문장은 본문에 그대로 남습니다.

## 팝업 뷰어

조사를 시작하면 작은 팝업 창(약 860×650)에 조사 흐름이 실시간으로 보입니다.
- 추론, 하위 과제, 검색, 읽은 페이지, 출처 선별, 문장별 근거 구절, 검증 결과를 한 화면에서 봅니다.
- 문장을 누르면 그 문장의 근거 구절과 원문 대조 결과가 나옵니다.
- 팝업 입력창에 후속 질문을 쓰면 서버가 이 컴퓨터의 `claude -p --resume`을 돌려 같은 대화로 이어 갑니다.
- 서버(`scope_server.js`)는 127.0.0.1에만 열리고, 쓰기 요청은 창마다 새로 만든 비밀 키가 있을 때만 받습니다.
- 지운 조사 기록은 영구 삭제하지 않고 `research_runs/_trash/`로 옮깁니다.

## 모듈

상황에 맞는 모듈의 `modules/<모듈>/SKILL.md`를 읽고 따릅니다.

| 상황 | 모듈(순서대로) |
|---|---|
| 학술 문헌 조사, 선행연구 정리 | `literature-review`, `citation-management` |
| 일반 주제·공모전 근거 조사 보고서 | `deep-research`, Claude 앱 내장 스킬 |
| 참고문헌 정리, 서지 형식, DOI 확인 | `citation-management` |
| 다음 연구 주제, 막혔을 때 관점 전환 | `brainstorming-research-ideas`, `creative-thinking-for-research`, `hypothesis-generation` |
| 가설·판정·계산 점검, 근거 등급 | `scientific-critical-thinking` |
| 공모전·사업 시장 규모 | `market-research-reports` |
| 경쟁 서비스, 공공 대체재 비교 | `competitive-brief` |

## 시험 결과

고정 시험 질문 3개로 조사 전체를 돌려 측정했습니다. 질문은 논문 중심, 국내외 사례 중심, 국내 자료 중심으로 하나씩입니다. 표의 값은 2026년 12월 17일 판의 결과입니다.

| 지표 | 논문 중심 | 사례 중심 | 국내 중심 |
|---|---|---|---|
| 걸린 시간(초) | 585 | 466 | 417 |
| 찾은 출처 / 채택 | 26 / 20 | 36 / 26 | 25 / 22 |
| 기록 구절 수 | 56 | 70 | 47 |
| 기록 구절 원문 일치율 | 1.000 | 1.000 | 1.000 |
| 답 근거 구절 원문 일치율 | 1.000 | 1.000 | 1.000 |
| 문장 지지율 | 1.000 | 0.968 | 1.000 |
| DOI 실재율 | 1.000 | 1.000 | 1.000 |
| 기록 단계에서 막은 구절 | 0 | 0 | 0 |
| 두 검증 판정 일치 | 29/29 | 31/31 | 26/26 |
| 손으로 쓴 집계 숫자 줄 | 0 | 0 | 0 |
| 검색 기록 없는 "찾지 못했다" 줄 | 0 | 0 | 0 |

- 다만 미리 대조를 넣기 전 판에서는 기록 구절 가운데 6개가 원문과 맞지 않았습니다. 이 구절들은 답의 근거로 쓰이지 않았지만 기록에는 남아 있었습니다.
- 사례 중심 질문의 부분 지지 1개는 여러 사례를 묶은 요약 문장입니다. 두 검증 모두 고쳐 쓴 뒤에도 부분 지지로 판정해 답에서 뺐습니다.
- 집계를 자동으로 채우기 전 판에서는 조사 9건 가운데 3건에서 모델이 쓴 집계 숫자가 실제 기록과 달랐습니다. 예를 들어 전문을 읽은 문헌을 8편으로 적었지만 기록에는 10편이었습니다.
- 검증 에이전트를 2개로 늘리면서 평균 시간이 약 1분 늘었습니다.
- 숫자 대조를 넣은 뒤 지난 기록의 구절 299개를 다시 대조했을 때 판정이 바뀐 구절은 없었습니다. 숫자를 일부러 바꾼 시험 구절 2개는 모두 불일치로 걸렸습니다.
- 특히 맞지 않던 구절 5개를 다시 대조해 보니 4개는 조사원이 원문을 줄이거나 바꿔 쓴 것이었고, 1개는 원문 어디에도 비슷한 문장이 없었습니다.

## 설치

```bash
git clone https://github.com/tradeprogram/Mechanical-Scope.git
```

```bash
cp -r Mechanical-Scope/skills/mechanical-scope ~/.claude/skills/
```

필요한 것:
- Python 3과 패키지 `pymupdf`, `requests`.
- Node.js: 뷰어 서버용이며 추가로 설치할 패키지는 없습니다.
- Microsoft Edge 또는 Chrome: 팝업 창을 띄웁니다.
- 로그인된 `claude` 명령: 팝업에서 후속 질문을 이어 갈 때 씁니다. 사용량은 쓰는 사람의 Claude 요금제에서 나갑니다.

```bash
pip install pymupdf requests
```

- 팝업 창 위치 잡기는 Windows 기준으로 작성했습니다. 다른 운영체제에서는 `--no-popup`으로 서버만 띄우고 출력된 주소를 브라우저로 엽니다.
- Claude Code를 다시 시작하면 `mechanical-scope`가 스킬 목록에 나타납니다. 모듈은 목록에 따로 나오지 않고, 필요할 때 읽어 씁니다.

## 점검 명령

조사 기록 폴더(`RUN`)를 첫 인자로 줍니다.

```bash
python -X utf8 ~/.claude/skills/mechanical-scope/scripts/scope_check.py RUN check
```

```bash
python -X utf8 ~/.claude/skills/mechanical-scope/scripts/scope_check.py RUN check --dry RUN/_tmp/t1.jsonl
```

```bash
python -X utf8 ~/.claude/skills/mechanical-scope/scripts/scope_check.py RUN lint
```

```bash
python -X utf8 ~/.claude/skills/mechanical-scope/scripts/scope_viewer.py RUN
```

| 명령 | 하는 일 |
|---|---|
| `check` | 중복 문헌 묶기, DOI 실재 확인, 구절 원문 대조 |
| `check --dry 파일` | 기록 전 미리 대조, 맞지 않는 구절에 원문에서 가장 가까운 문장 안내 |
| `full N` | 채택 논문 상위 N편의 공개 PDF 전문 받기 |
| `gaps [연도]` | 채택 논문의 인용망에서 빠뜨린 핵심 논문 후보 찾기 |
| `kr "영문" "한글" [연도]` | 국내 논문 후보 찾기 |
| `lint` | 문장의 숫자·이름이 근거 구절에 있는지 확인 |
| `render 틀.md 결과.md` | 검증된 문장과 인용 번호, 참고문헌을 붙여 보고서 저장 |

## 저장소 구조

```
skills/
  mechanical-scope/
    SKILL.md                 스킬 본체 + 모듈 안내표
    references/
      scope_pipeline.md      조사 실행 절차
      scope_viewer.md        팝업 뷰어 운영과 화면 설계
    scripts/
      scope_log.py           조사 기록(events.jsonl)
      scope_check.py         원문 대조, DOI 확인, lint, 보고서 저장
      scope_viewer.py        팝업 뷰어 실행
      scope_server.js        뷰어 서버(127.0.0.1)
      viewer/index.html      뷰어 화면
    modules/                 literature-review, citation-management, brainstorming-research-ideas,
                             creative-thinking-for-research, hypothesis-generation,
                             scientific-critical-thinking, market-research-reports, competitive-brief
docs/
  architecture.png           위 아키텍처 그림
  make_architecture.py       아키텍처 그림 생성 코드
```

## 라이선스와 원저작자

모듈의 바탕 코드는 아래 원저작자의 공개 스킬입니다. 각 모듈 폴더의 `LICENSE`와 `SOURCE.txt`를 그대로 두었으니, 옮기거나 배포할 때 함께 두어야 합니다.

| 위치 | 라이선스 | 저작권자 |
|---|---|---|
| `modules/literature-review` | MIT | K-Dense Inc. (claude-scientific-writer) |
| `modules/citation-management` | MIT | K-Dense Inc. (claude-scientific-writer) |
| `modules/hypothesis-generation` | MIT | K-Dense Inc. (claude-scientific-writer) |
| `modules/scientific-critical-thinking` | MIT | K-Dense Inc. (claude-scientific-writer) |
| `modules/market-research-reports` | MIT | K-Dense Inc. (claude-scientific-writer) |
| `modules/brainstorming-research-ideas` | MIT | Claude AI Research Skills Contributors |
| `modules/creative-thinking-for-research` | MIT | Claude AI Research Skills Contributors |
| `modules/competitive-brief` | Apache 2.0 | Anthropic (product-management 플러그인) |

- `deep-research` 모듈은 Claude 앱 내장 스킬을 그대로 쓰며, 라이선스 파일이 없어 이 저장소에는 넣지 않았습니다. Claude 앱의 `anthropic-skills:deep-research`가 같은 역할을 합니다.
- 모듈 파일은 원본을 고치지 않았습니다. 조사 절차와 기록 방식은 스킬 본체의 `references/`와 `scripts/`에 따로 두었습니다.
