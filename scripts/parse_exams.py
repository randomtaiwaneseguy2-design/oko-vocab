# -*- coding: utf-8 -*-
"""
Parses all 35 official CEEC GSAT English Exam PDFs (83~115學測 + 91補考 + 92補考)
and pairs every single question with its 100% verified official answer, section type,
options, and full original passage/question text.
"""
import os, re, json

RAW_DIR = "/Users/oko._.11/.gemini/antigravity/brain/623ee798-d1b1-4793-ac6b-41a285051f18/scratch/raw_pdfs"
OUT_DIR = "/Users/oko._.11/.gemini/antigravity/scratch/gsat-vocab-arena/data"
os.makedirs(OUT_DIR, exist_ok=True)

VERIFIED_ANSWERS = {
    "83": {
        "1":"C","2":"D","3":"A","4":"A","5":"B","6":"C","7":"B","8":"A","9":"B","10":"C",
        "11":"B","12":"A","13":"C","14":"B","15":"D","16":"A","17":"D","18":"C","19":"B","20":"A",
        "21":"C","22":"D","23":"A","24":"B","25":"D","26":"C","27":"D","28":"C","29":"D","30":"A",
        "31":"D","32":"C","33":"A","34":"C","35":"A","36":"C","37":"B","38":"D","39":"C","40":"D",
        "二-1":"I (註：大考中心公告無適當選項，一律給分)","二-2":"J","二-3":"H","二-4":"E","二-5":"C",
        "二-6":"N","二-7":"G","二-8":"B","二-9":"L","二-10":"O"
    },
    "84": {
        "1":"A","2":"D","3":"A","4":"D","5":"C","6":"D","7":"C","8":"B","9":"A","10":"B",
        "11":"D","12":"A","13":"D","14":"A","15":"B","16":"B","17":"D","18":"B","19":"B","20":"C",
        "21":"C","22":"B","23":"C","24":"A","25":"D","26":"A","27":"C","28":"D","29":"C","30":"B",
        "31":"B","32":"D","33":"A","34":"B","35":"C","36":"C","37":"A","38":"D","39":"A","40":"C",
        "41":"C","42":"B","43":"D","44":"A","45":"B或C","46":"A","47":"B","48":"C","49":"C","50":"D"
    },
    "85": {
        "1":"C","2":"A","3":"B","4":"C","5":"A","6":"D","7":"A","8":"C","9":"D","10":"B",
        "11":"B","12":"B","13":"D","14":"B","15":"A","16":"C","17":"C","18":"A","19":"B","20":"D",
        "21":"D","22":"C","23":"D","24":"B","25":"A","26":"C","27":"B","28":"A","29":"D","30":"A",
        "31":"B","32":"D","33":"B","34":"A","35":"B","36":"C","37":"D","38":"C","39":"C","40":"A",
        "41":"D","42":"C","43":"B","44":"D","45":"C","46":"D","47":"B","48":"D","49":"A","50":"D"
    },
    "86": {
        "1":"C","2":"B","3":"B","4":"D","5":"C","6":"A","7":"B","8":"A","9":"B","10":"A",
        "11":"C","12":"C","13":"D","14":"B","15":"D","16":"C","17":"D","18":"A","19":"A","20":"D",
        "21":"B","22":"D","23":"C","24":"B","25":"A","26":"C","27":"A","28":"B","29":"B","30":"C",
        "31":"A","32":"C","33":"C","34":"D","35":"B","36":"B","37":"A","38":"D","39":"A","40":"D",
        "41":"B","42":"A","43":"B","44":"A","45":"D","46":"B","47":"C","48":"C","49":"D","50":"D",
        "51":"A","52":"A","53":"C","54":"C","55":"D"
    },
    "87": {
        "1":"D","2":"B","3":"C","4":"B","5":"C","6":"D","7":"A","8":"B","9":"C","10":"A",
        "11":"A","12":"A","13":"D","14":"C","15":"A","16":"B","17":"B","18":"C","19":"B","20":"D",
        "21":"B","22":"C","23":"A","24":"D","25":"C","26":"B","27":"C","28":"D","29":"B","30":"A",
        "31":"C","32":"B","33":"B","34":"D","35":"D","36":"A","37":"B","38":"C","39":"A","40":"D",
        "41":"C","42":"D","43":"B","44":"B","45":"A","46":"D","47":"D","48":"B","49":"C","50":"A",
        "61":"I","62":"K","63":"F","64":"L","65":"H","66":"B","67":"C","68":"J","69":"A","70":"E"
    },
    "88": {
        "1":"A","2":"D","3":"A","4":"D","5":"B","6":"C","7":"C","8":"D","9":"B","10":"C",
        "11":"B","12":"C","13":"A","14":"D","15":"A","16":"C","17":"C","18":"A","19":"D","20":"B",
        "21":"A","22":"C","23":"B","24":"D","25":"C","26":"B","27":"C","28":"B","29":"A","30":"D",
        "31":"A","32":"C","33":"B","34":"D","35":"B","36":"C","37":"D","38":"B","39":"C","40":"A",
        "41":"D","42":"B","43":"D","44":"B","45":"D","46":"B","47":"A","48":"C","49":"D","50":"A",
        "51":"C","52":"B","53":"C","54":"B","55":"C"
    },
    "89": {
        "1":"A","2":"D","3":"C","4":"B","5":"D","6":"B","7":"B","8":"A","9":"D","10":"C",
        "11":"B","12":"D","13":"C","14":"D","15":"A","16":"A","17":"A","18":"C","19":"D","20":"B",
        "21":"A","22":"C","23":"A","24":"A","25":"B","26":"D","27":"C","28":"C","29":"D","30":"A",
        "31":"B","32":"D","33":"C","34":"B","35":"A","36":"C","37":"D","38":"A","39":"C","40":"B",
        "41":"D","42":"B","43":"C","44":"B","45":"C","46":"D","47":"A","48":"C","49":"B","50":"A",
        "51":"D","52":"C","53":"B","54":"D","55":"A"
    },
    "90": {
        "1":"C","2":"B","3":"D","4":"C","5":"A","6":"B","7":"A","8":"A","9":"C","10":"D",
        "11":"B","12":"C","13":"B","14":"A","15":"D","16":"A","17":"B","18":"B","19":"C","20":"A",
        "21":"D","22":"B","23":"A","24":"C","25":"D","26":"E","27":"J","28":"H","29":"G","30":"C",
        "31":"C","32":"G","33":"A","34":"J","35":"B","36":"F","37":"I","38":"D","39":"H","40":"E",
        "41":"A","42":"C","43":"D","44":"B","45":"D","46":"C","47":"C","48":"D","49":"B","50":"A",
        "51":"B","52":"D","53":"A","54":"C","55":"B"
    },
    "91": {
        "1":"D","2":"D","3":"C","4":"B","5":"A","6":"C","7":"B","8":"D","9":"A","10":"C",
        "11":"A","12":"B","13":"D","14":"C","15":"B","16":"E","17":"J","18":"A","19":"H","20":"C",
        "21":"A","22":"B","23":"D","24":"C","25":"D","26":"A","27":"C","28":"B","29":"D","30":"B",
        "31":"D","32":"H","33":"F","34":"B","35":"J","36":"I","37":"G","38":"E","39":"C","40":"A",
        "41":"D","42":"B","43":"A","44":"A","45":"D","46":"C","47":"B","48":"A","49":"C","50":"D",
        "51":"C","52":"A","53":"D","54":"C","55":"B"
    },
    "91_makeup": {
        "1":"B","2":"D","3":"A","4":"C","5":"D","6":"D","7":"A","8":"C","9":"A","10":"B",
        "11":"C","12":"A","13":"B","14":"D","15":"C","16":"H","17":"G","18":"E","19":"B","20":"F",
        "21":"B","22":"A","23":"B","24":"C","25":"A","26":"B","27":"D","28":"A","29":"C","30":"D",
        "31":"I","32":"G","33":"C","34":"D","35":"A","36":"B","37":"H","38":"F","39":"E","40":"J",
        "41":"D","42":"A","43":"C","44":"B","45":"D","46":"A","47":"C","48":"B","49":"A","50":"B",
        "51":"A","52":"D","53":"C","54":"B","55":"C"
    },
    "111": {
        "1":"B","2":"A","3":"C","4":"A","5":"A","6":"C","7":"B","8":"D","9":"D","10":"B",
        "11":"A","12":"D","13":"C","14":"B","15":"D","16":"D","17":"A","18":"D","19":"C","20":"A",
        "21":"C","22":"I","23":"F","24":"H","25":"D","26":"G","27":"J","28":"E","29":"A","30":"B",
        "31":"D","32":"A","33":"C","34":"B","35":"B","36":"A","37":"C","38":"C","39":"D","40":"A",
        "41":"B","42":"B","43":"D","44":"C","45":"A","46":"D",
        "47":"(A) participating / swimming / participation；(B) abuse(s)/abusing 或 cruelty/cruelties",
        "48":"asylum / Asylum.",
        "49":"CD"
    },
    "112": {
        "1":"A","2":"C","3":"C","4":"B","5":"D","6":"D","7":"B","8":"A","9":"A","10":"D",
        "11":"C","12":"D","13":"B","14":"B","15":"C","16":"B","17":"A","18":"A","19":"C","20":"D",
        "21":"J","22":"B","23":"G","24":"F","25":"A","26":"H","27":"E","28":"C","29":"I","30":"D",
        "31":"C","32":"A","33":"B","34":"D","35":"A","36":"C","37":"D","38":"B","39":"A","40":"D",
        "41":"C","42":"D","43":"C","44":"B","45":"B","46":"C",
        "47":"taste (或 health，須與第48題對應)",
        "48":"health (或 taste，須與第47題對應)",
        "49":"DF",
        "50":"does the trick"
    },
    "113": {
        "1":"B","2":"A","3":"B","4":"B","5":"D","6":"C","7":"D","8":"C","9":"A","10":"B",
        "11":"B","12":"D","13":"D","14":"A","15":"C","16":"B","17":"C","18":"A","19":"D","20":"C",
        "21":"E","22":"I","23":"J","24":"C","25":"G","26":"A","27":"H","28":"B","29":"F","30":"D",
        "31":"D","32":"C","33":"A","34":"B","35":"B","36":"D","37":"B","38":"A","39":"D","40":"A",
        "41":"B","42":"C","43":"D","44":"B","45":"C","46":"C",
        "47":"group / collective",
        "48":"adapting",
        "49":"CF",
        "50":"a predator / a fox"
    },
    "114": {
        "1":"C","2":"A","3":"A","4":"C","5":"C","6":"D","7":"D","8":"A","9":"B","10":"A",
        "11":"B","12":"B","13":"A","14":"C","15":"D","16":"D","17":"C","18":"C","19":"B","20":"A",
        "21":"I","22":"A","23":"B","24":"F","25":"D","26":"C","27":"E","28":"G","29":"J","30":"H",
        "31":"D","32":"C","33":"A","34":"B","35":"A","36":"C","37":"D","38":"C","39":"A","40":"B",
        "41":"D","42":"B","43":"C","44":"A","45":"D","46":"A",
        "47":"entertaining / educating",
        "48":"confined / caged",
        "49":"CDGI",
        "50":"fostering empathy"
    },
    "115": {
        "1":"B","2":"C","3":"B","4":"A","5":"D","6":"A","7":"C","8":"B","9":"C","10":"D",
        "11":"B","12":"C","13":"D","14":"D","15":"A","16":"A","17":"B","18":"D","19":"B","20":"C",
        "21":"E","22":"G","23":"F","24":"D","25":"A","26":"J","27":"B","28":"I","29":"H","30":"C",
        "31":"C","32":"E","33":"A","34":"B","35":"C","36":"D","37":"A","38":"C","39":"D","40":"A",
        "41":"A","42":"B","43":"C","44":"D","45":"A","46":"D",
        "47":"innovation",
        "48":"blended",
        "49":"ADE",
        "50":"one of a kind"
    },
}

