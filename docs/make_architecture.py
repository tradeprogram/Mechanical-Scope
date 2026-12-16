# -*- coding: utf-8 -*-
# Mechanical-Scope README 아키텍처 그림. Mechanical-Pen README 그림(architecture_reference.py)과 같은 문법:
# 가로 6.8 in, 0~100 등비율 좌표, 글자 3단(9.0 / 8.0 / 7.2 pt), 단계 머리띠, 흰 처리 상자, 파스텔 입력 평행사변형,
# 직각 화살표, 핵심 출력 빨강, 남색 블록 1개, 저장 전 글자 겹침 검사
# 사용: python -X utf8 make_architecture.py [출력.png]
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import patches

plt.rcParams["font.family"] = ["Arial", "Malgun Gothic"]
plt.rcParams["axes.unicode_minus"] = False
OUT = sys.argv[1] if len(sys.argv) > 1 else "architecture.png"

T_HEAD, T_BODY, T_SMALL = 9.0, 8.0, 7.2
INK, EDGE, FRAME, BAND, NAVY, RED, BLUE = "#1F1F1F", "#404040", "#F2F2F2", "#D9D9D9", "#1F3864", "#C00000", "#2F5597"
W, H = 100.0, 63.0
fig = plt.figure(figsize=(6.8, 6.8 * H / W))
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(0, H); ax.set_aspect("equal"); ax.axis("off")

COLS = [(3.0, 16.5), (22.5, 38.5), (43.5, 60.5), (65.5, 80.0), (84.5, 98.0)]
HEADS = ["질문", "수집", "원문 대조", "문장 검증", "답"]
for (x0, x1), name in zip(COLS, HEADS):
    ax.add_patch(patches.Rectangle((x0, 57.5), x1 - x0, 4.0, fc=BAND, ec="none", zorder=1))
    ax.text((x0 + x1) / 2, 59.5, name, fontsize=T_HEAD, fontweight="bold", color=INK, ha="center", va="center", zorder=3)

LANES = [
    ("조사 실행 절차", "scope_pipeline.md, 하위 과제 4–5개를 조사원이 동시에", "#DCE6F2", "조사 질문\n(논문 갈래만\n되묻기)",
     "OpenAlex, arXiv,\nCrossref, 웹,\n국내 학술 사이트", "scope_check.py\ncheck --dry, check\n원문에 없음 0", "lint,\n검증 에이전트 판정,\n고친 문장 재판정",
     "문장마다 [n]\n근거 보고서", "원문 문장으로 교체"),
    ("팝업 뷰어", "scope_viewer.py, scope_server.js (127.0.0.1)", "#FFF2CC", "events.jsonl\n기록 파일",
     "추론, 검색,\n읽은 페이지 흐름", "출처 목록,\n원문 대조 결과", "문장별 근거 구절,\n지지, 부분, 불지지",
     "후속 질문\nclaude -p\n--resume", ""),
]
LANE_Y = [38.5, 20.5]
LANE_H, BOX_Y, BOX_H = 17.0, 2.6, 9.6
for (name, scope, pastel, t_in, t_col, t_chk, t_ver, t_out, loop), y in zip(LANES, LANE_Y):
    ax.add_patch(patches.FancyBboxPatch((1.0, y), 98.0, LANE_H, boxstyle="round,pad=0,rounding_size=1.2", fc=FRAME, ec="#7F7F7F", lw=0.8, zorder=0))
    ax.text(2.2, y + LANE_H - 2.1, name, fontsize=T_BODY, fontweight="bold", color=INK, ha="left", va="center", zorder=3)
    ax.text(22.5, y + LANE_H - 2.1, scope, fontsize=T_SMALL, color="#404040", ha="left", va="center", zorder=3)
    by = y + BOX_Y; cy = by + BOX_H / 2
    (x0, x1) = COLS[0]; s = 1.6; w = x1 - x0 - s - 1.0; h = BOX_H - 1.0
    for k in (2, 1, 0):
        dx, dy = 0.5 * k, 0.5 * k
        ax.add_patch(patches.Polygon([(x0 + dx, by + dy), (x0 + w + dx, by + dy), (x0 + w + s + dx, by + h + dy), (x0 + s + dx, by + h + dy)],
                                     closed=True, fc=pastel, ec=EDGE, lw=0.6, zorder=2 + (2 - k) * 0.1))
    ax.text(x0 + (w + s) / 2, by + h / 2, t_in, fontsize=T_SMALL, color=INK, ha="center", va="center", zorder=3, linespacing=1.25)
    for (cx0, cx1), txt in zip(COLS[1:4], (t_col, t_chk, t_ver)):
        ax.add_patch(patches.Rectangle((cx0, by), cx1 - cx0, BOX_H, fc="white", ec=EDGE, lw=0.7, zorder=2))
        ax.text((cx0 + cx1) / 2, cy, txt, fontsize=T_SMALL, color=INK, ha="center", va="center", zorder=3, linespacing=1.25)
    (ox0, ox1) = COLS[4]
    ax.add_patch(patches.FancyBboxPatch((ox0, by), ox1 - ox0, BOX_H, boxstyle="round,pad=0,rounding_size=1.0", fc="white", ec="black", lw=1.8, zorder=2))
    ax.text((ox0 + ox1) / 2, cy, t_out, fontsize=T_BODY, fontweight="bold", color=RED, ha="center", va="center", zorder=3, linespacing=1.25)
    ends = [COLS[0][1] + 0.6, COLS[1][1], COLS[2][1], COLS[3][1]]
    starts = [COLS[1][0], COLS[2][0], COLS[3][0], COLS[4][0]]
    for a, b in zip(ends, starts):
        ax.annotate("", xy=(b - 0.3, cy + 1.2), xytext=(a + 0.3, cy + 1.2),
                    arrowprops=dict(arrowstyle="-|>", color="black", lw=1.0, shrinkA=0, shrinkB=0, mutation_scale=8), zorder=4)
    if loop:
        rx, lx, ly = (COLS[2][0] + COLS[2][1]) / 2, (COLS[1][0] + COLS[1][1]) / 2, by - 1.3
        ax.plot([rx, rx, lx], [by, ly, ly], color=BLUE, lw=1.0, zorder=4, solid_capstyle="butt")
        ax.annotate("", xy=(lx, by), xytext=(lx, ly), arrowprops=dict(arrowstyle="-|>", color=BLUE, lw=1.0, shrinkA=0, shrinkB=0, mutation_scale=8), zorder=4)
        ax.text((rx + lx) / 2 + 1.0, ly - 0.05, loop, fontsize=T_SMALL, color=BLUE, ha="center", va="center", zorder=5,
                bbox=dict(boxstyle="square,pad=0.1", fc=FRAME, ec="none"))

