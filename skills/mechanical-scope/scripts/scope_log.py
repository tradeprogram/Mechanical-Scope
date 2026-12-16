# -*- coding: utf-8 -*-
r"""
mechanical-scope 조사 기록 — 조사 한 건의 모든 사건을 RUN 폴더의 events.jsonl에 한 줄씩 쌓는다(뷰어가 이 파일을 읽어 실시간으로 그림).
Liner Deep Research Agent API의 이벤트 구조(data-search-tasks → search-step → references → chunks → text)를 본떠, 그 위에 선별 점수와 검증 판정 칸을 더했다.

사용
  python scope_log.py RUN 종류 키=값 키=값 ...      사건 하나 기록(값은 JSON으로 읽히면 JSON, 아니면 문자열)
  python scope_log.py RUN -  < 사건들.jsonl          여러 사건을 한꺼번에(한 줄에 JSON 하나, "type" 필수)
  python scope_log.py RUN status                     지금까지의 집계를 출력(기록하지 않음)

종류(type)와 주요 키 — 같은 id로 다시 기록하면 나중 값이 덮어쓴다
  run      title question mode(web|scholar|mixed) lang
  think    text                                       추론 상자에 한 문단(연속 기록은 한 상자로 묶임, 다음 사건이 오면 "추론 완료 ›"로 접힘)
  say      text                                       대화 본문 글(진행 설명: "후보를 찾았습니다. 핵심 소스를 확인하겠습니다")
  read     url [title] [ref]                          "읽음 · 도메인" 줄(원문 페이지를 실제로 열어 읽었을 때만)
  suggest  title items=["**강조어**가 들어간 후속 질문", ...]   답변 끝 후속 질문 칩(누르면 복사)
  ask      id idx total question multi(true|false) options=[{"label":..,"desc":..},...]   되묻기 카드(채팅 창 질문과 같은 내용)
  answer   id chosen=[라벨,...] [other] [skip=true]    사용자가 채팅 창에서 고른 답
  output   name kind(report|notes|table|mindmap) [path] [href(RUN 폴더 기준 상대 경로)]   결과물 카드
  stage    stage(plan|search|screen|write|verify|done) [msg]
  task     id title status(pending|in_progress|completed|failed) [kind(scholar|web)] [agent] [msg]
  step     task round query source(WebSearch|WebFetch|OpenAlex|SemanticScholar|Crossref|arXiv|PubMed|...) [hits] [msg]
  ref      id [task] title [authors] [year] [venue] [doi] [url] [db] [kind(journal|preprint|conference|report|web|news|contest|gov|book)] [date] [cites] [pdf]
           [read(full|abstract|page|metadata)] [score={"rel":1-5,"venue":0-2,"cite":..,"recency":..}] [decision(keep|drop|pending)] [reason] [doi_ok(true|false)]
  chunk    id ref quote [loc]
  sent     id text [section] [chunks=[...]] [kind=synth from=[근거 문장 id,...]]   종합 문장(요약·결론)은 구절 대신 근거 문장을 단다
  verdict  sent label(support|partial|unsupported) [chunk] [note]
  note     text [who]
  metric   name value [note]
함수 정의 없이 인라인.
"""
import sys, os, json, time, re

TYPES = {"run", "think", "say", "read", "ask", "answer", "stage", "task", "step", "ref", "chunk", "sent", "verdict", "note", "metric", "output", "suggest",
         "user", "reply", "act", "job"}   # 뒤 넷은 서버가 쓰는 종류(손으로 넣을 일은 거의 없음)
# 값 목록(2026-12-13): 목록 밖 값은 흔한 별칭이면 바꾸고, 아니면 그 칸만 빼고 알린다(뷰어 집계가 어긋나지 않게)
ENUM = {("ref", "decision"): {"keep", "drop", "pending"}, ("ref", "read"): {"full", "abstract", "page", "metadata"},
        ("ref", "kind"): {"journal", "preprint", "conference", "report", "web", "news", "contest", "gov", "book", "book_chapter", "thesis", "dataset"},
        ("task", "status"): {"pending", "in_progress", "completed", "failed"}, ("task", "kind"): {"scholar", "web"},
        ("verdict", "label"): {"support", "partial", "unsupported"}, ("sent", "kind"): {"fact", "synth"}, ("stage", "stage"): {"plan", "search", "screen", "write", "verify", "done"}}