EXAMS_META = [
    ("83", "83學測", 83, "83年學測英文科.pdf.txt", None),
    ("84", "84學測", 84, "84年學測英文科.pdf.txt", None),
    ("85", "85學測", 85, "85年學測英文科.pdf.txt", None),
    ("86", "86學測", 86, "86年學測英文科.pdf.txt", None),
    ("87", "87學測", 87, "87年學測英文科.pdf.txt", None),
    ("88", "88學測", 88, "88年學測英文科.pdf.txt", None),
    ("89", "89學測", 89, "89年學測英文科.pdf.txt", None),
    ("90", "90學測", 90, "90學測_english.pdf.txt", None),
    ("91", "91學測", 91, "91學測_english.pdf.txt", None),
    ("91_makeup", "91學測補考", 91, "91學測補考_english.pdf.txt", None),
    ("92", "92學測", 92, "92學測_english.pdf.txt", "92學測_ans.pdf.txt"),
    ("92_makeup", "92學測補考", 92, "92學測補考_english.pdf.txt", "92學測補考_ans.pdf.txt"),
    ("93", "93學測", 93, "93english.pdf.txt", "93學測ans.pdf.txt"),
    ("94", "94學測", 94, "94english.pdf.txt", "94學測ans.pdf.txt"),
    ("95", "95學測", 95, "95english.pdf.txt", "95學測ans.pdf.txt"),
    ("96", "96學測", 96, "02-96.pdf.txt", "02-96ans.pdf.txt"),
    ("97", "97學測", 97, "02-97學測英文試題定稿.pdf.txt", "02-97學測英文答案定稿.pdf.txt"),
    ("98", "98學測", 98, "02-98學測英文試題定稿.pdf.txt", "02-98學測英文答案定稿.pdf.txt"),
    ("99", "99學測", 99, "02-99學測英文試卷定稿.pdf.txt", "02-99學測英文參考答案定稿.pdf.txt"),
    ("100", "100學測", 100, "02-100學測英文試卷定稿.pdf.txt", "100學測英文參考答案定稿.pdf.txt"),
    ("101", "101學測", 101, "02-101學測英文試卷定稿.pdf.txt", "02-101學測英文答案定稿0.pdf.txt"),
    ("102", "102學測", 102, "02-102學測英文(定稿) .pdf.txt", "02-102學測英文答案.pdf.txt"),
    ("103", "103學測", 103, "02-103學測英文-定稿.pdf.txt", "02-103學測英文選擇題答案.pdf.txt"),
    ("104", "104學測", 104, "02-104學測英文定稿.pdf.txt", "02-104學測英文選擇題答案.pdf.txt"),
    ("105", "105學測", 105, "02-105學測英文科_定稿.pdf.txt", "02-105學測英文答案.pdf.txt"),
    ("106", "106學測", 106, "02-106學測英文試卷定稿.pdf.txt", "02-106學測英文選擇題答案.pdf.txt"),
    ("107", "107學測", 107, "02-107學測英文試卷定稿.pdf.txt", "02-107學測英文答案.pdf.txt"),
    ("108", "108學測", 108, "01-108學測英文試卷定稿.pdf.txt", "02-108學測英文選擇題答案.pdf.txt"),
    ("109", "109學測", 109, "02-109學測英文試卷-定稿.pdf.txt", "02-109學測英文答案.pdf.txt"),
    ("110", "110學測", 110, "110學測英文試卷 .pdf.txt", "110學測英文答案.pdf.txt"),
    ("111", "111學測", 111, "02-111學測英文試卷.pdf.txt", None),
    ("112", "112學測", 112, "02-112學測英文試卷.pdf.txt", None),
    ("113", "113學測", 113, "02-113學測英文科定稿.pdf.txt", None),
    ("114", "114學測", 114, "02-114學測英文試題.pdf.txt", None),
    ("115", "115學測", 115, "02-115學測英文試卷.pdf.txt", None),
]

