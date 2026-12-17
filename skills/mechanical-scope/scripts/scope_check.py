# -*- coding: utf-8 -*-
r"""
mechanical-scope 점검·렌더 스크립트(2026-12-13) — 처리기(모델)가 하던 기계적 확인을 몇 초짜리 스크립트로 옮김.

사용
  python -X utf8 scope_check.py RUN check
      ① 중복 문헌 묶기: DOI 또는 정리한 제목이 같으면 하나만 남기고 나머지는 decision=drop(reason "중복 → id"), 그 구절은 남긴 문헌으로 옮김
      ② DOI 실재: doi.org 핸들 API(Crossref·DataCite·KCI 등 등록처 무관)로 확인 → ref.doi_ok
      ③ 구절 원문 대조: OpenAlex 초록(DOI가 있을 때)과 원문 페이지(read=page|full, url)를 내려받아 구절이 실제로 있는지 → chunk.quote_ok
         true(그대로 있음) | "approx"(낱말 4개 묶음의 60% 이상 일치) | false(원문을 받았는데 없음 — 번역·의역·지어냄 의심) | "metadata"(제목만 본 문헌: 근거 아님)
         원문을 못 받으면 기록하지 않음(미확인)
      ④ 형식 점검: decision·read·kind 값이 정해진 목록 밖이면 경고
      결과는 scope_log.py로 events.jsonl에 덧붙이고, 요약과 "근거 약한 문장" 목록을 출력한다. 내려받은 원문은 RUN\_tmp\src\에 저장(다시 돌리면 재사용).
  python -X utf8 scope_check.py RUN full [N=4]
      공개 전문: 채택 논문 중 초록만 읽은 상위 N편(관련도·인용 점수 순)의 공개 PDF를 OpenAlex·arXiv 주소로 받아 _tmp\src\<id>.full.txt로 글자 추출. check가 이 파일도 원문으로 대조.
  python -X utf8 scope_check.py RUN lint
      검증 전 기계 점검: 문장의 숫자·연도·영문 이름·따옴표 인용·국문 기관/지명이 연결 구절(종합 문장은 근거 문장)에 실제로 있는지. 없으면 그 문장과 표현을 출력.
  python -X utf8 scope_check.py RUN check --dry _tmp\t1.jsonl
      조사원 미리 대조: 임시 기록 파일의 구절을 events에 넣지 않고 원문과 대조, 안 맞으면 원문에서 가장 가까운 문장을 보여 줌.
  python -X utf8 scope_check.py RUN render 틀.md 결과.md
      답 틀의 {s1} 자리를 검증된 문장 + 인용 번호 [n]으로 바꾸고 끝에 참고문헌을 붙여 결과.md로 저장(문서로 저장·다른 프로그램에서 읽는 용).
      불지지(unsupported) 문장은 빼고, 틀에 없는 id·{sN} 없이 쓴 긴 서술 줄은 경고한다.
  python -X utf8 scope_check.py RUN merge _tmp\verdict_v1.jsonl _tmp\verdict_v2.jsonl [--re]
      두 검증 합치기(2026-12-17): 검증 에이전트 2개의 판정 파일을 문장마다 엄한 쪽(support < partial < unsupported)으로 합쳐 verdict로 기록, 일치율 출력. --re는 재판정(note 앞에 "재판정:").
  python -X utf8 scope_check.py RUN gaps [시작 연도]
      빠뜨린 핵심 논문 후보: 채택 논문(DOI) 여럿이 함께 참고한 논문과 채택 논문을 여럿 인용한 논문(OpenAlex 인용망), 이미 찾은 것은 뺌, 초록은 _tmp\src\gap_W….abstract.txt.
  python -X utf8 scope_check.py RUN kr "영문 검색어" "한글 검색어" [시작 연도]
      국내 논문 후보를 키 없이 한 번에(OpenAlex 한국 저자 필터·한국어 검색, Crossref 한국어 검색). KCI 검색 페이지는 세션·스크립트가 필요해 직접 못 긁음(2026-12-13 확인).
함수 정의 없이 인라인.
"""
import sys, os, json, re, subprocess, html, collections

if len(sys.argv) < 3:
    print(__doc__); sys.exit(2)
RUN = os.path.abspath(sys.argv[1]); MODE = sys.argv[2]
EV = os.path.join(RUN, "events.jsonl")
LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scope_log.py")
ev = []
for line in open(EV, encoding="utf-8"):
    line = line.strip()
    if line:
        try:
            ev.append(json.loads(line))
        except Exception:
            pass
DRY = None; dry_ids = set()
if "--dry" in sys.argv:   # 조사원 미리 대조(2026-12-16): 임시 기록 파일의 문헌·구절을 events에 넣지 않고 원문 대조만, 안 맞으면 원문에서 가장 가까운 문장을 보여 줌
    DRY = sys.argv[sys.argv.index("--dry") + 1]
    DRY = DRY if os.path.isabs(DRY) else os.path.join(RUN, DRY)
    for line in open(DRY, encoding="utf-8"):
        line = line.strip()
        if line:
            try:
                e_ = json.loads(line); ev.append(e_)
                if e_.get("type") == "chunk" and e_.get("id"):
                    dry_ids.add(e_["id"])
            except Exception:
                pass
refs, chunks, sents, verdicts = {}, {}, {}, {}
for e in ev:
    t = e.get("type")
    if t == "ref" and e.get("id"):
        refs.setdefault(e["id"], {}).update(e)
    elif t == "chunk" and e.get("id"):
        chunks.setdefault(e["id"], {}).update(e)
    elif t == "sent" and e.get("id"):
        sents.setdefault(e["id"], {}).update(e)
    elif t == "verdict" and e.get("sent"):
        verdicts[e["sent"]] = e