ALIAS = {"snippet": "metadata", "title": "metadata", "title_only": "metadata", "fulltext": "full", "full_text": "full", "pdf": "full", "html": "page", "webpage": "page",
         "maybe": "pending", "undecided": "pending", "exclude": "drop", "excluded": "drop", "include": "keep", "included": "keep",
         "other": "web", "blog": "web", "company": "web", "article": "journal", "paper": "journal", "proceedings": "conference", "chapter": "book_chapter", "press": "news",
         "done": "completed", "complete": "completed", "running": "in_progress", "error": "failed",
         "supported": "support", "partially": "partial", "partial_support": "partial", "not_supported": "unsupported", "unsupport": "unsupported", "none": "unsupported"}
if len(sys.argv) < 3:
    print(__doc__); sys.exit(2)
RUN = os.path.abspath(sys.argv[1]); KIND = sys.argv[2]
os.makedirs(RUN, exist_ok=True)
EV = os.path.join(RUN, "events.jsonl")

if KIND == "status":
    st = {"tasks": {}, "refs": {}, "chunks": 0, "sents": 0, "verdicts": {}, "steps": 0, "stage": None, "title": None}
    if os.path.exists(EV):
        for line in open(EV, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except Exception:
                continue
            t = e.get("type")
            if t == "run":
                st["title"] = e.get("title", st["title"])
            elif t == "stage":
                st["stage"] = e.get("stage")
            elif t == "task":
                st["tasks"].setdefault(e.get("id"), {}).update(e)
            elif t == "ref":
                st["refs"].setdefault(e.get("id"), {}).update(e)
            elif t == "chunk":
                st["chunks"] += 1
            elif t == "sent":
                st["sents"] += 1
            elif t == "step":
                st["steps"] += 1
            elif t == "verdict":
                st["verdicts"][e.get("sent")] = e.get("label")
    tk = list(st["tasks"].values()); rf = list(st["refs"].values())
    vl = list(st["verdicts"].values())
    print("조사:", st["title"], "| 단계:", st["stage"])
    print("하위 과제: %d개 (완료 %d, 진행 %d, 대기 %d)" % (len(tk), sum(x.get("status") == "completed" for x in tk), sum(x.get("status") == "in_progress" for x in tk), sum(x.get("status") == "pending" for x in tk)))
    print("검색 라운드: %d | 출처: %d개 (채택 %d, 탈락 %d) | 구절: %d | 문장: %d" % (st["steps"], len(rf), sum(x.get("decision") == "keep" for x in rf), sum(x.get("decision") == "drop" for x in rf), st["chunks"], st["sents"]))
    if vl:
        print("검증: 지지 %d, 부분 %d, 불지지 %d (지지율 %.0f%%)" % (vl.count("support"), vl.count("partial"), vl.count("unsupported"), 100 * vl.count("support") / len(vl)))
    sys.exit(0)

EVS = []
if KIND == "-":
    for line in sys.stdin.read().splitlines():
        line = line.strip()
        if line:
            EVS.append(json.loads(line))
else:
    e = {"type": KIND}
    for a in sys.argv[3:]:
        k, _, v = a.partition("=")
        try:
            e[k] = json.loads(v)
        except Exception:
            e[k] = v
    EVS.append(e)
bad = [e.get("type") for e in EVS if e.get("type") not in TYPES]
if bad:
    print("알 수 없는 종류:", bad, "→ 허용:", sorted(TYPES)); sys.exit(2)
for e in EVS:
    for (tp, k), ok in ENUM.items():
        if e.get("type") == tp and k in e and e[k] not in ok:
            v = str(e[k]).strip().lower()
            if v in ok:
                e[k] = v
            elif ALIAS.get(v) in ok:
                print("값 바꿈: %s %s.%s=%s → %s" % (tp, e.get("id", e.get("sent", "")), k, e[k], ALIAS[v])); e[k] = ALIAS[v]
            else:
                print("값 뺌(허용: %s): %s %s.%s=%s" % ("|".join(sorted(ok)), tp, e.get("id", e.get("sent", "")), k, e[k])); e.pop(k)
    if e.get("type") in ("sent", "say", "think", "note") and re.search(r"[\u4e00-\u9fff]", str(e.get("text", ""))):
        print("경고: 한자가 섞임(한국어로 고쳐 다시 기록):", e.get("id", e.get("type")), str(e.get("text"))[:60])

# 기록 전 원문 대조(2026-12-16, 할루시네이션 방지): 원문 구절(quote)이 든 chunk가 들어오면 기록하기 전에 scope_check.py check --dry를 돌려
# 원문에 없는 구절은 기록하지 않고, 원문에서 가장 가까운 문장을 알려 준다. 조사원이 미리 대조를 건너뛰어도 여기서 막힌다.
# 원문을 못 받은 구절(None)은 그대로 기록하고 본 check가 다시 판정한다. 대조가 실패(시간 초과 등)하면 막지 않고 경고만 한다.
# 끄기: 환경 변수 SCOPE_NO_PRECHECK=1(scope_check.py가 대조 결과를 쓸 때 사용).
REFUSED = []
if os.environ.get("SCOPE_NO_PRECHECK") != "1" and any(e.get("type") == "chunk" and str(e.get("quote") or "").strip() for e in EVS):
    os.makedirs(os.path.join(RUN, "_tmp"), exist_ok=True)
    PF = os.path.join(RUN, "_tmp", "_precheck_%d_%d.jsonl" % (os.getpid(), int(time.time() * 1000)))
    open(PF, "w", encoding="utf-8").write("\n".join(json.dumps(e, ensure_ascii=False) for e in EVS))
    import subprocess
    t0 = time.time(); rs = {}
    try:
        subprocess.run([sys.executable, "-X", "utf8", os.path.join(os.path.dirname(os.path.abspath(__file__)), "scope_check.py"), RUN, "check", "--dry", PF],
                       capture_output=True, timeout=240, env=dict(os.environ, SCOPE_NO_PRECHECK="1"))
        rs = json.load(open(PF + ".result.json", encoding="utf-8"))
    except Exception as x:
        print("경고: 기록 전 원문 대조를 못 돌림(%s) — 구절은 기록하고 본 check에서 판정" % type(x).__name__)
    for p_ in (PF, PF + ".result.json"):
        try:
            os.remove(p_)
        except OSError:
            pass
    keep_ = []
    for e in EVS:
        r_ = rs.get(e.get("id")) if e.get("type") == "chunk" and str(e.get("quote") or "").strip() else None
        if r_ and r_.get("ok") is False:
            REFUSED.append((e, r_))
        else:
            if r_ and r_.get("ok") in (True, "approx"):
                e["quote_ok"] = r_["ok"]
            keep_.append(e)
    EVS = keep_
    nq = sum(1 for v in rs.values())
    if rs:
        print("기록 전 원문 대조: 구절 %d개 중 원문에 없음 %d개(기록 안 함), %.0f초" % (nq, len(REFUSED), time.time() - t0))
    for e, r_ in REFUSED:
        print("  - %s 기록 안 함(원문에 없음): %s" % (e.get("id"), str(e.get("quote"))[:120]))
        if r_.get("nummiss"):
            print("      원문에 그대로 없는 숫자: %s" % ", ".join(r_["nummiss"]))
        print("      원문에서 가장 가까운 문장(겹침 %.2f): %s" % (r_.get("score") or 0, r_.get("near") if (r_.get("score") or 0) >= 0.3 else "(비슷한 문장 없음 — 이 구절은 빼거나 원문을 다시 열어 그대로 옮길 것)"))
    if REFUSED:   # 집계용(시험 묶음이 셈): 막은 구절 수와 id
        EVS.append({"type": "metric", "name": "precheck_refused", "value": len(REFUSED), "note": ", ".join(str(e.get("id")) for e, r_ in REFUSED)})
        print("  같은 내용이면 quote를 그 문장으로 통째로 바꿔(줄이거나 바꿔 쓰지 않음) 같은 id로 다시 기록하고, 비슷한 문장이 없으면 그 구절을 버린다.")

# 여러 서브에이전트가 동시에 쓰므로 잠금 파일로 한 번에 하나씩
LOCK = os.path.join(RUN, ".events.lock"); fd = None
for i in range(400):
    try:
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY); break
    except FileExistsError:
        try:
            if time.time() - os.path.getmtime(LOCK) > 10:
                os.remove(LOCK)
        except OSError:
            pass
        time.sleep(0.025)
try:
    with open(EV, "a", encoding="utf-8") as f:
        for e in EVS:
            e.setdefault("t", round(time.time(), 3))
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
finally:
    if fd is not None:
        os.close(fd)
        try:
            os.remove(LOCK)
        except OSError:
            pass
print("기록 %d건 → %s" % (len(EVS), EV))
if REFUSED:
    sys.exit(3)   # 원문에 없는 구절이 있었음(나머지는 기록됨)