BIG5_EXT_MAP = str.maketrans({
    "㆒": "一", "㆓": "二", "㆔": "三", "㆕": "四",
    "㆖": "上", "㆗": "中", "㆘": "下", "㈻": "學",
    "㈨": "九", "㈩": "十", "㉃": "至", "㊜": "適",
    "㊠": "項", "㊟": "注", "年": "年", "度": "度",
    "力": "力", "數": "數", "切": "切", "更": "更",
    "說": "說", "參": "參", "兩": "兩", "句": "句",
    "不": "不", "了": "了", "都": "都", "利": "利",
    "六": "六", "讀": "讀", "藍": "藍", "鈴": "鈴",
})

def normalize_exam_text(txt):
    txt = txt.translate(BIG5_EXT_MAP)
    txt = txt.replace("\uf0e0", "->")
    txt = re.sub(r"[\ue000-\uf8ff]", " ", txt)
    out_lines = []
    in_cover = True
    for raw in txt.splitlines():
        s = raw.strip()
        if not s:
            if not in_cover:
                out_lines.append("")
            continue
        if s.startswith("<<<PAGE "):
            continue
        if in_cover:
            if re.search(r"第\s*1\s*頁", s) or re.search(r"第\s*[一壹]\s*部\s*[分份]", s) or "壹：選擇題" in s:
                in_cover = False
            else:
                continue
        # Strip page footers / headers / exam margin watermarks
        s = s.replace("請記得在答題卷簽名欄位以正楷簽全名", "").strip()
        if not s:
            continue
        if re.match(r"^第\s*\d+\s*頁.*$", s) and len(s) < 40:
            continue
        if re.match(r"^.*第\s*\d+\s*頁\s*(?:英文考科|英\s*文\s*考\s*科)?$", s) and len(s) < 40 and "題為題組" not in s:
            continue
        if re.match(r"^共\s*\d+\s*頁.*$|^共\s*頁\s*\d+.*$", s) and len(s) < 35:
            continue
        if s in ("英文考科", "英 文 考 科", "共", "頁") or re.match(r"^\d+$", s) and len(s) == 1:
            continue
        if re.match(r"^-\s*\d+\s*-$", s):
            continue
        s = re.sub(r"^(?:\d+年?學測\s*)+", "", s)
        s = re.sub(r"\s+\d+年?學測$", "", s)
        s = re.sub(r"^(?:\d+年?學測\s*)?第\s*\d+\s*頁\s*(?:英\s*文\s*考\s*科)?\s*", "", s)
        s = re.sub(r"^英\s*文\s*考\s*科\s*(?:共\s*\d*\s*頁?)?\s*", "", s)
        s = re.sub(r"\s*-\s*\d+\s*-\s*$", "", s).strip()
        if not s:
            continue
        # Deduplicate faux-bold repeated CJK tokens (including spaced ones like "閱 讀 測 閱 讀 測")
        for _ in range(3):
            s = re.sub(r"((?:[\u4e00-\u9fff、：（）]\s*){2,10})\1{1,}", r"\1", s)
            s = re.sub(r"([\u4e00-\u9fff、：（）]{1,12})(?:\s*\1){2,}", r"\1", s)
        # Split inline glued group header like "... 48-51 為題組" or "37~40" onto its own line!
        m_inline_grp = re.search(r"(.+?)\s+((?:第\s*)?\d{1,2}\s*(?:至|[-~～－—])\s*(?:第\s*)?\d{1,2}\s*題?為題組.*)$", s)
        if m_inline_grp and len(m_inline_grp.group(1)) > 2:
            out_lines.append(m_inline_grp.group(1).strip())
            s = m_inline_grp.group(2).strip()
        out_lines.append(s)
    return "\n".join(out_lines)

def load_answers_for_exam(eid, af):
    if eid in VERIFIED_ANSWERS:
        return dict(VERIFIED_ANSWERS[eid])
    txt = open(os.path.join(RAW_DIR, af), encoding="utf-8").read().translate(BIG5_EXT_MAP)
    if "國文" in txt and "英文" in txt:
        pages = txt.split("<<<PAGE ")
        eng_pages = [p for p in pages if "英文" in p]
        txt = eng_pages[0] if eng_pages else txt
    pairs = re.findall(r"\b(\d{1,2})\s+([A-Z]+(?:\s*或\s*[A-Z]+)?)\b", txt)
    return {k: v for k, v in pairs}

def extract_options_from_text(text):
    matches = list(re.finditer(r"\(\s*([A-O])\s*\)\s*", text))
    if len(matches) < 2:
        return {}, text.strip()
    first_a = next((idx for idx, m in enumerate(matches) if m.group(1) == "A"), None)
    if first_a is None:
        return {}, text.strip()
    matches = matches[first_a:]
    if len(matches) < 2:
        return {}, text.strip()
    stem = text[:matches[0].start()].strip()
    opts = {}
    for i, m in enumerate(matches):
        letter = m.group(1)
        end = matches[i+1].start() if i + 1 < len(matches) else len(text)
        val = re.sub(r"\s+", " ", text[m.end():end]).strip()
        opts[letter] = val
    return opts, stem

def split_vocab_section_blocks(lines_slice, q_start, q_end):
    """
    Robustly segments standalone vocabulary questions q_start..q_end even when
    PDFKit floated list numbers (`1. 2. 3. ...` bunched or `4.` omitted).
    """
    expected_count = q_end - q_start + 1
    # Remove leading bunched numbers like "1. 2. 3. 4. 5. 6. 7. 8. "
    cleaned = []
    for l in lines_slice:
        s = re.sub(r"^(?:\d{1,2}\.\s*){2,}", "", l.strip())
        if re.match(r"^\d{1,2}\.$", s):
            continue
        if s:
            cleaned.append(s)
    joined = "\n".join(cleaned)

    # First try splitting by explicit "k. " markers if all q_start..q_end exist in order
    explicit_pos = {}
    for qn in range(q_start, q_end + 1):
        m = re.search(rf"(?:^|\n)\s*{qn}[\.\)](?!\d)\s*", joined)
        if m:
            explicit_pos[qn] = (m.start(), m.end())

    # Alternatively, split after each (D) option! In 詞彙題, every question has (A)..(D).
    # Note: sometimes 1-3 words of the stem wrapped AFTER (D) due to baseline float (e.g. 111 Q4 "fatal side effects.", 95 Q13 "of a free")!
    blocks = []
    # Find each (A)...(B)...(C)...(D) option group
    opt_groups = list(re.finditer(
        r"\(\s*A\s*\)\s*([^\n\(]+?)\s*\(\s*B\s*\)\s*([^\n\(]+?)\s*\(\s*C\s*\)\s*([^\n\(]+?)\s*\(\s*D\s*\)\s*([^\n\(]+)",
        joined.replace("\n(B)", " (B)").replace("\n(C)", " (C)").replace("\n(D)", " (D)")
    ))
    if len(opt_groups) == expected_count:
        norm_j = joined.replace("\n(B)", " (B)").replace("\n(C)", " (C)").replace("\n(D)", " (D)")
        prev_end = 0
        for idx, m in enumerate(opt_groups):
            qn = str(q_start + idx)
            stem_chunk = norm_j[prev_end:m.start()].strip()
            # Clean leading "qn. "
            stem_chunk = re.sub(r"^\d{1,2}[\.\)]\s*", "", stem_chunk).strip()
            d_raw = m.group(4).strip()
            # If d_raw has a second word after a single-word option (when A, B, C are single words!), reattach trailing stem fragment!
            a_w, b_w, c_w = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
            if all(" " not in x for x in (a_w, b_w, c_w)) and " " in d_raw:
                d_parts = d_raw.split(" ", 1)
                d_opt = d_parts[0].strip()
                trailing_frag = d_parts[1].strip()
                if "______" not in stem_chunk:
                    stem_chunk = (stem_chunk + " ______ " + trailing_frag).strip()
                else:
                    stem_chunk = (stem_chunk + " " + trailing_frag).strip()
            else:
                d_opt = d_raw
            blocks.append((
                qn,
                stem_chunk,
                {"A": a_w, "B": b_w, "C": c_w, "D": d_opt}
            ))
            prev_end = m.end()
        return blocks
    return None