if MODE in ("lint", "render"):
    # 답 틀 점검(2026-12-17): ① {stats} 자리를 기록에서 계산한 검증 집계로 채움(모델이 손으로 쓴 집계 줄이 시험 9건 중 3건 틀림)
    # ② 틀에 손으로 쓴 숫자 줄 경고 ③ "찾지 못했다" 줄마다 그 근거가 될 검색 기록(step)을 찾아 붙임
    TPLP = sys.argv[3] if MODE == "render" else (sys.argv[3] if len(sys.argv) > 3 else os.path.join("_tmp", "answer.md"))
    TPLP = TPLP if os.path.isabs(TPLP) else os.path.join(RUN, TPLP)
    TPL = open(TPLP, encoding="utf-8").read() if os.path.exists(TPLP) else ""
    ckd = any("quote_ok" in c_ for c_ in chunks.values())
    nout = 0
    for i_, s_ in sents.items():
        lab_ = verdicts.get(i_, {}).get("label")
        ck_ = [y for k in s_.get("from", []) for y in sents.get(k, {}).get("chunks", []) or []] if s_.get("from") else (s_.get("chunks", []) or [])
        if lab_ == "unsupported" or (s_.get("from") and lab_ == "partial") or (ckd and not any(chunks.get(k, {}).get("quote_ok") in (True, "approx") for k in ck_)):
            nout += 1
    vl_ = collections.Counter(verdicts.get(i_, {}).get("label") for i_ in sents)
    nre = sum(1 for i_ in sents if str(verdicts.get(i_, {}).get("note", "")).startswith("재판정"))
    ndis = sum(1 for i_ in sents if verdicts.get(i_, {}).get("agree") is False)
    keep_ = [r_ for r_ in refs.values() if r_.get("decision") == "keep"]
    rd_ = collections.Counter(r_.get("read") for r_ in keep_)
    dk_ = [r_ for r_ in keep_ if r_.get("doi")]
    nnv = len(sents) - vl_["support"] - vl_["partial"] - vl_["unsupported"]
    STATS = "검증(기록에서 자동 집계): 문장 %d개 — 지지 %d · 부분 지지 %d · 불지지 %d%s%s%s. 답에서 뺀 문장 %d개." % (
        len(sents), vl_["support"], vl_["partial"], vl_["unsupported"], " · 판정 없음 %d" % nnv if nnv else "",
        "(재판정 %d개 포함)" % nre if nre else "", ", 두 검증이 갈린 %d개는 엄한 쪽 판정" % ndis if ndis else "", nout)
    STATS += (" 근거 구절 %d개 중 원문 대조 통과 %d개." % (len(chunks), sum(1 for c_ in chunks.values() if c_.get("quote_ok") in (True, "approx")))) if ckd else " 근거 구절 %d개(원문 대조 안 함)." % len(chunks)
    rpart = [nm + " %d" % rd_[k] for k, nm in (("full", "전문"), ("abstract", "초록"), ("page", "웹 페이지"), ("metadata", "제목만")) if rd_[k]]
    roth = len(keep_) - rd_["full"] - rd_["abstract"] - rd_["page"] - rd_["metadata"]
    STATS += " 채택 문헌 %d편(%s)" % (len(keep_), " · ".join(rpart + (["기타 %d" % roth] if roth else [])))
    STATS += (", 그중 DOI %d건 중 실재 확인 %d건." % (len(dk_), sum(1 for r_ in dk_ if r_.get("doi_ok") is True))) if dk_ else "."
    FREE = [l for l in TPL.splitlines() if l.strip() and not re.search(r"\{s[\w.-]+\}", l) and not re.match(r"\s*(#|\|?\s*:?-{2,})", l)]
    HANDNUM = [l for l in FREE if re.search(r"\d+\s*(개|건|편|곳|명|%)|\d+\s*/\s*\d+|\d\.\d{3}", l)]
    NFRE = r"(찾지 못|확보하지 못|확인하지 못|받지 못|얻지 못|발견하지 못|접속 거부|없었다)"
    NFSTOP = set("국내 해외 논문 이번 검색 조사 원문 자료 확보 확인 찾지 못했 페이지 공식 학술 직접 다룬 수치 자체 전용 사업 문서 결과 대한 관련 실적 평가 아래 표에 뺐다 넣지 않았 the and for with".split())
    DBS = [("KCI", r"kci"), ("KoreaScience", r"koreascience"), ("ScienceON", r"scienceon"), ("DBpia", r"dbpia"), ("RISS", r"riss"), ("OpenAlex", r"openalex"), ("arXiv", r"arxiv"),
           ("PubMed", r"pubmed"), ("Semantic Scholar", r"semantic ?scholar"), ("Crossref", r"crossref"), ("Google Scholar", r"google ?scholar|scholar\.google")]
    steps = [e for e in ev if e.get("type") == "step"]
    NF = []
    for l in FREE:
        if not re.search(NFRE, l):
            continue
        tk = set()
        for m in re.finditer(r"[가-힣]{2,}|[A-Za-z][A-Za-z0-9-]{2,}", l):
            w = m.group(0); w = w[:2] if re.match("[가-힣]", w) else w.lower()
            if w not in NFSTOP:
                tk.add(w)
        dbs = [nm for nm, p in DBS if re.search(p, l.lower())]
        hit = []
        for ix, st in enumerate(steps):
            q = (str(st.get("source", "")) + " " + str(st.get("query", ""))).lower()
            kq = {m.group(0)[:2] for m in re.finditer(r"[가-힣]{2,}", q)}
            sh = sum(1 for w in tk if (w in kq if re.match("[가-힣]", w) else w in q))
            dm = any(re.search(p, q) for nm, p in DBS if nm in dbs)
            if sh >= 2 or dm:
                hit.append((-(sh + (2 if dm else 0)), ix))
        hit = [steps[ix] for _, ix in sorted(hit)]   # 겹치는 낱말이 많은 검색부터(뷰어와 같은 순서)
        nos = [nm for nm, p in DBS if nm in dbs and not any(re.search(p, (str(st.get("source", "")) + " " + str(st.get("query", ""))).lower()) for st in steps)]
        NF.append((re.sub(r"^\s*[-*]\s*", "", l.strip()), hit, nos))