# 모듈 9개: 상황별로 읽는 처리 상자
y3, h3 = 6.0, 13.0
ax.add_patch(patches.FancyBboxPatch((1.0, y3), 98.0, h3, boxstyle="round,pad=0,rounding_size=1.2", fc=FRAME, ec="#7F7F7F", lw=0.8, zorder=0))
ax.text(2.2, y3 + h3 - 2.1, "모듈 9개", fontsize=T_BODY, fontweight="bold", color=INK, ha="left", va="center", zorder=3)
ax.text(22.5, y3 + h3 - 2.1, "상황에 맞는 modules/<모듈>/SKILL.md를 읽고 따름", fontsize=T_SMALL, color="#404040", ha="left", va="center", zorder=3)
MODS = [((3.0, 21.0), "문헌 조사", "literature-review\ncitation-management"),
        ((23.0, 40.0), "조사 보고서", "deep-research\n(Claude 앱 내장)"),
        ((42.0, 70.0), "아이디어, 가설", "brainstorming-research-ideas\ncreative-thinking-for-research\nhypothesis-generation"),
        ((72.0, 98.0), "근거 점검, 시장, 경쟁", "scientific-critical-thinking\nmarket-research-reports\ncompetitive-brief")]
for (mx0, mx1), head, body in MODS:
    ax.add_patch(patches.Rectangle((mx0, y3 + 0.8), mx1 - mx0, 8.8, fc="white", ec=EDGE, lw=0.7, zorder=2))
    ax.text((mx0 + mx1) / 2, y3 + 8.2, head, fontsize=T_SMALL, fontweight="bold", color=INK, ha="center", va="center", zorder=3)
    ax.text((mx0 + mx1) / 2, y3 + 4.4, body, fontsize=T_SMALL, color=INK, ha="center", va="center", zorder=3, linespacing=1.2)

ax.add_patch(patches.Rectangle((1.0, 0.6), 98.0, 4.4, fc=NAVY, ec="none", zorder=2))
ax.text(50.0, 2.8, "원문 대조를 통과한 구절만 답의 근거로 씀. 시험 질문 3개에서 기록 구절과 답 근거 구절의 원문 일치 1.000",
        fontsize=T_SMALL, fontweight="bold", color="white", ha="center", va="center", zorder=3)

fig.canvas.draw(); r = fig.canvas.get_renderer()
items = [t for t in ax.texts if t.get_visible() and t.get_text().strip()]
boxes = [(t.get_text().replace(chr(10), " ")[:28], t.get_window_extent(renderer=r).shrunk(0.94, 0.80)) for t in items]
hits = [(a[0], b[0]) for i, a in enumerate(boxes) for b in boxes[i + 1:] if a[1].overlaps(b[1])]
bad_glyph = [t.get_text() for t in items if "·" in t.get_text() or "—" in t.get_text()]
# 상자 밖으로 넘친 글자: 모듈 상자 글이 상자 폭을 넘는지
inv = ax.transData.inverted()
over = []
for (mx0, mx1), head, body in MODS:
    for t in items:
        if t.get_text() in (head, body):
            e = t.get_window_extent(renderer=r); (ex0, _), (ex1, _) = inv.transform((e.x0, e.y0)), inv.transform((e.x1, e.y1))
            if ex0 < mx0 + 0.4 or ex1 > mx1 - 0.4:
                over.append(head)
print("글자 겹침", len(hits), hits, "| 가운뎃점·줄표", bad_glyph, "| 상자 넘침", over)
if hits or bad_glyph or over:
    sys.exit(1)
fig.savefig(OUT, dpi=280, bbox_inches="tight", pad_inches=0.04, facecolor="white")
print("저장:", OUT)