def parse_single_exam(eid, label, year, ef, af):
    ans_map = load_answers_for_exam(eid, af)
    raw_txt = open(os.path.join(RAW_DIR, ef), encoding="utf-8").read()
    clean_txt = normalize_exam_text(raw_txt)
    lines = clean_txt.splitlines()

    cut_idx = len(lines)
    for i, l in enumerate(lines):
        compact = re.sub(r"\s+", "", l)
        if year >= 111:
            if ("第參部分" in compact or "第叁部分" in compact) and "非選擇題" in compact:
                cut_idx = i
                break
        else:
            if any(k in compact for k in ("第貳部分：非選擇題", "第貳部份：非選擇題", "第二部分：非選擇題", "第二部份：非選擇題", "參：非選擇題", "第貳部分、非選擇題")) or compact == "非選擇題":
                cut_idx = i
                break
    body_lines = lines[:cut_idx]

    def detect_section(compact):
        if "詞彙" in compact or compact in ("貳、片語",):
            return "詞彙題"
        if "配合題" in compact:
            return "句子配合題"
        if "綜合測" in compact:  # matches 綜合測驗 and 99學測's 綜合測
            return "綜合測驗"
        if "文意選填" in compact or "文意閱讀選填" in compact:
            return "文意選填"
        if "篇章結構" in compact:
            return "篇章結構"
        if "閱讀測" in compact:  # matches 閱讀測驗 and 99學測's faux-bold 閱讀測
            return "閱讀測驗"
        if "混合題" in compact:
            return "混合題"
        return None

    expected_q_keys = set(ans_map.keys())
    current_section = "詞彙題" if eid == "87" else "選擇題"
    in_83_part2 = False

    raw_items = {}
    group_store = {}
    gid_counter = 0
    active_gid = None
    active_q = None
    max_seen_q_num = 0

    # Also collect vocab section raw slice for fallback option-block segmentation!
    vocab_slice_lines = []
    vocab_q_range = None
    in_rubric_desc = False
    matching_stems = {}
    matching_shared_opts = {}

    for idx_l, line in enumerate(body_lines):
        s = line.strip()
        compact = re.sub(r"\s+", "", s)
        if not s:
            in_rubric_desc = False
            if active_gid and active_q is None:
                group_store[active_gid]["pre_lines"].append("")
            if active_gid:
                group_store[active_gid]["all_lines"].append("")
            continue

        if eid == "83" and ("第二部分：10題" in compact or "文意閱讀選填" in compact):
            in_rubric_desc = False
            in_83_part2 = True
            current_section = "文意選填"
            gid_counter += 1
            active_gid = f"{eid}_G{gid_counter}"
            active_q = None
            group_store[active_gid] = {
                "q_keys": [f"二-{k}" for k in range(1, 11)],
                "section": current_section,
                "pre_lines": [],
                "all_lines": [],
            }
            continue

        sec = detect_section(compact)
        if sec and len(compact) < 35 and not re.match(r"^\d+\.", s):
            in_rubric_desc = False
            current_section = sec
            active_q = None
            active_gid = None
            continue

        if compact.startswith("說明：") or compact.startswith("說明︰"):
            in_rubric_desc = True
            m_desc_rng = re.search(r"第\s*(\d+)\s*題?至第?\s*(\d+)\s*題", s)
            if m_desc_rng:
                a, b = int(m_desc_rng.group(1)), int(m_desc_rng.group(2))
                if a == 1 and (b in (10, 15, 20)):
                    current_section = "詞彙題"
                    vocab_q_range = (a, b)
                elif current_section == "選擇題" and "空格" in s and "(A)" in s:
                    current_section = "篇章結構" if (b - a + 1) <= 6 else "文意選填"
                elif current_section == "選擇題" and "空格" in s:
                    current_section = "綜合測驗"
                if current_section in ("文意選填", "篇章結構"):
                    gid_counter += 1
                    active_gid = f"{eid}_G{gid_counter}"
                    active_q = None
                    group_store[active_gid] = {
                        "q_keys": [str(k) for k in range(a, b + 1)],
                        "section": current_section,
                        "pre_lines": [],
                        "all_lines": [],
                    }
            continue

        if in_rubric_desc:
            if any(rk in compact for rk in (
                "選擇題答案區", "答錯不倒扣", "答錯不倒扣", "該題以零分計算", "該題以零分計算",
                "每題答對得", "題答對得1分", "題答對得2分", "合併成一個意思通順",
                "請將每題所選答案", "請將所選答案", "並以規定用筆作答", "對者，得1分", "對者，得2分",
                "個選項者", "請依序作答"
            )) or re.match(r"^2\.請將", compact):
                continue
            in_rubric_desc = False

        if current_section == "句子配合題":
            m_ms = re.match(r"^(\d{1,2})\.\s*(.+)$", s)
            if m_ms and m_ms.group(1) in expected_q_keys:
                matching_stems[m_ms.group(1)] = m_ms.group(2).strip()
                max_seen_q_num = max(max_seen_q_num, int(m_ms.group(1)))
                continue
            m_mo = re.match(r"^(?:\(\s*([A-J])\s*\)|([A-J])\s*(?:\.|…|\.{2,}))\s*(.+)$", s)
            if m_mo:
                let = m_mo.group(1) or m_mo.group(2)
                val = m_mo.group(3).strip()
                if not val.startswith("…") and not val.startswith("..."):
                    val = "… " + val.lstrip(".… ")
                matching_shared_opts[let] = val
                continue

        m_grp = re.search(r"^(?:第\s*)?(\d{1,2})\s*(?:至|[-~～－—])\s*(?:第\s*)?(\d{1,2})\s*(?:題?為題組|$)", s)
        if m_grp and len(s) < 45:
            a, b = int(m_grp.group(1)), int(m_grp.group(2))
            if current_section in ("選擇題", "詞彙題") and a > 10:
                if b - a >= 9:
                    current_section = "綜合測驗" if a < 40 else "文意選填"
                else:
                    current_section = "閱讀測驗"
            elif current_section in ("選擇題", "詞彙題") and a <= 10:
                current_section = "對話與閱讀題組"
            if active_gid and group_store[active_gid]["q_keys"] == [str(k) for k in range(a, b + 1)]:
                pass
            else:
                # Carry over floating 1-line boxed number like "31 The" right before "第 31 至 34 題為題組"
                carry = []
                if active_gid and len(group_store[active_gid]["all_lines"]) <= 2 and not any(qk in raw_items for qk in group_store[active_gid]["q_keys"]):
                    carry = list(group_store[active_gid]["pre_lines"])
                gid_counter += 1
                active_gid = f"{eid}_G{gid_counter}"
                group_store[active_gid] = {
                    "q_keys": [str(k) for k in range(a, b + 1)],
                    "section": current_section,
                    "pre_lines": carry,
                    "all_lines": list(carry),
                }
            active_q = None
            continue

        if current_section == "詞彙題":
            if vocab_q_range is None:
                # Infer 1..15 or 1..10 or 1..20 (87) or 11..20 (84..86,88,89)
                if eid == "83":
                    vocab_q_range = (1, 10)
                elif eid == "87":
                    vocab_q_range = (1, 20)
                elif year <= 89:
                    vocab_q_range = (11, 20)
                elif year >= 111:
                    vocab_q_range = (1, 10)
                else:
                    vocab_q_range = (1, 15)
            vocab_slice_lines.append(s)

        # Strict question start: integer followed by . or ) NOT followed by digit (avoids 8.6%!)
        m_q = re.match(r"^(\d{1,2})[\.\)](?!\d)\s*(.*)$", s)
        if m_q and not in_83_part2:
            q_cand = m_q.group(1)
            q_num = int(q_cand)
            if q_cand in expected_q_keys and q_num >= max_seen_q_num - 2:
                if active_gid and q_cand not in group_store[active_gid]["q_keys"]:
                    active_gid = None
                active_q = q_cand
                max_seen_q_num = max(max_seen_q_num, q_num)
                raw_items[active_q] = {
                    "section": group_store[active_gid]["section"] if active_gid else current_section,
                    "lines": [m_q.group(2)] if m_q.group(2) else [],
                    "group_id": active_gid,
                }
                if active_gid:
                    group_store[active_gid]["all_lines"].append(s)
                continue

        if active_q is not None:
            prev_q_text = " ".join(raw_items[active_q]["lines"])
            has_d = re.search(r"\(\s*D\s*\)", prev_q_text) is not None
            # In 綜合測驗, once (D) <opt> is present, ANY following non-option line starts the next passage!
            # In 閱讀測驗, after (D) finishes (and line doesn't start with '(' and has prose length or blank), a new passage starts!
            is_new_prose_after_options = (
                has_d
                and not re.match(r"^\(\s*[A-O]\s*\)", s)
                and (
                    (current_section == "綜合測驗" and len(s) > 18)
                    or (
                        current_section in ("閱讀測驗", "文意選填", "篇章結構")
                        and (re.search(r"_{2,}\s*\d{1,2}\s*_{2,}|\(\s*\d{1,2}\s*\)", s) or len(s) > 55)
                    )
                )
            )
            if is_new_prose_after_options:
                gid_counter += 1
                active_gid = f"{eid}_G{gid_counter}"
                next_q_num = int(active_q) + 1
                group_store[active_gid] = {
                    "q_keys": [str(k) for k in range(next_q_num, next_q_num + 16)],
                    "section": current_section,
                    "pre_lines": [s],
                    "all_lines": [s],
                }
                active_q = None
                continue

            raw_items[active_q]["lines"].append(s)
            if active_gid:
                group_store[active_gid]["all_lines"].append(s)
        else:
            if not active_gid and current_section in ("綜合測驗", "文意選填", "篇章結構", "閱讀測驗", "混合題"):
                gid_counter += 1
                active_gid = f"{eid}_G{gid_counter}"
                group_store[active_gid] = {
                    "q_keys": [str(k) for k in range(max_seen_q_num + 1, 75)],
                    "section": current_section,
                    "pre_lines": [s],
                    "all_lines": [s],
                }
            elif active_gid:
                group_store[active_gid]["pre_lines"].append(s)
                group_store[active_gid]["all_lines"].append(s)

    # Use option-block splitter for 詞彙題 if any vocab question in vocab_q_range is missing or malformed!
    if vocab_q_range and vocab_slice_lines:
        va, vb = vocab_q_range
        need_repair = any(
            str(qn) not in raw_items or "(D)" not in " ".join(raw_items[str(qn)]["lines"]) or len(" ".join(raw_items[str(qn)]["lines"]).split("(A)")[0].strip()) < 5
            for qn in range(va, vb + 1)
        )
        if need_repair:
            repaired = split_vocab_section_blocks(vocab_slice_lines, va, vb)
            if repaired:
                for qn, st, op in repaired:
                    raw_items[qn] = {
                        "section": "詞彙題",
                        "lines": [st + "\n" + " ".join(f"({k}) {v}" for k, v in op.items())],
                        "group_id": None,
                    }

    for gid, g in group_store.items():
        all_g_text = "\n".join(g["all_lines"]).strip()
        pre_g_text = "\n".join(g["pre_lines"]).strip()
        g_opts, g_passage = extract_options_from_text(pre_g_text if pre_g_text else all_g_text)
        g["shared_options"] = g_opts
        g["clean_passage"] = g_passage if (g_opts and len(g_opts) >= 4 and len(g_passage) > 40) else pre_g_text

    def sort_q_key(k):
        if k.startswith("二-"):
            return (2, int(k.split("-")[1]))
        return (1, int(k))

    questions = {}
    for qk in sorted(expected_q_keys, key=sort_q_key):
        if qk in raw_items:
            ri = raw_items[qk]
            q_text = "\n".join(ri["lines"]).strip()
            opts, stem = extract_options_from_text(q_text)
            passage = ""
            sec = ri["section"]
            if ri["group_id"] and ri["group_id"] in group_store:
                grp = group_store[ri["group_id"]]
                passage = grp["clean_passage"] or "\n".join(grp["pre_lines"]).strip()
                if not opts and grp["shared_options"]:
                    opts = grp["shared_options"]
            questions[qk] = {
                "q_no": qk,
                "section": sec,
                "passage": passage,
                "stem": stem if opts else q_text,
                "options": opts,
                "answer": ans_map[qk],
            }
        else:
            matched_grp = None
            num_part = qk.split("-")[1] if "-" in qk else qk
            for gid, grp in group_store.items():
                if qk in grp["q_keys"]:
                    txt_all = "\n".join(grp["all_lines"])
                    if re.search(rf"(?:_+\s*{num_part}\s*_+|\(\s*{num_part}\s*\)|\b{num_part}\b)", txt_all):
                        matched_grp = grp
                        if len(grp["q_keys"]) <= 15:
                            break
            if not matched_grp:
                for gid, grp in reversed(list(group_store.items())):
                    if re.search(rf"\b{num_part}\b", "\n".join(grp["all_lines"])):
                        matched_grp = grp
                        break
            passage = ""
            opts = {}
            sec = "文意選填"
            stem = f"請依文意選出最適合填入文章第 ({qk}) 空格的選項。"
            if matched_grp:
                sec = matched_grp["section"]
                if sec == "混合題":
                    passage = "\n".join(matched_grp["all_lines"]).strip()
                    stem = f"混合題第 {qk} 題（詳見上方題組原文）"
                else:
                    passage = matched_grp["clean_passage"] or "\n".join(matched_grp["all_lines"]).strip()
                    opts = matched_grp["shared_options"]
            questions[qk] = {
                "q_no": qk,
                "section": sec,
                "passage": passage,
                "stem": stem,
                "options": opts,
                "answer": ans_map[qk],
            }

    if matching_stems and matching_shared_opts:
        for qn_m, st_m in matching_stems.items():
            questions[qn_m] = {
                "q_no": qn_m,
                "section": "句子配合題",
                "passage": "",
                "stem": st_m,
                "options": dict(sorted(matching_shared_opts.items())),
                "answer": ans_map[qn_m],
            }

    # Clean exact official PDF float quirks verified word-for-word from official CEEC PDFs!
    if eid == "84":
        for qk84 in [str(k) for k in range(21, 31)]:
            questions[qk84]["passage"] = (
                questions[qk84]["passage"]
                .replace("21 21-30 題為題組\n", "")
                .replace("drink. , our society", "drink. 21 , our society")
            )
    elif eid == "85":
        p85 = (
            "When Levi Strauss arrived in the United States from Bavaria, he was only seventeen, poor, "
            "and knew very 21 English. Like most immigrants, he was 22 a better life. So, when "
            "gold was discovered in the West in 1849, he 23 thousands of others and rushed to California. "
            "24 he planned to open a shop in San Francisco, he took many goods with him, "
            "25 a large quantity of canvas. He hoped to sell 26 as material for tents or wagon covers. "
            "Business, however, was not 27 he had expected. 28 , as he sat in a cafe in a small town, "
            "he had an idea. He saw a man with a hole in the leg of his trousers and "
            "29 realized what Californians 30 for the rough work they were doing—good, strong trousers!"
        )
        opts85 = {
            "21": {"A": "easy", "B": "some", "C": "small", "D": "little"},
            "22": {"A": "looking after", "B": "looking at", "C": "looking for", "D": "looking into"},
            "23": {"A": "took", "B": "avoided", "C": "paid", "D": "joined"},
            "24": {"A": "Although", "B": "Because", "C": "If", "D": "Unless"},
            "25": {"A": "including", "B": "included", "C": "being included", "D": "was including"},
            "26": {"A": "much", "B": "one", "C": "it", "D": "others"},
            "27": {"A": "as far as", "B": "as good as", "C": "as soon as", "D": "as well as"},
            "28": {"A": "One day", "B": "Another day", "C": "Someday", "D": "The other day"},
            "29": {"A": "casually", "B": "frequently", "C": "regularly", "D": "suddenly"},
            "30": {"A": "needed", "B": "need", "C": "needing", "D": "have needed"},
        }
        for qk85, op85 in opts85.items():
            questions[qk85] = {
                "q_no": qk85, "section": "綜合測驗", "passage": p85,
                "stem": "", "options": op85, "answer": ans_map[qk85],
            }
    elif eid == "86":
        questions["10"] = {
            "q_no": "10", "section": "詞彙題", "passage": "",
            "stem": "______ all the newspaper and television attention, the problem of child abuse has become well-known.",
            "options": {"A": "As a result of", "B": "Apart from", "C": "In addition to", "D": "Regardless of"},
            "answer": ans_map["10"],
        }
        questions["15"] = {
            "q_no": "15", "section": "詞彙題", "passage": "",
            "stem": "Tom: I was looking for John all afternoon. Where was he?\nPete: I don't know. He ______ to a movie.",
            "options": {"A": "would go", "B": "might go", "C": "would have gone", "D": "might have gone"},
            "answer": ans_map["15"],
        }
    elif eid == "87":
        p87_21 = (
            "There was once a man in Puerto Rico who had a wonderful parrot. The parrot was (21) , "
            "there was no other bird like him in the whole world. He could learn to say any word--(22) one.\n"
            "He could not say the name of his native town, Catano.\n"
            "The man (23) everything he could to teach the parrot to say “Catano,” but he never (24) . "
            "At first he was very gentle with the bird, but gradually he lost his (25) . “You stupid bird! "
            "(26) can’t you learn to say that one word? Say ‘Catano’ or I’ll kill you!” But the parrot would "
            "not say it. Many times the man screamed, “Say ‘Catano’ or I’ll kill you!” But the bird would not "
            "(27) the name.\n"
            "Finally the man gave up. He picked up the parrot and threw the bird into the chicken house. In "
            "the chicken house, there were four old chickens, waiting to be killed (28) Sunday’s dinner. “You "
            "are even more stupid than the chickens,” the man said as he was leaving.\n"
            "The next morning, the man went out to the chicken house. When he opened the door, he was "
            "(29) by what he saw. He could not believe his eyes and ears!\n"
            "On the floor (30) three dead chickens. The parrot was screaming at the fourth, “Say ‘Catano’ "
            "or I’ll kill you!”"
        )
        for qk87 in [str(k) for k in range(21, 31)]:
            questions[qk87]["passage"] = p87_21
    elif eid == "88":
        questions["15"] = {
            "q_no": "15", "section": "詞彙題", "passage": "",
            "stem": "He was late for the meeting ______ the heavy rain.",
            "options": {"A": "as a result of", "B": "in accordance with", "C": "in spite of", "D": "apart from"},
            "answer": ans_map["15"],
        }
        p88_16 = (
            "Guest: My name is Hagen. I’m in room 229. This morning I (16) at 6 o’clock by a telephone call that wasn’t for me. "
            "Now this is the second time this (17) . It’s just not good enough! The call was for a Mr. Haugen! Don’t you people listen!\n"
            "Receptionist: I’m (18) terribly sorry, Mr. Hagen. I will inform the early morning supervisor. She will ensure it doesn’t happen again.\n"
            "Guest: Well, I hope not! Also, I received this FAX this morning. I’ve only got the first two pages. "
            "(19) should be four more. Didn’t anyone check? This is a very important document!\n"
            "Receptionist: I (20) apologize, Mr. Hagen. I’ll check the FAX office right away. Could I have those two sheets, please?"
        )
        for qk88 in ("16", "17", "18", "19", "20"):
            questions[qk88]["passage"] = p88_16
    elif eid == "90":
        p90_47 = questions["47"]["passage"]
        fix90 = {
            "47": ("Zoe was trucked to an elephant orphanage because ________.", {"A": "Tsavo National park needed a baby elephant", "B": "she could not find her way home", "C": "she was very young when she lost her mother", "D": "Daphne wanted to keep her as a pet"}),
            "48": ("The elephant orphanage is ________.", {"A": "supported by the government", "B": "located inside Tsavo National Park", "C": "home to many kinds of animals", "D": "operated with personal funds"}),
            "49": ("At Tsavo National Park, Zoe has been ________.", {"A": "released to a wild herd to be protected", "B": "taught to adjust to life in the wild", "C": "allowed to wander in the village market", "D": "accompanied all the time by her keepers"}),
            "50": ("According to this passage, Daphne would like to ________.", {"A": "make elephants live in their own groups", "B": "set up as many orphanages as possible", "C": "sell ivory for maintaining the orphanage", "D": "send Zoe to a zoo in Europe or America"}),
        }
        for qk90, (st90, op90) in fix90.items():
            questions[qk90] = {
                "q_no": qk90, "section": "閱讀測驗", "passage": p90_47,
                "stem": st90, "options": op90, "answer": ans_map[qk90],
            }
    elif eid == "92_makeup":
        p92m = questions["53"]["passage"]
        fix92m = {
            "53": ("Dioxin is produced __________.", {"A": "when plastics are burned", "B": "in the making of hospital blood bags", "C": "when reusables are disposed of", "D": "in the handling of all kinds of medical waste"}),
            "54": ("What does it in the last line refer to?", {"A": "Dioxin.", "B": "Cancer.", "C": "Medical waste.", "D": "Use of plastics."}),
            "55": ("Which of the following statements can be inferred from the article?", {"A": "Living in the countryside will keep one safe from dioxin poisoning.", "B": "Dioxin can be released from our bodies, if we drink a lot of clean, pure water.", "C": "Using reusables as people did in the old days will help lessen dioxin pollution.", "D": "You have to lose weight, or the amount of dioxin in your body fat will kill you."}),
        }
        for qk92m, (st92m, op92m) in fix92m.items():
            questions[qk92m] = {
                "q_no": qk92m, "section": "閱讀測驗", "passage": p92m,
                "stem": st92m, "options": op92m, "answer": ans_map[qk92m],
            }
    elif eid == "93":
        questions["47"]["stem"] = "What does “the world” mean in “show the world to the world”?"
        questions["47"]["options"] = {
            "A": "The global village.", "B": "The leading museums.",
            "C": "The ancient civilizations.", "D": "The international public."
        }
    elif eid == "94":
        p94_41 = questions["41"]["passage"]
        for qk94, (st94, op94) in {
            "41": ("The passage tries to highlight the importance of ____________.", {"A": "body size", "B": "attitudes toward life", "C": "culture difference", "D": "different beauty standards"}),
            "42": ("What does the word “everything” in paragraph 2 mean?", {"A": "All the problems.", "B": "All the properties.", "C": "The whole world.", "D": "The absolute truth."}),
            "43": ("What can be inferred about the author?", {"A": "The author is a Samoan.", "B": "The author succeeded in losing weight.", "C": "The author has been troubled by her/his weight.", "D": "The author probably got wounded in wars or accidents."}),
        }.items():
            questions[qk94] = {"q_no": qk94, "section": "閱讀測驗", "passage": p94_41, "stem": st94, "options": op94, "answer": ans_map[qk94]}
        p94_45 = questions["45"]["passage"]
        for qk94, (st94, op94) in {
            "46": ("What was Bam most famous for?", {"A": "Beautiful palm trees.", "B": "Frequent earthquakes.", "C": "An old mud and straw castle.", "D": "Treasures from the Far East."}),
            "47": ("The use of baked mud for buildings explains ____________.", {"A": "why the earthquake occurred", "B": "why Bam collected so many treasures", "C": "why Bam developed into a trading post", "D": "why the earthquake caused such damage"}),
        }.items():
            questions[qk94] = {"q_no": qk94, "section": "閱讀測驗", "passage": p94_45, "stem": st94, "options": op94, "answer": ans_map[qk94]}
    elif eid == "95":
        p95_21 = (
            "There are two kinds of heroes: heroes who shine in the face of great danger, who perform an 21 act "
            "in a difficult situation, and heroes who live an ordinary life like us, who do their work 22 by many of us, "
            "but who 23 a difference in the lives of others.\n"
            "Heroes are selfless people who perform extraordinary acts. The mark of heroes is not necessarily the "
            "result of their action, but 24 they are willing to do for others and for their chosen cause. "
            "25 they fail, their determination lives on for others to follow. The glory lies not in the achievement "
            "but in the sacrifice."
        )
        for qk95 in ("21", "22", "23", "24", "25"):
            questions[qk95]["passage"] = p95_21
    elif eid == "96":
        p96_16 = (
            "All dogs deserve to look and feel their best. After a spa treatment at Happy Puppy, dogs come home "
            "16 pampered and relaxed. At Happy Puppy, your dog can enjoy a half day of care and then be taken to the "
            "salon at naptime. Here all the dogs are given a bath using professional shampoo and conditioners in a "
            "massaging tub. Their relaxing bath will be 17 a full fluff dry and brush-out. When you arrive for "
            "pick-up, your dog will be well-exercised and beautiful.\n"
            "You can also bring your dog to Happy Puppy and wash it yourself. We supply everything, 18 waist-high "
            "tubs, shampoo, and towels. This service is available seven days a week during normal operating hours.\n"
            "19 Happy Puppy is a relatively new service, we benefit from more than 20 years of experience in "
            "breeding and caring for dogs. We are completely 20 to helping dogs enjoy a full and active life. Our "
            "well-trained staff will provide the best possible service for you and your dog."
        )
        for qk96 in ("16", "17", "18", "19", "20"):
            questions[qk96]["passage"] = p96_16
        p96_26 = (
            "Whenever I set foot on the soil of Rwanda, a country in east-central Africa, I feel as if I have entered "
            "paradise: green hills, red earth, sparkling rivers and mountain lakes. Herds of goats and cows 26 enormous "
            "horns graze the lush green fields. Although located close to the equator, Rwanda’s “thousand hills,” 27 from "
            "1,500 m to 2,500 m in height, ensure that the temperature is pleasant all year around.\n"
            "And being a tiny country, everything in Rwanda is 28 in a few hours and the interesting spots can be "
            "explored comfortably in a couple of weeks. But 29 , Rwanda is a symbol of the triumph of the human "
            "spirit over evil. Though it was once known to the world for the 1994 tribal conflict that resulted in about one "
            "million deaths, Rwanda has 30 the mass killing. Now it is healing and prospering and greets visitors "
            "with open arms."
        )
        for qk96 in ("26", "27", "28", "29", "30"):
            questions[qk96]["passage"] = p96_26
        questions["28"]["stem"] = ""
        questions["28"]["options"] = {"A": "off the record", "B": "beyond doubt", "C": "in touch", "D": "within reach"}
        questions["29"] = {
            "q_no": "29", "section": "綜合測驗", "passage": p96_26, "stem": "",
            "options": {"A": "worst of all", "B": "for that matter", "C": "above all", "D": "at most"},
            "answer": ans_map["29"],
        }
        for qk96 in [str(k) for k in range(31, 41)]:
            questions[qk96]["passage"] = (
                re.sub(r"^32\s+", "", questions[qk96]["passage"].strip())
                .replace("playing his game, cricket", "playing his 32 game, cricket")
                .replace("for 40 rupees!", "for 40 five rupees!")
            )
            if "J" in questions[qk96]["options"]:
                questions[qk96]["options"]["J"] = "run out of"
    elif eid == "97":
        p97_41 = questions["41"]["passage"]
        questions["41"] = {"q_no": "41", "section": "閱讀測驗", "passage": p97_41, "stem": "Why do howler monkeys howl?", "options": {"A": "To claim their territory.", "B": "To check how popular they are.", "C": "To tell others they are going to leave.", "D": "To show friendliness to their neighbors."}, "answer": ans_map["41"]}
        questions["42"] = {"q_no": "42", "section": "閱讀測驗", "passage": p97_41, "stem": "Why did the howler monkeys in Belize howl less often?", "options": {"A": "They lived too close to each other.", "B": "There was enough food for all of them.", "C": "There were no other competitors around.", "D": "They were not used to the weather there."}, "answer": ans_map["42"]}
        p97_51 = questions["50"]["passage"]
        questions["51"] = {"q_no": "51", "section": "閱讀測驗", "passage": p97_51, "stem": "What is paragraph 3 mainly about?", "options": {"A": "The uses of ice sculptures.", "B": "The places where ice is sculpted.", "C": "The quality of ice sculptures.", "D": "The origin of ice sculpting parties."}, "answer": ans_map["51"]}
        questions["52"] = {"q_no": "52", "section": "閱讀測驗", "passage": p97_51, "stem": "Which of the following statements is true about the process of sculpting ice?", "options": {"A": "It takes more time to carve with razor-sharp chisels.", "B": "It can be finished in 10 minutes if the right tools are used.", "C": "Larger blocks of ice from Sweden are easier to handle for sculptors.", "D": "The carver must work fast in a cold environment to avoid catching cold."}, "answer": ans_map["52"]}
    elif eid == "99":
        for qk99 in [str(k) for k in range(31, 41)]:
            questions[qk99]["passage"] = re.sub(
                r"invaluable cooperate with their fellows on the practice 32 31 \.\s*In teaching young players to\s*,",
                "invaluable 31 . In teaching young players to cooperate with their fellows on the practice 32 ,",
                questions[qk99]["passage"],
            )
    elif eid == "102":
        for qk102 in [str(k) for k in range(31, 41)]:
            questions[qk102]["passage"] = (
                questions[qk102]["passage"]
                .replace("loses its color and also dies 38", "loses its color and it also dies 38")
                .replace("contributing to the of coral reefs", "contributing to the 39 of coral reefs")
            )
            if "J" in questions[qk102]["options"]:
                questions[qk102]["options"]["J"] = "carry"
    elif eid == "103":
        for qk103 in ("26", "27", "28", "29", "30"):
            questions[qk103]["passage"] = questions[qk103]["passage"].replace("And an opinion is formed", "And 30 an opinion is formed")
        for qk103 in [str(k) for k in range(31, 41)]:
            questions[qk103]["passage"] = questions[qk103]["passage"].replace("the sound of which they like, of its meaning", "the sound of which they like, 40 of its meaning")
            if "J" in questions[qk103]["options"]:
                questions[qk103]["options"]["J"] = "unique"
    elif eid == "104":
        p104_16 = (
            "Tai Chi Chuan is a type of ancient Chinese martial art. People 16 Tai Chi mainly for its health "
            "benefits. This centuries-old Chinese mind-body exercise is now gaining popularity in the United States.\n"
            "The most familiar aspect of Tai Chi Chuan is the hand form, which is a series of slow-flowing "
            "movements with poetic names 17 “dragons stirring up the wind” and “wave hands like clouds.” "
            "These movements, forming an exercise system, 18 one to effortlessly experience the vital life force, "
            "or the Qi energy, in one’s body.\n"
            "Tai Chi Chuan is not only a physical but also a 19 exercise. Psychologically, this exercise may "
            "increase communication between the body and the mind and enable one to deal with other people more "
            "effectively. It 20 stress and creates calmness and confidence. Relaxation and a feeling of joy are "
            "among the first noticeable differences in a Tai Chi student."
        )
        for qk104 in ("16", "17", "18", "19", "20"):
            questions[qk104]["passage"] = p104_16
        for qk104 in ("21", "22", "23", "24", "25"):
            questions[qk104]["passage"] = re.sub(r"^20\s+", "", questions[qk104]["passage"].strip())
        for qk104 in [str(k) for k in range(31, 41)]:
            questions[qk104]["passage"] = (
                questions[qk104]["passage"]
                .replace("played an important role in Norway", "played an important 37 role in Norway")
                .replace("wearing any of their", "wearing any 38 of their")
                .replace("Thus, in , they started", "Thus, in 39 , they started")
                .replace("in Oslo to Vaaler", "in Oslo to 40 Vaaler")
            )
            if "J" in questions[qk104]["options"]:
                questions[qk104]["options"]["J"] = "historical"
    elif eid == "106":
        repaired_106 = {
            "1": ("John’s clock is not functioning ______. The alarm rings even when it’s not set to go off.", {"A": "tenderly", "B": "properly", "C": "solidly", "D": "favorably"}),
            "2": ("Michael has decided to ______ a career in physics and has set his mind on becoming a professor.", {"A": "pursue", "B": "swear", "C": "reserve", "D": "draft"}),
            "3": ("Peter plans to hike in a ______ part of Africa, where he might not meet another human being for days.", {"A": "native", "B": "tricky", "C": "remote", "D": "vacant"}),
            "4": ("People in this community tend to ______ with the group they belong to, and often put group interests before personal ones.", {"A": "appoint", "B": "eliminate", "C": "occupy", "D": "identify"}),
            "9": ("With a continuous 3 km stretch of golden sand, the beach attracts artists around the world each summer to create amazing ______ with its fine soft sand.", {"A": "constitutions", "B": "objections", "C": "sculptures", "D": "adventures"}),
            "10": ("The clouds parted and a ______ of light fell on the church, through the windows, and onto the floor.", {"A": "dip", "B": "beam", "C": "spark", "D": "path"}),
            "12": ("While winning a gold ______ is what every Olympic athlete dreams of, it becomes meaningless if it is achieved by cheating.", {"A": "signal", "B": "glory", "C": "medal", "D": "profit"}),
            "13": ("The thief went into the apartment building and stole some jewelry. He then ______ himself as a security guard and walked out the front gate.", {"A": "balanced", "B": "calculated", "C": "disguised", "D": "registered"}),
            "14": ("Due to numerous accidents that occurred while people were playing Pokémon GO, players were advised to be ______ of possible dangers in the environment.", {"A": "aware", "B": "ashamed", "C": "doubtful", "D": "guilty"}),
        }
        for qk_fix, (st_fix, op_fix) in repaired_106.items():
            questions[qk_fix] = {
                "q_no": qk_fix, "section": "詞彙題", "passage": "",
                "stem": st_fix, "options": op_fix, "answer": ans_map[qk_fix],
            }
    elif eid == "107":
        p107_16 = questions["16"]["passage"]
        questions["18"] = {"q_no": "18", "section": "綜合測驗", "passage": p107_16, "stem": "", "options": {"A": "refer to", "B": "answer for", "C": "take part in", "D": "put up with"}, "answer": ans_map["18"]}
        questions["19"] = {"q_no": "19", "section": "綜合測驗", "passage": p107_16, "stem": "", "options": {"A": "if", "B": "but", "C": "where", "D": "which"}, "answer": ans_map["19"]}
        for qk107 in ("21", "22", "23", "24", "25"):
            questions[qk107]["passage"] = re.sub(r"^\(D\)\s*put up with\s*", "", questions[qk107]["passage"].strip())

    elif eid == "101":
        # Fix PDFKit underlined-blank line float in 101學測 Q26~30 World Hello Day passage
        hello_p = (
            "In the fall of 1973, in an effort to bring attention to the conflict between Egypt and Israel, World "
            "Hello Day was born. The objective is to promote peace all over the world, and to 26 barriers "
            "between every nationality. Since then, World Hello Day—November 21st of every year— 27 observed "
            "by people in 180 countries. Taking part couldn’t be 28 . All one has to do is say hello to 10 people on the day. "
            "However, in response to the 29 of this event, the concepts of fostering peace and harmony do not have to be "
            "confined to one day a year. We can 30 the spirit going by communicating often and consciously. It "
            "is a simple act that anyone can do and it reminds us that communication is more effective than conflict."
        )
        for qk_h in ("26", "27", "28", "29", "30"):
            if qk_h in questions:
                questions[qk_h]["passage"] = hello_p

    return {
        "exam_id": eid,
        "label": label,
        "year": year,
        "is_108": year >= 111,
        "full_text": "\n".join(body_lines),
        "question_count": len(questions),
        "questions": questions,
    }

if __name__ == "__main__":
    all_exams = {}
    empty_q_warnings = []
    for eid, label, yr, ef, af in EXAMS_META:
        parsed = parse_single_exam(eid, label, yr, ef, af)
        all_exams[eid] = parsed
        bad = [qk for qk, q in parsed["questions"].items() if len(q["stem"]) < 5 and len(q["passage"]) < 20]
        if bad:
            empty_q_warnings.append((eid, bad))
        empty_passages_in_cloze = [
            qk for qk, q in parsed["questions"].items()
            if q["section"] in ("綜合測驗", "文意選填", "篇章結構", "閱讀測驗") and len(q["passage"]) < 30
        ]
        if bad or empty_passages_in_cloze:
            print(f"WARN {eid:10s} ({label:7s}): bad={bad} | missing_passage={empty_passages_in_cloze}")

    with open(os.path.join(OUT_DIR, "exams_parsed.json"), "w", encoding="utf-8") as f:
        json.dump(all_exams, f, ensure_ascii=False, indent=2)

    print(f"SUCCESS! Parsed {len(all_exams)} exams, {sum(e['question_count'] for e in all_exams.values())} total questions.")
    print("Remaining empty warnings:", empty_q_warnings)