if MODE == "check":
    out = []; warn = []
    # ④ 형식
    OKV = {"decision": {"keep", "drop", "pending"}, "read": {"full", "abstract", "page", "metadata"},
           "kind": {"journal", "preprint", "conference", "report", "web", "news", "contest", "gov", "book", "book_chapter", "thesis", "dataset"}}
    for r in refs.values():
        for k, ok in OKV.items():
            if r.get(k) is not None and r.get(k) not in ok:
                warn.append("%s.%s=%s (허용: %s)" % (r["id"], k, r.get(k), "|".join(sorted(ok))))
    # ① 중복
    RANK = {"full": 4, "page": 3, "abstract": 2, "metadata": 1}
    groups = collections.OrderedDict()
    for r in refs.values():
        if r.get("decision") == "drop" and str(r.get("reason", "")).startswith("중복"):
            continue
        doi = str(r.get("doi") or "").lower().replace("https://doi.org/", "").replace("http://dx.doi.org/", "").strip()
        tk = re.sub(r"[\W_]+", "", str(r.get("title") or "").lower())[:60]
        key = ("doi:" + doi) if doi else (("t:" + tk) if len(tk) >= 15 else ("id:" + r["id"]))
        groups.setdefault(key, []).append(r["id"])
    # 제목이 같은데 한쪽만 DOI가 있는 경우도 묶음
    byt = {}
    for key, ids in list(groups.items()):
        tk = re.sub(r"[\W_]+", "", str(refs[ids[0]].get("title") or "").lower())[:60]
        if len(tk) >= 15:
            if tk in byt and byt[tk] != key:
                groups[byt[tk]].extend(ids); del groups[key]
            else:
                byt[tk] = key
    dup_of = {}
    for ids in groups.values():
        if len(ids) < 2:
            continue
        keeps = [i for i in ids if refs[i].get("decision") == "keep"]
        canon = keeps[0] if keeps else ids[0]
        best = canon
        for i in ids:
            if RANK.get(refs[i].get("read"), 0) > RANK.get(refs[best].get("read"), 0):
                best = i
        if best != canon:
            out.append({"type": "ref", "id": canon, "read": refs[best].get("read")}); refs[canon]["read"] = refs[best].get("read")
        if any(refs[i].get("decision") == "keep" for i in ids) and refs[canon].get("decision") != "keep":
            out.append({"type": "ref", "id": canon, "decision": "keep"})
        for i in ids:
            if i != canon:
                dup_of[i] = canon
                out.append({"type": "ref", "id": i, "decision": "drop", "reason": "중복 → " + canon})
                refs[i]["decision"] = "drop"
    for c in chunks.values():
        if c.get("ref") in dup_of:
            out.append({"type": "chunk", "id": c["id"], "ref": dup_of[c["ref"]]}); c["ref"] = dup_of[c["ref"]]
    live = [r for r in refs.values() if r.get("decision") != "drop" or r["id"] in {c.get("ref") for c in chunks.values()}]
    # ②·③ 내려받기(curl을 한꺼번에 띄움) — 1차: DOI 실재·OpenAlex 초록·원문 페이지, 2차: 원문이 빈 문헌만 Semantic Scholar·Crossref·DOI 착륙 페이지(2026-12-14)
    SRC = os.path.join(RUN, "_tmp", "src"); os.makedirs(SRC, exist_ok=True)
    cref = {c.get("ref") for c in chunks.values()}
    codes = {}; srctext = {}; srcraw = {}; srcfrom = {}; absnew = []; noabs = []
    for phase in (1, 2):
        jobs = []   # (종류, ref id, 저장 파일, Popen)
        for r in live:
            doi = str(r.get("doi") or "").lower().replace("https://doi.org/", "").replace("http://dx.doi.org/", "").strip()
            need = r["id"] in cref or r.get("read") == "metadata"
            want = []
            if phase == 1:
                if doi and r.get("doi_ok") is not True:
                    want.append(("doi", "https://doi.org/api/handles/" + doi, ".doi.json", True))
                if doi and need:
                    want.append(("oa", "https://api.openalex.org/works/https://doi.org/" + doi + "?select=title,abstract_inverted_index", ".oa.json", False))
                url = str(r.get("url") or "")
                if url.startswith("http") and (r["id"] in cref or (r.get("read") == "metadata" and re.search(r"koreascience|kci\.go\.kr|scienceon|dbpia|riss", url.lower()))) and not url.lower().endswith(".pdf"):
                    want.append(("page", url, ".page.html", False))
            elif doi and need and r["id"] not in srctext:
                want.append(("s2", "https://api.semanticscholar.org/graph/v1/paper/DOI:" + doi + "?fields=abstract", ".s2.json", False))
                want.append(("cr", "https://api.crossref.org/works/" + doi, ".cr.json", False))
                if "doi.org" not in str(r.get("url") or ""):
                    want.append(("land", "https://doi.org/" + doi, ".land.html", False))
            for kind, u, ext, always in want:
                f = os.path.join(SRC, r["id"] + ext)
                if always or not os.path.exists(f):
                    jobs.append((kind, r["id"], f, subprocess.Popen(["curl", "-s", "-L", "--max-time", "20", "--max-filesize", "8000000", "-A", "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                                                                       "-o", f, "-w", "%{http_code}", u], stdout=subprocess.PIPE)))
        for kind, rid, f, p in jobs:
            try:
                codes[(kind, rid)] = p.communicate(timeout=40)[0].decode("ascii", "ignore").strip()
            except Exception:
                p.kill(); codes[(kind, rid)] = "000"
        # 원문 텍스트 모으기(받은 파일 전부: OpenAlex·S2·Crossref 초록, 원문·출판사 페이지 본문과 meta 태그 내용)
        for r in live:
            parts = []; got = []; abst = ""
            try:
                j = json.load(open(os.path.join(SRC, r["id"] + ".oa.json"), encoding="utf-8"))
                pos = sorted((p, w) for w, ps in (j.get("abstract_inverted_index") or {}).items() for p in ps)
                if pos:
                    abst = " ".join(w for _, w in pos); parts.append(abst); got.append("OpenAlex")
            except Exception:
                pass
            try:
                a2 = json.load(open(os.path.join(SRC, r["id"] + ".s2.json"), encoding="utf-8")).get("abstract") or ""
                if a2:
                    parts.append(a2); got.append("S2"); abst = abst or a2
            except Exception:
                pass
            try:
                a3 = re.sub(r"<[^>]+>", " ", json.load(open(os.path.join(SRC, r["id"] + ".cr.json"), encoding="utf-8"))["message"].get("abstract") or "")
                if a3.strip():
                    parts.append(a3); got.append("Crossref"); abst = abst or a3
            except Exception:
                pass
            fpf = os.path.join(SRC, r["id"] + ".full.txt")   # full 모드로 받은 공개 전문
            if os.path.exists(fpf) and os.path.getsize(fpf) > 2000:
                parts.append(open(fpf, encoding="utf-8", errors="ignore").read()); got.append("전문")
            for ext, nm in ((".page.html", "원문 페이지"), (".land.html", "출판사 페이지")):
                f = os.path.join(SRC, r["id"] + ext)
                if os.path.exists(f) and os.path.getsize(f) > 200:
                    raw = open(f, "rb").read()
                    if raw[:5].startswith(b"%PDF"):
                        continue
                    tx = raw.decode("utf-8", "ignore")
                    if tx.count("�") > 50 or ("euc-kr" in tx[:3000].lower()):
                        tx = raw.decode("cp949", "ignore")
                    meta = " ".join(re.findall(r'(?is)<meta[^>]+content="([^"]{40,})"', tx))
                    if ext == ".page.html" and not abst.strip():   # 국내 학술 사이트 초록(2026-12-14): KoreaScience는 meta description, KCI는 korAbst·engAbst 칸
                        hu = str(r.get("url", "")).lower(); ka = ""
                        if "kci.go.kr" in hu:
                            ka = " ".join(re.sub(r"<[^>]+>", " ", m_.group(1)) for m_ in re.finditer(r'(?is)id="(?:korAbst|engAbst)"[^>]*>(.*?)</(?:p|div|span)>', tx))
                        elif re.search(r"koreascience|scienceon|dbpia|riss", hu):
                            m_ = re.search(r'(?is)<meta[^>]+name="(?:description|citation_abstract|dc\.description)"[^>]+content="([^"]{80,})"', tx)
                            ka = m_.group(1) if m_ else ""
                        if len(ka.strip()) > 80:
                            abst = html.unescape(ka); got.append("국내 사이트 초록")
                    tx = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", tx)
                    body_ = html.unescape(meta + " " + re.sub(r"<[^>]+>", " ", tx))
                    if len(re.sub(r"\s+", "", body_)) > 300:   # 차단·빈 페이지는 원문으로 치지 않음
                        parts.append(body_); got.append(nm)
            if parts:
                srctext[r["id"]] = re.sub(r"\s+", " ", re.sub(r"[^\w가-힣]+", " ", " ".join(parts).lower())).strip(); srcfrom[r["id"]] = got; srcraw[r["id"]] = "\n".join(parts)
            if phase == 2 and r.get("read") == "metadata" and (r.get("doi") or abst.strip()):
                if abst.strip():
                    open(os.path.join(SRC, r["id"] + ".abstract.txt"), "w", encoding="utf-8").write(re.sub(r"\s+", " ", html.unescape(abst)).strip()); absnew.append(r["id"])
                else:
                    noabs.append(r["id"])
    doi_res = collections.Counter()
    for (kind, rid), code in codes.items():
        if kind == "doi":
            if code == "200":
                out.append({"type": "ref", "id": rid, "doi_ok": True}); doi_res["있음"] += 1
            elif code == "404":
                out.append({"type": "ref", "id": rid, "doi_ok": False}); doi_res["없음"] += 1; warn.append("%s DOI가 등록돼 있지 않음: %s" % (rid, refs[rid].get("doi")))
            else:
                doi_res["확인 못함(%s)" % code] += 1
    # 구절 대조. 1차에서 원문에 없거나 원문을 못 받은 구절은 2차로 그 문헌의 공개 전문(PDF)을 받아 다시 대조(2026-12-14: 조사원은 전문을 읽었는데 스크립트는 초록만 받아 '원문에 없음'으로 오판)
    UA2 = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    res_of = {}; refull = []; nummiss = {}   # nummiss: 구절의 숫자 중 원문에 그대로 없는 것(2026-12-16)
    for mpass in (1, 2):
        if mpass == 2:
            need_full = sorted({c.get("ref") for c in chunks.values() if res_of.get(c["id"]) in (False, None) and refs.get(c.get("ref"), {}).get("read") != "metadata"
                                and c.get("ref") in refs and not os.path.exists(os.path.join(SRC, c["ref"] + ".full.txt"))})
            if not need_full:
                break
            ps = []
            for rid in need_full:
                doi = str(refs[rid].get("doi") or "").lower().replace("https://doi.org/", "").strip(); f = os.path.join(SRC, rid + ".oaloc.json")
                if doi and not os.path.exists(f):
                    ps.append(subprocess.Popen(["curl", "-s", "-L", "--max-time", "15", "-o", f, "https://api.openalex.org/works/https://doi.org/" + doi + "?select=best_oa_location,locations"]))
            for p_ in ps:
                try:
                    p_.wait(timeout=30)
                except Exception:
                    p_.kill()
            urls = {}
            for rid in need_full:
                r = refs[rid]; u = []
                doi = str(r.get("doi") or "").lower().replace("https://doi.org/", "").strip()
                for x in (r.get("pdf"), r.get("url")):
                    if isinstance(x, str) and x.startswith("http") and (x.lower().split("?")[0].endswith(".pdf") or x == r.get("pdf")):
                        u.append(x)
                m_ = re.match(r"10\.48550/arxiv\.(.+)", doi)
                if m_:
                    u.append("https://arxiv.org/pdf/" + m_.group(1))
                m_ = re.search(r"arxiv\.org/(?:abs|html)/([\w.\-/]+?)(?:v\d+)?$", str(r.get("url") or ""))
                if m_:
                    u.append("https://arxiv.org/pdf/" + m_.group(1))
                try:
                    j_ = json.load(open(os.path.join(SRC, rid + ".oaloc.json"), encoding="utf-8"))
                    for L in [j_.get("best_oa_location") or {}] + (j_.get("locations") or []):
                        if L.get("pdf_url"):
                            u.append(L["pdf_url"])
                except Exception:
                    pass
                urls[rid] = list(dict.fromkeys(u))[:3]
            got = set()
            for k in range(3):
                ps = []
                for rid in need_full:
                    f = os.path.join(SRC, rid + ".pdf")
                    if rid in got or k >= len(urls[rid]):
                        continue
                    ps.append((rid, subprocess.Popen(["curl", "-s", "-L", "--max-time", "30", "--max-filesize", "40000000", "-A", UA2, "-o", f, urls[rid][k]])))
                for rid, p_ in ps:
                    try:
                        p_.wait(timeout=45)
                    except Exception:
                        p_.kill()
                    f = os.path.join(SRC, rid + ".pdf")
                    if os.path.exists(f) and open(f, "rb").read(5).startswith(b"%PDF"):
                        got.add(rid)
            if got:
                import pymupdf
            for rid in sorted(got):
                try:
                    doc = pymupdf.open(os.path.join(SRC, rid + ".pdf")); tx = re.sub(r"-\n(?=[a-z])", "", "\n".join(pg.get_text() for pg in doc)[:400000])
                    open(os.path.join(SRC, rid + ".full.txt"), "w", encoding="utf-8").write(tx)
                    srctext[rid] = (srctext.get(rid, "") + " " + re.sub(r"\s+", " ", re.sub(r"[^\w가-힣]+", " ", tx.lower()))).strip()
                    srcfrom.setdefault(rid, []).append("전문(재대조)"); refull.append(rid); srcraw[rid] = srcraw.get(rid, "") + "\n" + tx
                except Exception:
                    pass
            if not got:
                break
        srcns = {}
        for c in chunks.values():
            if mpass == 2 and c.get("ref") not in refull:
                continue
            r = refs.get(c.get("ref"), {})
            if r.get("read") == "metadata":
                res = "metadata"
            elif r.get("id") in srctext:
                qn = re.sub(r"\s+", " ", re.sub(r"[^\w가-힣]+", " ", str(c.get("quote") or "").lower())).strip()
                src = srctext[r["id"]]; w = qn.split()
                if r["id"] not in srcns:
                    srcns[r["id"]] = src.replace(" ", "")
                # 숫자는 그대로 있어야 한다(2026-12-16): 띄어쓰기를 지운 대조에서는 12.3과 1.23이 같은 "123"이 되고, 낱말 묶음 60% 대조는 숫자 하나가 틀려도 통과했다.
                # 구절의 숫자(소수점·천 단위 쉼표는 쉼표·마침표 어느 쪽이든 같게)가 원문에 앞뒤 경계까지 그대로 있어야 띄어쓰기 무시 일치·거의 일치를 인정한다.
                miss = []
                for nt in re.findall(r"\d+(?:[.,]\d+)*", str(c.get("quote") or "")):
                    # 기호를 지우기 전 원문에서 찾는다: 소수점·쉼표는 서로 바꿔 써도 같은 값(0,763 ↔ 0.763), 앞뒤로 다른 숫자가 이어지면 다른 값(0.805 ≠ 08.05 ≠ 날짜 08-05)
                    alts = [nt]
                    if nt.isdigit() and len(nt) >= 4 and not nt.startswith("0"):
                        alts.append(format(int(nt), ","))   # 1346 ↔ 1,346
                    if not any(re.search(r"(?<!\d)(?<!\d[.,])" + re.sub(r"[.,]", r"[.,]\\s?", a_) + r"(?!\d)(?![.,]\d)", srcraw.get(r["id"], "")) for a_ in alts):
                        miss.append(nt)
                if qn and qn in src and not miss:
                    res = True
                elif len(qn) >= 15 and qn.replace(" ", "") in srcns[r["id"]] and not miss:
                    res = True   # 띄어쓰기·기호만 다름(예: 아래 첨자 'P daily' ↔ 'Pdaily', PDF 줄바꿈)
                elif len(w) >= 4:
                    grams = [" ".join(w[i:i + 4]) for i in range(len(w) - 3)]
                    hit = sum(g in src for g in grams) / len(grams)
                    res = "approx" if hit >= 0.6 and not miss else False
                else:
                    res = False
                if miss and res is False:
                    nummiss[c["id"]] = miss
                else:
                    nummiss.pop(c["id"], None)
            else:
                res = None
            res_of[c["id"]] = res
    qres = collections.Counter(); bad = []
    for c in chunks.values():
        res = res_of.get(c["id"])
        qres[str(res)] += 1
        if res is not None and c.get("quote_ok") != res:
            out.append({"type": "chunk", "id": c["id"], "quote_ok": res})
        c["quote_ok"] = res
        if res in (False, None, "metadata"):
            bad.append(c["id"])
    # 답에서 빠질 문장: 원문 대조를 통과한(true/approx) 구절이 하나도 없는 문장 — 화면·render·lint가 같은 규칙으로 막는다(2026-12-14, 할루시네이션 방지가 근본 목적)
    weak = [x["id"] for x in sents.values() if not x.get("from") and not any(chunks.get(k, {}).get("quote_ok") in (True, "approx") for k in (x.get("chunks") or []))]
    # 원문에서 가장 가까운 문장: 대조에 실패한 구절마다(미리 대조면 그 파일의 구절만) 원문 문장 중 낱말이 가장 많이 겹치는 것을 보여 줌 → 그 문장을 그대로 옮겨 구절을 고침
    sugg = []
    for cid in (sorted(dry_ids) if DRY else bad):
        c = chunks.get(cid, {}); rid = c.get("ref")
        if c.get("quote_ok") is not False or rid not in srcraw:
            continue
        qw = set(re.sub(r"[^\w가-힣]+", " ", str(c.get("quote") or "").lower()).split())
        best, bs = "", 0.0
        for sn in re.split(r"(?<=[.!?。다])\s+|\n+|\s{3,}", srcraw[rid]):
            sn = re.sub(r"\s+", " ", html.unescape(sn)).strip()
            if 25 <= len(sn) <= 450 and qw:
                sc_ = len(qw & set(re.sub(r"[^\w가-힣]+", " ", sn.lower()).split())) / len(qw)
                if sc_ > bs:
                    best, bs = sn, sc_
        sugg.append((cid, bs, best))
    if DRY:
        # 결과는 <임시 파일>.result.json — scope_log.py가 기록 직전에 이 결과를 읽어 원문에 없는 구절을 막는다(2026-12-16, 기록 단계 강제)
        sd = dict((cid, (bs, best)) for cid, bs, best in sugg)
        json.dump(dict((i, {"ok": chunks.get(i, {}).get("quote_ok"), "nummiss": nummiss.get(i, []), "near": sd.get(i, (0, ""))[1][:400], "score": round(sd.get(i, (0, ""))[0], 2)}) for i in dry_ids),
                  open(DRY + ".result.json", "w", encoding="utf-8"), ensure_ascii=False)
        dq = collections.Counter(str(chunks.get(i, {}).get("quote_ok")) for i in dry_ids)
        print("미리 대조(기록 안 함) — 구절 %d개: 그대로 %d · 거의 같음 %d · 원문에 없음 %d · 원문 못 받음 %d · 제목만 본 문헌 %d"
              % (len(dry_ids), dq["True"], dq["approx"], dq["False"], dq["None"], dq["metadata"]))
        for cid, bs, best in sugg:
            print("  - %s 원문에 없음: %s" % (cid, str(chunks[cid].get("quote"))[:120]))
            if nummiss.get(cid):
                print("      원문에 그대로 없는 숫자: %s" % ", ".join(nummiss[cid]))
            print("      원문에서 가장 가까운 문장(겹침 %.2f): %s" % (bs, best[:300] if bs >= 0.3 else "(비슷한 문장 없음 — 이 구절은 빼거나 원문을 다시 열어 그대로 옮길 것)"))
        nf = [i for i in sorted(dry_ids) if chunks.get(i, {}).get("quote_ok") is None]
        if nf:
            print("  원문을 못 받은 구절(그 문헌의 주소·DOI를 확인, 그래도 못 받으면 근거로 못 씀):", ", ".join(nf))
        print("고친 뒤 이 명령을 다시 돌려 '원문에 없음 0'을 확인하고 기록(LOG - < 파일). 받은 원문은 _tmp\\src에 저장돼 본 check에서 다시 씀.")
        sys.exit(0)
    if out:
        subprocess.run([sys.executable, "-X", "utf8", LOG, RUN, "-"], input="\n".join(json.dumps(x, ensure_ascii=False) for x in out).encode("utf-8"), check=False,
                       env=dict(os.environ, SCOPE_NO_PRECHECK="1"))   # 대조 결과를 쓰는 기록은 기록 전 대조를 다시 돌리지 않음
    print("중복 묶음: %d건 → %s" % (len(dup_of), ", ".join("%s→%s" % kv for kv in dup_of.items()) or "없음"))
    print("DOI 확인: %s" % (dict(doi_res) or "새로 확인할 것 없음"))
    src_c = collections.Counter(x for v in srcfrom.values() for x in v)
    print("원문을 받은 곳: %s" % (dict(src_c) or "없음"))
    print("구절 원문 대조: 그대로 %d · 거의 같음 %d · 원문에 없음 %d · 제목만 본 문헌 %d · 원문 못 받음 %d"
          % (qres["True"], qres["approx"], qres["False"], qres["metadata"], qres["None"]))
    if refull:
        print("1차 대조에 실패해 공개 전문을 받아 다시 대조한 문헌:", ", ".join(refull))
    if nummiss:
        print("숫자가 원문과 달라 '원문에 없음'으로 돌린 구절:", "; ".join("%s(%s)" % (k, ", ".join(v)) for k, v in sorted(nummiss.items())))
    if absnew:
        print("제목만 본 문헌의 초록을 받아 둠(구절은 이 파일에서 그대로 옮기고 그 문헌은 read=abstract로 다시 기록):", ", ".join("%s → _tmp\\src\\%s.abstract.txt" % (i, i) for i in absnew))
    if noabs:
        print("초록을 어디서도 못 받음(OpenAlex·Semantic Scholar·Crossref) — 더 찾지 말고 목록에만 둘 것:", ", ".join(noabs))
    if bad:
        print("근거로 쓰지 말 구절(원문에 없음·원문 못 받음·제목뿐):", ", ".join(bad))
        for cid, bs, best in sugg:
            if bs >= 0.3:
                print("  - %s의 원문에서 가장 가까운 문장(겹침 %.2f): %s" % (cid, bs, best[:300]))
    if weak:
        print("답에서 자동으로 빠질 문장(원문 대조를 통과한 구절이 없음 — 통과한 구절로 근거를 바꾸거나 빼고, 구절을 새로 넣었으면 check를 다시):", ", ".join(weak))
    syn_bad = [x["id"] for x in sents.values() if x.get("kind") == "synth" and (not x.get("from") or any(k not in sents for k in x.get("from", [])))]
    if syn_bad:
        print("경고: 종합 문장(kind=synth)인데 근거 문장 from이 없거나 없는 id를 가리킴:", ", ".join(syn_bad))
    hz = [x["id"] for x in sents.values() if re.search(r"[\u4e00-\u9fff]", str(x.get("text", "")))]
    if hz:
        print("경고: 한자가 섞인 문장(한국어로 고쳐 다시 기록):", ", ".join(hz))
    for w_ in warn:
        print("경고:", w_)
    sys.exit(0)

if MODE == "merge":
    # 두 검증(2026-12-17): 검증 에이전트 2개가 따로 쓴 판정 파일(JSONL: sent·label·note)을 합쳐 엄한 쪽 판정을 기록
    # 같은 문장을 다시 판정시킨 시험의 일치율이 0.93–0.97이라(판정의 3–7%가 돌릴 때마다 바뀜) 한 번 판정으로는 부분 지지가 지지로 통과할 수 있음
    fs_ = [a_ for a_ in sys.argv[3:] if not a_.startswith("--")]
    RE_ = "--re" in sys.argv
    SEV = {"support": 0, "partial": 1, "unsupported": 2}
    vs_ = []
    for f_ in fs_:
        p_ = f_ if os.path.isabs(f_) else os.path.join(RUN, f_)
        d_ = {}
        if not os.path.exists(p_):
            print("판정 파일 없음:", f_)
        else:
            for line in open(p_, encoding="utf-8"):
                line = line.strip()
                if not line:
                    continue
                try:
                    e_ = json.loads(line)
                except Exception:
                    print("읽지 못한 줄(%s): %s" % (f_, line[:80])); continue
                sid = e_.get("sent") or e_.get("id")
                if sid and e_.get("label") in SEV:
                    d_[sid] = e_
                else:
                    print("형식 밖 판정(%s): %s" % (f_, line[:80]))
        vs_.append(d_)
    if len(vs_) < 2:
        print("판정 파일을 두 개 주세요: merge _tmp\\verdict_v1.jsonl _tmp\\verdict_v2.jsonl [--re]"); sys.exit(2)
    out_ = []; dis = []; one = []; unk = []
    for sid in dict.fromkeys(k for d_ in vs_ for k in d_):
        if sid not in sents:
            unk.append(sid); continue
        got = [d_.get(sid) for d_ in vs_]
        hv = [g for g in got if g]
        fin = hv[0]
        for g in hv[1:]:
            if SEV[g["label"]] > SEV[fin["label"]]:
                fin = g
        labs = [g["label"] if g else "-" for g in got]
        both = len(hv) == len(vs_)
        agree = both and len(set(g["label"] for g in hv)) == 1
        note = str(fin.get("note", "") or "")
        if both and not agree:
            dis.append((sid, labs)); note = "엄한 쪽 채택(%s): %s" % ("/".join(labs), note)
        if not both:
            one.append(sid)
        out_.append({"type": "verdict", "sent": sid, "label": fin["label"], "note": ("재판정: " if RE_ else "") + note, "agree": agree if both else None, "votes": labs})
    nb = sum(1 for x in out_ if x["agree"] is not None); na = sum(1 for x in out_ if x["agree"] is True)
    out_.append({"type": "metric", "name": "verify_rejudge_agree" if RE_ else "verify_agree", "value": na, "note": "%d/%d" % (na, nb)})
    subprocess.run([sys.executable, "-X", "utf8", LOG, RUN, "-"], input="\n".join(json.dumps(x, ensure_ascii=False) for x in out_).encode("utf-8"), check=False,
                   env=dict(os.environ, SCOPE_NO_PRECHECK="1"))
    lab_ = collections.Counter(x["label"] for x in out_ if x["type"] == "verdict")
    print("%s판정 %d개 기록(엄한 쪽): 지지 %d · 부분 지지 %d · 불지지 %d | 두 검증 일치 %d/%d%s" % ("재" if RE_ else "", len(out_) - 1, lab_["support"], lab_["partial"], lab_["unsupported"], na, nb, (" (%.3f)" % (na / nb)) if nb else ""))
    if dis:
        print("  갈린 문장:", ", ".join("%s(%s)" % (i_, "/".join(l_)) for i_, l_ in dis))
    if one:
        print("  한쪽만 판정한 문장(그 판정을 씀):", ", ".join(one))
    if unk:
        print("  기록에 없는 문장 id(건너뜀):", ", ".join(unk))
    miss_ = [] if RE_ else [i_ for i_ in sents if i_ not in {x.get("sent") for x in out_} and i_ not in verdicts]
    if miss_:
        print("  판정이 없는 문장:", ", ".join(miss_), "— 검증 에이전트에 다시 맡길 것")
    sys.exit(0)

if MODE == "lint":
    # 검증 전 기계 점검(2026-12-14): 문장에만 있고 연결 구절(종합 문장은 근거 문장+그 구절)에는 없는 숫자·연도·영문 이름·작은따옴표 인용·국문 기관/지명을 잡는다
    # 부분 지지 사유 집계(연도 환산, 구절에 없는 기관·지역 이름, 제목에서 온 정보)를 검증 에이전트에 넘기기 전에 걸러 내려는 것
    bad = []; nchk = 0
    UNIT_KO = r"(?:청|부|처|원|공단|공사|연구원|연구소|센터|위원회|시|군|구|도|섬|산|강|댐)"
    SYN_STOP = set("해외 국내 운영 사례 연구 보고 함께 이후 이전 학술 논문 모델 체계 방법 결과 활용 분석 제시 있다 있으 이다 했다 한다 하며 되며 하는 되는 있는 같은 여러 모두 각각 주로 대부 일부 다양 서로 또한 그리 그러 따라 이를 이처 이와 위해 대해 통해 관련 기반 중심 공통 차이 비교 반면 한편 특히 다만 정리 종합 요약 경우 사용 이용 쓰는 쓴다 썼다 쓰고 쓰며 들이 에서 으로 까지 부터 보다 처럼 만큼 하고 하여 해서 했으 되어 된다 됐다 주는 준다 지역 자료 정보 기술 시스템 서비스 방식 수준 단계 과정 대상 측면".split())
    SYN = [{"auroc", "auc", "roc-auc", "auc-roc", "roc auc"}, {"auprc", "pr-auc", "auc-pr", "average precision"}]
    for sid, se in sents.items():
        if verdicts.get(sid, {}).get("label") == "unsupported":
            continue
        txt = str(se.get("text", ""))
        if se.get("from"):
            src = " ".join(str(sents.get(k, {}).get("text", "")) for k in se["from"]) + " " + " ".join(str(chunks.get(c, {}).get("quote") or chunks.get(c, {}).get("text", "")) for k in se["from"] for c in (sents.get(k, {}).get("chunks") or []))
        else:
            src = " ".join(str(chunks.get(c, {}).get("quote") or chunks.get(c, {}).get("text", "")) for c in (se.get("chunks") or []))
        if not src.strip():
            bad.append((sid, ["연결 구절 없음"], txt)); continue
        if any("quote_ok" in c_ for c_ in chunks.values()):   # check를 돌린 조사면: 원문 대조를 통과한 구절이 하나도 없는 문장은 답에서 빠짐
            okc = [k for k in (se.get("from") and [y for z in se["from"] for y in (sents.get(z, {}).get("chunks") or [])] or se.get("chunks") or []) if chunks.get(k, {}).get("quote_ok") in (True, "approx")]
            if not okc:
                bad.append((sid, ["원문 대조 통과 구절 없음(답에서 빠짐)"], txt)); continue
        rids = {chunks.get(c, {}).get("ref") for k in (se.get("from") or [sid]) for c in (sents.get(k, {}).get("chunks") or [])}
        meta = " ".join(str(refs.get(r, {}).get(f, "")) for r in rids for f in ("authors", "year", "date", "venue", "url", "db")).lower()   # 인용 표시(저자·연도·게재처·사이트)는 근거로 인정
        titl = " ".join(str(refs.get(r, {}).get("title", "")) for r in rids).lower()   # 제목에서만 온 정보는 경고(검증에서 부분 지지 사유)
        metan = meta.replace("-", " ")
        nchk += 1
        srcl = src.lower(); srcn = re.sub(r"(?<=\d),(?=\d{3})", "", srcl)
        miss = []
        for m in re.finditer(r"\d+(?:,\d{3})*(?:\.\d+)?", txt):
            v = m.group(0).replace(",", "")
            if "." not in v and len(v) == 1:
                continue   # 한 자리 정수는 개수 세기·영문 숫자 낱말("three")일 수 있어 넘김
            if not re.search(r"(?<![\d.])" + re.escape(v) + r"(?![\d])", srcn) and not re.search(r"(?<![\d.])0*" + re.escape(v) + r"(?![\d])", metan):
                miss.append(v + ("(제목)" if v in titl else ""))
        for m in re.finditer(r"[A-Za-z][A-Za-z0-9&+.\-]*[A-Za-z0-9]", txt):
            w = m.group(0)
            if len(w) < 3 and not w.isupper():
                continue
            wl = w.lower()
            if wl not in srcl and wl not in meta and not any(wl in g and any(x in srcl for x in g) for g in SYN):
                miss.append(w + ("(제목)" if wl in titl else "(약어)" if w.isupper() and len(w) <= 6 else ""))
        for m in re.finditer(r"['‘“\"]([^'’”\"]{2,40})['’”\"]", txt):
            if m.group(1).lower() not in srcl:
                miss.append("'" + m.group(1) + "'")
        if len(re.findall("[가-힣]", src)) > len(src) * 0.3:   # 구절이 국문일 때만 국문 고유명사 대조(영문 구절이면 번역어라 대조 불가)
            for m in re.finditer(r"[가-힣]{1,12}" + UNIT_KO + r"(?=[은는이가을를의에와과로도 ,.)·]|$)", txt):
                w = m.group(0)
                if len(w) >= 3 and w not in src and w.lower() not in meta and not re.search(r"(지역|연구|분석|예측|평가|조사|기관|정부|지자체|전국|국내|해외|모델|시스템|단계)", w):
                    miss.append(w)
        if se.get("from"):   # 종합 문장(2026-12-16): 근거 문장·구절에 없는 국문 낱말(앞 두 글자 기준)을 잡는다 — 부분 지지 사유('강우 임계 기준' 같은 새 개념어)를 검증 전에 거름
            src2 = re.sub(r"\s+", "", src)
            for m in re.finditer(r"[가-힣]{2,}", txt):
                w = re.sub(r"(에서는|에서|으로는|으로|까지|부터|에는|에도|과의|와의|이나|보다|처럼|은|는|이|가|을|를|의|에|와|과|로|도|만)$", "", m.group(0))
                if len(w) < 2 or re.search(r"(다|고|며|지만|면서|던|는데|도록|게|서|면|어|여|해|했|됐|된|한|인|운|진|른|될|할|른|운|울|던|높은|낮은|같은|있는|없는|됐지|했지|되지|하지|추)$", w):
                    continue   # 서술어·관형어 꼴은 넘김(명사만 대조)
                if w[:2] not in src2 and w[:2] not in SYN_STOP and w not in meta:
                    miss.append(w + "(새 낱말)")
        if miss:
            bad.append((sid, sorted(set(miss), key=miss.index), txt))
    nab = len([b for b in bad if b[1] != ["연결 구절 없음"] and all(x.endswith("(약어)") for x in b[1])])
    print("문장 %d개 대조 — 구절에 없는 표현이 있는 문장 %d개(그중 약어만 %d개: 구절에 풀어 쓴 형태가 있으면 그대로 둠)" % (nchk, len([b for b in bad if b[1] != ["연결 구절 없음"]]), nab))
    for sid, miss, txt in bad:
        print("  - %s: %s | %s" % (sid, ", ".join(miss), txt[:90]))
    if bad:
        print("고칠 것: 구절에 있는 표현으로 바꾸거나 빼고 같은 id로 다시 기록. 출처 이름·게시 연도가 필요하면 '○○ 보도(2025)는'처럼 출처 표시로만, 여러 문장을 잇는 판단은 종합 문장(kind=synth)으로.")
    if TPL:
        print("답 틀(%s): {stats} %s · 손으로 쓴 숫자 줄 %d개 · 찾지 못했다는 줄 %d개" % (os.path.basename(TPLP), "있음" if "{stats}" in TPL else "없음", len(HANDNUM), len(NF)))
        if "{stats}" not in TPL:
            print("  - 검증 집계 줄은 손으로 쓰지 말고 {stats} 한 자리로 둔다(화면·render가 기록에서 계산해 채움)")
        for l in HANDNUM:
            print("  - 손으로 쓴 숫자(집계면 {stats}로, 사실이면 sent로):", l.strip()[:100])
        for l, hit, nos in NF:
            print("  - 찾지 못함: %s → 맞는 검색 기록 %d건%s" % (l[:70], len(hit), ("; 기록에 없는 검색처: " + ", ".join(nos)) if nos else ""))
        if any(not h or n for l, h, n in NF):
            print("  고칠 것: 검색 기록이 없는 '찾지 못했다'는 그 검색을 실제로 하고 step으로 기록하거나, 줄에서 그 검색처·주장을 뺀다.")
    sys.exit(0)

if MODE == "full":
    # 공개 전문 받기(2026-12-14): 채택 논문 중 초록만 읽은 상위 N편의 공개 PDF(OpenAlex best_oa·locations, arXiv)를 받아 글자를 뽑는다
    N = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    SRC = os.path.join(RUN, "_tmp", "src"); os.makedirs(SRC, exist_ok=True)
    UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    cand = [r for r in refs.values() if r.get("decision") == "keep" and r.get("doi") and r.get("read") != "full" and r.get("kind") not in ("web", "news", "gov", "contest")]
    sc_ = {}
    for r in cand:
        sc = r.get("score")
        if isinstance(sc, str):
            try:
                sc = json.loads(sc.replace("'", '"'))
            except Exception:
                sc = {}
        sc_[r["id"]] = (sc or {}).get("rel", 0) * 10 + (sc or {}).get("cite", 0) if isinstance(sc, dict) else 0
    cand = [cand[i] for _, _, i in sorted(((sc_[r["id"]], -i, i) for i, r in enumerate(cand)), reverse=True)[:N]]
    ps = []
    for r in cand:
        doi = str(r["doi"]).lower().replace("https://doi.org/", "").strip(); f = os.path.join(SRC, r["id"] + ".oaloc.json")
        if not os.path.exists(f):
            ps.append(subprocess.Popen(["curl", "-s", "-L", "--max-time", "15", "-o", f, "https://api.openalex.org/works/https://doi.org/" + doi + "?select=best_oa_location,locations,open_access"]))
    for p_ in ps:
        try:
            p_.wait(timeout=30)
        except Exception:
            p_.kill()
    urls = {}
    for r in cand:
        u = []
        doi = str(r["doi"]).lower().replace("https://doi.org/", "").strip()
        m = re.match(r"10\.48550/arxiv\.(.+)", doi)
        if m:
            u.append("https://arxiv.org/pdf/" + m.group(1))
        try:
            j = json.load(open(os.path.join(SRC, r["id"] + ".oaloc.json"), encoding="utf-8"))
            for L in [j.get("best_oa_location") or {}] + (j.get("locations") or []):
                if L.get("pdf_url") and L["pdf_url"] not in u:
                    u.append(L["pdf_url"])
        except Exception:
            pass
        urls[r["id"]] = u[:3]
    got = {}
    for k in range(3):   # 1순위 주소를 한꺼번에, 실패한 것만 다음 주소로
        ps = []
        for r in cand:
            f = os.path.join(SRC, r["id"] + ".pdf")
            if r["id"] in got or k >= len(urls[r["id"]]):
                continue
            if os.path.exists(f) and open(f, "rb").read(5).startswith(b"%PDF"):
                got[r["id"]] = f; continue
            ps.append((r["id"], subprocess.Popen(["curl", "-s", "-L", "--max-time", "30", "--max-filesize", "40000000", "-A", UA, "-o", f, urls[r["id"]][k]])))
        for rid, p_ in ps:
            try:
                p_.wait(timeout=45)
            except Exception:
                p_.kill()
            f = os.path.join(SRC, rid + ".pdf")
            if os.path.exists(f) and open(f, "rb").read(5).startswith(b"%PDF"):
                got[rid] = f
    import pymupdf
    print("공개 전문 후보 %d편 중 %d편 받음:" % (len(cand), len(got)))
    for r in cand:
        if r["id"] in got:
            try:
                doc = pymupdf.open(got[r["id"]]); tx = "\n".join(pg.get_text() for pg in doc)[:400000]
                tx = re.sub(r"-\n(?=[a-z])", "", tx)
                open(os.path.join(SRC, r["id"] + ".full.txt"), "w", encoding="utf-8").write(tx)
                print("  - %s: %d쪽 %d자 → _tmp\\src\\%s.full.txt | %s" % (r["id"], len(doc), len(tx), r["id"], str(r.get("title", ""))[:60]))
            except Exception as e:
                print("  - %s: PDF 글자 추출 실패(%s)" % (r["id"], str(e)[:60]))
        else:
            print("  - %s: 공개 PDF 없음/막힘 (%d곳 시도) | %s" % (r["id"], len(urls[r["id"]]), str(r.get("title", ""))[:60]))
    if got:
        print("쓰는 법: 질문과 관련된 방법·자료·성능 수치를 Grep으로 찾아 문헌당 구절 2–3개를 원문 그대로 추가(loc에 절 이름), 그 문헌은 read=full로 다시 기록, 그 뒤 check를 한 번 더(전문이 원문 대조에 쓰임).")
    sys.exit(0)

if MODE == "render":
    if len(sys.argv) < 5:
        print(__doc__); sys.exit(2)
    tpl = TPL.replace("{stats}", STATS)
    outp = os.path.join(RUN, sys.argv[4]) if not os.path.isabs(sys.argv[4]) else sys.argv[4]
    ids = re.findall(r"\{(s[\w.-]+)\}", tpl)
    num = collections.OrderedDict(); miss = []; unsup = []
    for i in ids:
        for x in ([y for k in sents.get(i, {}).get("from", []) for y in sents.get(k, {}).get("chunks", []) or []] if sents.get(i, {}).get("from") else (sents.get(i, {}).get("chunks", []) or [])):
            rid = chunks.get(x, {}).get("ref")
            if rid and rid not in num:
                num[rid] = len(num) + 1
    body = tpl; blocked = []; synp = []
    for i in dict.fromkeys(ids):
        s = sents.get(i)
        if not s:
            miss.append(i); body = body.replace("{%s}" % i, ""); continue
        if verdicts.get(i, {}).get("label") == "unsupported":
            unsup.append(i); body = body.replace("{%s}" % i, ""); continue
        if any("quote_ok" in c_ for c_ in chunks.values()):   # 원문 대조를 통과한 구절이 없는 문장은 뺌(화면과 같은 규칙)
            ck = [y for k in s.get("from", []) for y in sents.get(k, {}).get("chunks", []) or []] if s.get("from") else (s.get("chunks", []) or [])
            if not any(chunks.get(k, {}).get("quote_ok") in (True, "approx") for k in ck):
                blocked.append(i); body = body.replace("{%s}" % i, ""); continue
        if s.get("from") and verdicts.get(i, {}).get("label") == "partial":   # 종합 문장은 근거 문장을 묶기만 하므로 재판정 뒤에도 부분 지지면 뺌(2026-12-16), 근거 문장은 그대로 남음
            synp.append(i); body = body.replace("{%s}" % i, ""); continue
        cl = [y for k in s.get("from", []) for y in sents.get(k, {}).get("chunks", []) or []] if s.get("from") else (s.get("chunks", []) or [])
        ns = sorted({num[chunks[x]["ref"]] for x in cl if x in chunks and chunks[x].get("ref") in num})
        body = body.replace("{%s}" % i, s.get("text", "").strip() + (" [%s]" % ", ".join(map(str, ns)) if ns else ""))
    body = re.sub(r"(?m)^[ \t]*[-*][ \t]*\n", "", body)   # 문장이 빠져 빈 목록 줄은 지움
    free = [l for l in TPL.splitlines() if len(l.strip()) > 40 and not re.search(r"\{s[\w.-]+\}", l)
            and not re.match(r"\s*(#|\|?\s*:?-{2,})", l) and not re.search(r"https?://", l)]
    refl = ["", "## 참고문헌", ""]
    for rid, n in num.items():
        r = refs.get(rid, {})
        link = ("https://doi.org/" + r["doi"]) if r.get("doi") else (r.get("url") or "")
        refl.append("%d. %s%s%s.%s %s" % (n, (r.get("authors") + " ") if r.get("authors") else "", "(%s). " % r["year"] if r.get("year") else "",
                                           r.get("title", rid), (" " + r["venue"] + ".") if r.get("venue") else "", link))
    os.makedirs(os.path.dirname(outp), exist_ok=True)
    if blocked:
        body = body.rstrip() + "\n\n> 원문 대조를 통과한 근거 구절이 없어 뺀 문장 %d개." % len(blocked)
    if synp:
        body = body.rstrip() + "\n\n> 근거 문장에 없는 내용이 섞여 뺀 종합 문장 %d개(근거 문장은 본문에 그대로 있음)." % len(synp)
    nfl = []
    if NF:   # 찾지 못한 자료마다 실제로 한 검색(출처·검색어·결과 수)을 붙임(2026-12-17)
        nfl = ["", "## 찾지 못한 자료의 검색 기록", ""]
        for l, hit, nos in NF:
            nfl.append("- %s" % (l[:80] + ("…" if len(l) > 80 else "")))
            nfl.append("  - 검색 %d건%s%s" % (len(hit), (": " + "; ".join("%s «%s»(결과 %s)" % (st.get("source", ""), str(st.get("query", ""))[:50], st.get("hits", "?")) for st in hit[:4]) + (" 외 %d건" % (len(hit) - 4) if len(hit) > 4 else "")) if hit else " — 맞는 검색 기록 없음",
                                          ("; 기록에 없는 검색처: " + ", ".join(nos)) if nos else ""))
    open(outp, "w", encoding="utf-8").write(body.rstrip() + "\n" + "\n".join(nfl) + ("\n" if nfl else "") + "\n".join(refl) + "\n")
    print("저장: %s | 문장 자리 %d · 참고문헌 %d" % (outp, len(set(ids)), len(num)))
    if miss:
        print("경고: 기록에 없는 문장 id:", ", ".join(miss))
    if unsup:
        print("뺀 불지지 문장:", ", ".join(unsup))
    if blocked:
        print("뺀 문장(원문 대조를 통과한 구절 없음):", ", ".join(blocked))
    if synp:
        print("뺀 종합 문장(최종 판정 부분 지지):", ", ".join(synp))
    if "{stats}" not in TPL:
        print("경고: 답 틀에 {stats} 자리가 없음(검증 집계는 손으로 쓰지 말고 {stats}로)")
    if HANDNUM:
        print("경고: 답 틀에 손으로 쓴 숫자 줄 %d개(집계면 {stats}로, 사실이면 sent로):" % len(HANDNUM))
        for l in HANDNUM[:5]:
            print("  -", l.strip()[:90])
    if any(not h or n for l, h, n in NF):
        print("경고: 검색 기록이 맞지 않는 '찾지 못했다' 줄:", "; ".join(l[:50] for l, h, n in NF if not h or n))
    if free:
        print("경고: {sN} 없이 쓴 긴 서술 줄 %d개(사실 주장이면 sent로 기록해 검증받을 것):" % len(free))
        for l in free[:8]:
            print("  -", l.strip()[:90])
    sys.exit(0)
if MODE == "kr":
    # 국내 논문 후보(무료·키 없음): OpenAlex 한국 저자 필터(영문 검색어) + OpenAlex 한국어 검색어 + Crossref 한국어 검색어를 동시에
    if len(sys.argv) < 5:
        print(__doc__); sys.exit(2)
    import urllib.parse
    en, ko = sys.argv[3], sys.argv[4]; yr = sys.argv[5] if len(sys.argv) > 5 else ""
    fy = (",from_publication_date:%s-01-01" % yr) if yr else ""
    SRC = os.path.join(RUN, "_tmp", "src"); os.makedirs(SRC, exist_ok=True)
    sel = "&select=title,publication_year,doi,primary_location,authorships,cited_by_count,language&per_page=25"
    reqs = [("OpenAlex(한국 저자)", "https://api.openalex.org/works?search=" + urllib.parse.quote(en) + "&filter=authorships.countries:KR" + fy + sel),
            ("OpenAlex(한국어)", "https://api.openalex.org/works?search=" + urllib.parse.quote(ko) + ("&filter=" + fy[1:] if fy else "") + sel),
            ("OpenAlex(한국어 붙여 쓰기)", "https://api.openalex.org/works?search=" + urllib.parse.quote(ko.replace(" ", "")) + ("&filter=" + fy[1:] if fy else "") + sel),
            ("Crossref(한국어)", "https://api.crossref.org/works?query.bibliographic=" + urllib.parse.quote(ko) + "&rows=25&select=title,DOI,container-title,issued,author,is-referenced-by-count" + ("&filter=from-pub-date:" + yr if yr else ""))]
    ps = []
    for i, (nm, u) in enumerate(reqs):
        f = os.path.join(SRC, "kr_%d.json" % i)
        ps.append((nm, f, subprocess.Popen(["curl", "-s", "-L", "--max-time", "25", "-o", f, u])))
    for nm, f, p_ in ps:
        try:
            p_.wait(timeout=40)
        except Exception:
            p_.kill()
    seen = set(); rows = []
    for nm, f, p_ in ps:
        try:
            j = json.load(open(f, encoding="utf-8"))
        except Exception:
            print("못 받음:", nm); continue
        items = j.get("results") if "results" in j else j.get("message", {}).get("items", [])
        for w in items or []:
            if "results" in j:
                t = w.get("title") or ""; y = w.get("publication_year"); d = (w.get("doi") or "").replace("https://doi.org/", "")
                v = ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or ""
                au = ", ".join(a["author"]["display_name"] for a in (w.get("authorships") or [])[:2]); c = w.get("cited_by_count")
            else:
                t = (w.get("title") or [""])[0]; y = ((w.get("issued") or {}).get("date-parts") or [[None]])[0][0]; d = w.get("DOI") or ""
                v = (w.get("container-title") or [""])[0]; au = ", ".join(((a.get("family") or "") + (a.get("given") or "")) for a in (w.get("author") or [])[:2]); c = w.get("is-referenced-by-count")
            k = d.lower() or re.sub(r"[\W_]+", "", t.lower())[:60]
            if not t or k in seen:
                continue
            seen.add(k); rows.append({"src": nm, "title": re.sub(r"<[^>]+>", "", t), "year": y, "venue": v, "doi": d, "authors": au, "cites": c})
    out = os.path.join(SRC, "kr_candidates.json"); json.dump(rows, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("국내 논문 후보 %d건(중복 제외) → %s" % (len(rows), out))
    for i, r in enumerate(rows[:60], 1):
        print("%2d. [%s] %s (%s) %s | %s | doi:%s" % (i, r["src"], r["title"][:80], r["year"], r["authors"][:20], r["venue"][:30], r["doi"]))
    sys.exit(0)
if MODE == "gaps":
    # 빠뜨린 핵심 논문 후보(2026-12-14): 채택 논문들이 여럿 함께 참고한 논문, 채택 논문을 여럿 인용한 논문을 OpenAlex 인용망에서 찾는다
    yr = sys.argv[3] if len(sys.argv) > 3 else ""
    SRC = os.path.join(RUN, "_tmp", "src"); os.makedirs(SRC, exist_ok=True)
    keep = [r for r in refs.values() if r.get("decision") == "keep" and r.get("doi")]
    ps = []
    for r in keep:
        doi = str(r["doi"]).lower().replace("https://doi.org/", "").strip()
        f = os.path.join(SRC, r["id"] + ".oag.json")
        if not os.path.exists(f):
            ps.append(subprocess.Popen(["curl", "-s", "-L", "--max-time", "20", "-o", f, "https://api.openalex.org/works/https://doi.org/" + doi + "?select=id,referenced_works"]))
    for p_ in ps:
        try:
            p_.wait(timeout=40)
        except Exception:
            p_.kill()
    kw = set(); refc = collections.Counter()
    for r in keep:
        try:
            j = json.load(open(os.path.join(SRC, r["id"] + ".oag.json"), encoding="utf-8"))
        except Exception:
            continue
        if j.get("id"):
            kw.add(j["id"].rsplit("/", 1)[-1])
        for w in set(j.get("referenced_works") or []):
            refc[w.rsplit("/", 1)[-1]] += 1
    if len(kw) < 2:
        print("채택 논문 중 OpenAlex에서 찾은 것이 %d편이라 인용망 후보를 만들 수 없음" % len(kw)); sys.exit(0)
    sel = "&select=id,doi,title,publication_year,cited_by_count,referenced_works,abstract_inverted_index,primary_location"
    fy = (",from_publication_date:%s-01-01" % yr) if yr else ""
    cand = [w for w, n in refc.most_common(40) if n >= 2 and w not in kw][:25]
    fa, fb = os.path.join(SRC, "gaps_refd.json"), os.path.join(SRC, "gaps_citing.json")
    pa = subprocess.Popen(["curl", "-s", "-L", "--max-time", "25", "-o", fa, "https://api.openalex.org/works?filter=openalex_id:" + "|".join(cand) + fy + "&per_page=50" + sel]) if cand else None
    pb = subprocess.Popen(["curl", "-s", "-L", "--max-time", "25", "-o", fb, "https://api.openalex.org/works?filter=cites:" + "|".join(sorted(kw)[:50]) + fy + "&per_page=100&sort=cited_by_count:desc" + sel])
    for p_ in (pa, pb):
        if p_:
            try:
                p_.wait(timeout=40)
            except Exception:
                p_.kill()
    have_doi = {str(r.get("doi", "")).lower().replace("https://doi.org/", "") for r in refs.values() if r.get("doi")}
    have_t = {re.sub(r"[\W_]+", "", str(r.get("title", "")).lower())[:60] for r in refs.values()}
    rows = []
    for f, how in ((fa, "refd"), (fb, "citing")):
        try:
            items = json.load(open(f, encoding="utf-8")).get("results") or []
        except Exception:
            items = []
        for w in items:
            wid = w["id"].rsplit("/", 1)[-1]; d = str(w.get("doi") or "").lower().replace("https://doi.org/", "")
            if wid in kw or (d and d in have_doi) or re.sub(r"[\W_]+", "", str(w.get("title") or "").lower())[:60] in have_t:
                continue
            n = refc[wid] if how == "refd" else len({x.rsplit("/", 1)[-1] for x in (w.get("referenced_works") or [])} & kw)
            if n < 2:
                continue
            pos = sorted((p, t) for t, ps_ in (w.get("abstract_inverted_index") or {}).items() for p in ps_)
            ab = " ".join(t for _, t in pos)
            if ab:
                open(os.path.join(SRC, "gap_" + wid + ".abstract.txt"), "w", encoding="utf-8").write(ab)
            rows.append((n, how, wid, w.get("title") or "", w.get("publication_year"), d, w.get("cited_by_count"),
                         ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or "", bool(ab)))
    rows.sort(key=None, reverse=True)
    print("채택 논문 %d편(OpenAlex 확인) 기준 빠뜨린 후보 %d건 — 질문 범위에 맞는 것만 최대 3편 추가(task=gap, 초록 파일에서 구절 그대로):" % (len(kw), len(rows)))
    for n, how, wid, t, y, d, c, v, hasab in rows[:10]:
        print("  - [%s %d편] %s (%s) %s | 피인용 %s | doi:%s | 초록 %s" % ("채택 논문이 함께 참고" if how == "refd" else "채택 논문을 인용", n, t[:90], y, v[:30], c, d,
              ("_tmp\\src\\gap_%s.abstract.txt" % wid) if hasab else "없음"))
    sys.exit(0)
print(__doc__); sys.exit(2)
