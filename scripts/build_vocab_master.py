# -*- coding: utf-8 -*-
import os, re, json, csv, subprocess
from supplement_data import SUPPLEMENT_108_ZH, PHRASE_DICT

PROJECT_DIR = "/Users/oko._.11/.gemini/antigravity/scratch/gsat-vocab-arena"
SCRATCH_DIR = "/Users/oko._.11/.gemini/antigravity/brain/623ee798-d1b1-4793-ac6b-41a285051f18/scratch"
DATA_DIR = os.path.join(PROJECT_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

ceec111_txt = open(os.path.join(SCRATCH_DIR, "ceec111.txt"), encoding="utf-8").read()
prep1_txt = open(os.path.join(SCRATCH_DIR, "prep1.txt"), encoding="utf-8").read()

# Fix the 2 official PDF line glitches in ceec111_txt
ceec111_txt = ceec111_txt.replace("calm v./adj./n\n", "calm v./adj./n.\n")
ceec111_txt = ceec111_txt.replace("sportsman/sportswoma\nn n.", "sportsman/sportswoman n.")

ceec111_lines = ceec111_txt.splitlines()
lv_start = next(i for i, l in enumerate(ceec111_lines) if l.strip().startswith("依級別排序 第一級"))
alpha_start = next(i for i in range(lv_start, len(ceec111_lines)) if ceec111_lines[i].strip().startswith("依字母排序 A"))

level_map_zh = {"第一級": 1, "第二級": 2, "第三級": 3, "第四級": 4, "第五級": 5, "第六級": 6}
pos_atom = r"(?:\(?(?:n|v|adj|adv|prep|conj|pron|art|aux|interj|det)\.\)?)"
pos_end_re = re.compile(rf"^(.+?)\s+({pos_atom}(?:\s*/\s*{pos_atom})*)$")

ceec_entries = {}
cur_lv = 1
buf = ""

def add_ceec(word, pos, lv, raw):
    w = word.strip()
    if not w:
        return
    k = w.lower().replace("’", "'")
    clean_pos = pos.replace("(", "").replace(")", "").replace(" ", "")
    if k not in ceec_entries:
        ceec_entries[k] = {
            "word": w.replace("’", "'"),
            "raw_entry": raw,
            "pos": clean_pos,
            "level": lv,
            "in_108": True,
        }
    else:
        ceec_entries[k]["level"] = min(ceec_entries[k]["level"], lv)
        for p_tok in clean_pos.split("/"):
            if p_tok and p_tok not in ceec_entries[k]["pos"].split("/"):
                ceec_entries[k]["pos"] += "/" + p_tok

for raw_l in ceec111_lines[lv_start:alpha_start]:
    s = raw_l.strip()
    if not s or s == "高中英文參考詞彙表" or s == "依級別排序" or re.match(r"^\d+$", s):
        continue
    switched = False
    for zh_lv, num_lv in level_map_zh.items():
        if s == zh_lv or s == f"依級別排序 {zh_lv}":
            cur_lv = num_lv
            switched = True
            break
    if switched:
        continue
    buf = (buf + " " + s).strip() if buf else s
    m = pos_end_re.match(buf)
    if m:
        hw, pos = m.group(1).strip(), m.group(2).strip()
        raw = buf
        buf = ""
        m_pron = re.match(r"^([A-Za-z]+)\s+\(([^)]+)\)$", hw)
        if m_pron:
            add_ceec(m_pron.group(1), pos, cur_lv, raw)
            for sub in m_pron.group(2).split(","):
                add_ceec(sub.strip(), pos, cur_lv, raw)
            continue
        for part in hw.split("/"):
            part = part.strip()
            if part == "argue(argument)":
                add_ceec("argue", "v.", cur_lv, raw)
                add_ceec("argument", "n.", cur_lv, raw)
            elif part.endswith("(ment)"):
                stem = part[:-6]
                base_pos = pos.split("/")[0].strip() if "/(n.)" in pos.replace(" ", "") else pos
                add_ceec(stem, base_pos, cur_lv, raw)
                add_ceec(stem + "ment", "n.", cur_lv, raw)
            elif part.endswith("(ism)"):
                stem = part[:-5]
                add_ceec(stem, pos, cur_lv, raw)
                add_ceec(stem + "ism", "n.", cur_lv, raw)
            elif part.endswith("(s)"):
                stem = part[:-3]
                add_ceec(stem, pos, cur_lv, raw)
                if stem.lower() in ("saving", "ethic", "statistic", "tactic", "wood", "greeting", "refreshment", "comic", "congratulation", "wage", "scale", "measure"):
                    add_ceec(stem + "s", "n.", cur_lv, raw)
            else:
                add_ceec(part, pos, cur_lv, raw)

# Parse old-curriculum 7000 list (prep1)
def collapse_brackets(m):
    inner = m.group(1)
    if "\n" in inner and not re.search(r"[\u4e00-\u9fff]", inner) and "LEVEL" not in inner:
        return "[" + re.sub(r"\s+", " ", inner).replace(" ͵", "͵").replace("͵ ", "͵").replace(" ˋ", "ˋ").replace("ˋ ", "ˋ").strip() + "]"
    return m.group(0)

prep_norm = re.sub(r"\[([^\]]{1,45})\]", collapse_brackets, prep1_txt)
prep_norm = re.sub(r"([\u4e00-\u9fff\uff09\)；，。！])\s*([A-Za-z][A-Za-z0-9\-\'\(\)/\.]+)\s*(\[)", r"\1\n\2 \3", prep_norm)

def is_phonetic_bracket(b):
    inner = b[1:-1].strip()
    if not inner or inner in ("C", "U", "S", "P", "複", "單") or inner.startswith("+") or inner.startswith("（"):
        return False
    if re.search(r"[\u4e00-\u9fff]", inner):
        return False
    if any(tag in inner for tag in ("that", "V-ing", "to-V", "v-ing", "wh-")):
        return False
    return True

POS_NORM_MAP = {"a.": "adj.", "ad.": "adv.", "vt.": "v.", "vi.": "v.", "num.": "n.", "pl.": "n."}

def normalize_pos(pos_str):
    if not pos_str:
        return "n."
    toks = []
    for raw_t in re.findall(r"(?:vt|vi|v|n|adj|adv|a|ad|prep|conj|pron|art|aux|interj|det|num|pl)\.", pos_str.lower()):
        norm_t = POS_NORM_MAP.get(raw_t, raw_t)
        if norm_t not in toks:
            toks.append(norm_t)
    return "/".join(toks) if toks else pos_str

HOMOGRAPH_WORDS = {
    "associate","addict","record","present","conduct","content","contest","contract",
    "contrast","convert","convict","conflict","desert","digest","attribute","object",
    "permit","produce","progress","project","protest","rebel","refuse","subject",
    "suspect","tear","wind","wound","bow","lead","live","minute","read","row","close","use"
}

def clean_zh_text(raw_def, headword=""):
    # Remove PUA symbols (arrows like \uf0db, \uf0df)
    raw_def = re.sub(r"[\ue000-\uf8ff]", "", raw_def)
    # Remove leading secondary slash phonetic like `/ [ˋæktrɪs] n.`
    raw_def = re.sub(r"^\s*/\s*\[[^\]]+\]\s*(?:(?:vt|vi|v|n|adj|adv|a|ad|prep|conj|pron|art|aux|interj|det|num|pl)\.\s*/?\s*)*", "", raw_def)
    # Remove grammar brackets like [+v-ing], [C], [U], [C, U], []
    raw_def = re.sub(r"\[\+[^\]]*\]?", "", raw_def)
    raw_def = re.sub(r"\(\+[^\)]*\)?", "", raw_def)
    raw_def = re.sub(r"\[[CUSP複單,\s]*\]", "", raw_def)
    raw_def = re.sub(r"\[[CUSP複單,\s]*$", "", raw_def)
    raw_def = re.sub(r"\(同：[^)]*\)?", "", raw_def)
    raw_def = re.sub(r"同：[A-Za-z ,]+$", "", raw_def)
    # If another English headword + [phonetic] got merged at column/level transition (e.g. "農業的 AI/artificial intelligence [...]"), truncate before it!
    raw_def = re.sub(r"(?<=[\u4e00-\u9fff\uff09\)])\s+[A-Za-zÀ-ÿ\*][A-Za-zÀ-ÿ0-9/\.\- \*]*\s*\[[^\]]+\].*$", "", raw_def)
    raw_def = re.sub(r"(?<=[\u4e00-\u9fff])\s+[^\s\u4e00-\u9fff]*\].*$", "", raw_def)
    raw_def = re.sub(r"^\s*(?:[A-Za-z]+\s*)?\[[^\]]+\]\s*(?:(?:vt|vi|v|n|adj|adv|a|ad|prep|conj|pron|art|aux|interj|det|num|pl)\.\s*/?\s*)*", "", raw_def)
    raw_def = re.sub(r"\s*=\s*[A-Za-z][A-Za-z\s\(\)=\[\]ɑ-ʯˋ͵]+$", "", raw_def)
    raw_def = re.sub(r"\([A-Za-z]+\s*\[[^\]]+\]\)", "", raw_def)
    raw_def = raw_def.replace("[；", "；").replace("[]", "")
    # Also if trailing English headword without bracket got merged at end after CJK (e.g. "暗殺 administer / administrate")
    raw_def = re.sub(r"(?<=[\u4e00-\u9fff])\s+[A-Za-z]{3,}(?:\s*/\s*[A-Za-z]{3,})+\s*$", "", raw_def)
    hw_base = re.sub(r"\d+$", "", headword).split("/")[0].split("(")[0].strip().lower()
    if hw_base not in HOMOGRAPH_WORDS:
        # Truncate stray column-merged [phonetic] after Chinese definition (e.g. advantage -> 優點，優勢 [əˋbord]...)
        raw_def = re.sub(r"(?<=[\u4e00-\u9fff])\s*\[[^\]]+\].*$", "", raw_def)
    else:
        # Keep second sense for homographs, just remove the phonetic bracket itself
        raw_def = re.sub(r"\[[^\]]+\]", "；", raw_def)
    raw_def = re.sub(r"\s*=\s*[A-Za-z][A-Za-z\s\(\)=]+$", "", raw_def)
    raw_def = re.sub(r"\s+", " ", raw_def).strip()
    m_pos = re.match(r"^((?:(?:\(\d+\)\s*)?(?:vt|vi|v|n|adj|adv|a|ad|prep|conj|pron|art|aux|interj|det|num|pl)\.\s*/?\s*)+)(.*)$", raw_def)
    pos = ""
    zh = raw_def
    if m_pos:
        pos = normalize_pos(m_pos.group(1).strip())
        zh = m_pos.group(2).strip()
    # Fix spaces inside CJK caused by line wraps (e.g. "使 專注" -> "使專注", "尷尬 的" -> "尷尬的")
    zh = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", zh)
    zh = re.sub(r"；\s*；+", "；", zh)
    zh = zh.strip(" ；;，,/")
    return pos, zh

prep_entries = {}
cur_old_level = 1
cur_word, cur_phon, cur_rest = None, "", []

def flush_prep(w, phon, rest_lines, lv):
    if not w:
        return
    pos, zh = clean_zh_text(" ".join(rest_lines), w)
    w_clean = re.sub(r"\d+$", "", w).strip().replace("’", "'")
    for part in w_clean.split("/"):
        part = part.strip()
        vars_p = []
        if "(" in part and ")" in part:
            b1 = re.sub(r"\(.*?\)", "", part).strip()
            b2 = part.replace("(", "").replace(")", "").strip()
            if b1:
                vars_p.append(b1)
            if b2 and b2 != b1:
                vars_p.append(b2)
        else:
            if part:
                vars_p.append(part)
        for vp in vars_p:
            k = vp.lower()
            if not re.match(r"^[a-z][a-z0-9\-\'\. ]*$", k):
                continue
            if k == "according to":
                continue  # handled in PHRASE_DICT
            if k not in prep_entries:
                prep_entries[k] = {
                    "word": vp,
                    "phonetic": phon,
                    "pos": pos or "n.",
                    "zh_parts": [zh] if (zh and re.search(r"[\u4e00-\u9fff]", zh)) else [],
                    "level_old": lv,
                }
            else:
                if zh and re.search(r"[\u4e00-\u9fff]", zh) and zh not in prep_entries[k]["zh_parts"]:
                    prep_entries[k]["zh_parts"].append(zh)
                if not prep_entries[k]["phonetic"] and phon:
                    prep_entries[k]["phonetic"] = phon

for raw_line in prep_norm.splitlines():
    line = raw_line.strip()
    if not line:
        continue
    m_lv = re.search(r"LEVEL\s*([1-6])", line, re.I)
    if m_lv and ("字彙表" in line or "words" in line):
        flush_prep(cur_word, cur_phon, cur_rest, cur_old_level)
        cur_word, cur_phon, cur_rest = None, "", []
        cur_old_level = int(m_lv.group(1))
        continue
    if "恭喜背完" in line:
        continue
    m_ent = re.match(r"^([A-Za-z][A-Za-z0-9\-\'\(\)/\. ]*?)(\[[^\]]+\])\s*(.*)$", line)
    if m_ent and is_phonetic_bracket(m_ent.group(2)):
        hw_cand = m_ent.group(1).strip()
        if " " in hw_cand and hw_cand.lower() not in ("according to", "a.m.", "p.m."):
            hw_cand = hw_cand.split()[-1]
        flush_prep(cur_word, cur_phon, cur_rest, cur_old_level)
        cur_word = hw_cand
        cur_phon = m_ent.group(2)
        cur_rest = [m_ent.group(3)] if m_ent.group(3) else []
    else:
        if cur_word:
            cur_rest.append(line)

flush_prep(cur_word, cur_phon, cur_rest, cur_old_level)

# Merge into unified master dictionary
master_vocab = {}
supplement_audit_rows = []
still_missing = []

for k, v in sorted(ceec_entries.items()):
    pe = prep_entries.get(k)
    if not pe and "-" in k:
        pe = prep_entries.get(k.replace("-", ""))
    zh = "；".join(pe["zh_parts"]).strip() if (pe and pe["zh_parts"]) else ""
    phonetic = pe["phonetic"] if pe else ""
    source = "99+108官方對照字表"
    if not zh:
        zh = SUPPLEMENT_108_ZH.get(k) or SUPPLEMENT_108_ZH.get(v["word"]) or ""
        source = "108新課綱標準釋義補充"
        if zh:
            supplement_audit_rows.append([v["word"], v["pos"], f"Level {v['level']}", zh])
    if not zh:
        still_missing.append(k)
    master_vocab[k] = {
        "key": k,
        "text": v["word"],
        "type": "word",
        "pos": v["pos"],
        "zh": zh,
        "phonetic": phonetic,
        "level": v["level"],
        "in_108": True,
        "in_old": bool(pe),
        "zh_source": source,
    }

# Add old-curriculum-only words (that appeared in 99 curriculum 7000 list, for 83~110 GSAT coverage!)
for k, pe in sorted(prep_entries.items()):
    if k in master_vocab or " " in k:
        continue
    zh = "；".join(pe["zh_parts"]).strip()
    if not zh:
        zh = SUPPLEMENT_108_ZH.get(k, "")
    if not zh:
        continue
    master_vocab[k] = {
        "key": k,
        "text": pe["word"],
        "type": "word",
        "pos": pe["pos"] or "n.",
        "zh": zh,
        "phonetic": pe["phonetic"],
        "level": pe["level_old"],
        "in_108": False,
        "in_old": True,
        "zh_source": "舊課綱大考中心7000單字表",
    }

print(f"Master words built: {len(master_vocab)} (108課綱: {sum(1 for x in master_vocab.values() if x['in_108'])}, 舊課綱擴充: {sum(1 for x in master_vocab.values() if not x['in_108'])})")
print(f"Still missing Chinese in 108 list: {len(still_missing)} -> {still_missing}")
print(f"Phrases in seed dictionary: {len(PHRASE_DICT)}")

# Save master_vocab_seed.json and 108新課綱補充單字校對清單.csv
with open(os.path.join(DATA_DIR, "master_vocab_seed.json"), "w", encoding="utf-8") as f:
    json.dump(master_vocab, f, ensure_ascii=False, indent=2)

with open(os.path.join(DATA_DIR, "108新課綱補充單字校對清單.csv"), "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["英文單字", "官方詞性", "108課綱級別", "台灣教材標準中文意思"])
    w.writerows(supplement_audit_rows)

print("Saved master_vocab_seed.json and 108新課綱補充單字校對清單.csv!")
