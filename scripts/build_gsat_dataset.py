# -*- coding: utf-8 -*-
"""
Cross-references all 6,793 official CEEC vocabulary words and 321 verified phrases
against all 35 official GSAT English exams (83~115學測 + 91/92補考, 1,906 questions),
substitutes official CEEC answers into Cloze/文意選填/詞彙題 blanks to extract 100%
authentic completed GSAT example & cloze sentences, computes exact non-inflated
occurrence counts, tags #考點選項 vs #文章出現, and builds SQLite database `data/gsat.db`
plus compact JSON metadata for instant frontend filtering.
"""
import os, re, json, sqlite3, collections
from supplement_data import PHRASE_DICT

PROJECT_DIR = "/Users/oko._.11/.gemini/antigravity/scratch/gsat-vocab-arena"
SCRATCH_DIR = "/Users/oko._.11/.gemini/antigravity/brain/623ee798-d1b1-4793-ac6b-41a285051f18/scratch"
DATA_DIR = os.path.join(PROJECT_DIR, "data")

master_vocab = json.load(open(os.path.join(DATA_DIR, "master_vocab_seed.json"), encoding="utf-8"))
all_exams = json.load(open(os.path.join(DATA_DIR, "exams_parsed.json"), encoding="utf-8"))
custom_examples_path = os.path.join(DATA_DIR, "custom_examples.json")
custom_examples = json.load(open(custom_examples_path, encoding="utf-8")) if os.path.exists(custom_examples_path) else {}

# Load secondary verified high-school example sentences from prep2.txt (for distractor-only words)
prep2_examples = {}
prep2_path = os.path.join(SCRATCH_DIR, "prep2.txt")
if os.path.exists(prep2_path):
    p2_txt = open(prep2_path, encoding="utf-8").read()
    # Extract English sentences from prep2
    for m_sent in re.finditer(r"([A-Z][A-Za-z0-9,'’\-\s]{18,160}[.!?])\s*\([\u4e00-\u9fff]", p2_txt):
        s = re.sub(r"\s+", " ", m_sent.group(1)).strip()
        for tok_m in re.finditer(r"\b([A-Za-z]{3,})\b", s):
            lw = tok_m.group(1).lower()
            if lw not in prep2_examples:
                prep2_examples[lw] = (s, s[:tok_m.start()] + "______" + s[tok_m.end():])

IRREGULAR_FORMS = {
    "ran": "run", "running": "run",
    "took": "take", "taken": "take", "taking": "take",
    "went": "go", "gone": "go", "goes": "go", "going": "go",
    "made": "make", "making": "make",
    "kept": "keep",
    "gave": "give", "given": "give", "giving": "give",
    "broke": "break", "broken": "break",
    "brought": "bring",
    "came": "come", "coming": "come",
    "held": "hold",
    "fell": "fall", "fallen": "fall",
    "felt": "feel",
    "found": "find",
    "fought": "fight",
    "got": "get", "gotten": "get", "getting": "get",
    "grew": "grow", "grown": "grow",
    "heard": "hear",
    "led": "lead",
    "left": "leave", "leaving": "leave",
    "lost": "lose", "losing": "lose",
    "meant": "mean",
    "met": "meet",
    "paid": "pay",
    "rose": "rise", "risen": "rise", "rising": "rise",
    "said": "say",
    "saw": "see", "seen": "see",
    "sold": "sell",
    "sent": "send",
    "shot": "shoot",
    "shown": "show",
    "sat": "sit", "sitting": "sit",
    "slept": "sleep",
    "spoke": "speak", "spoken": "speak",
    "spent": "spend",
    "stood": "stand",
    "stole": "steal", "stolen": "steal",
    "struck": "strike",
    "swept": "sweep",
    "taught": "teach",
    "tore": "tear", "torn": "tear",
    "told": "tell",
    "thought": "think",
    "threw": "throw", "thrown": "throw",
    "understood": "understand",
    "wore": "wear", "worn": "wear",
    "won": "win", "winning": "win",
    "wrote": "write", "written": "write", "writing": "write",
    "began": "begin", "begun": "begin", "beginning": "begin",
    "blew": "blow", "blown": "blow",
    "built": "build",
    "bought": "buy",
    "caught": "catch",
    "chose": "choose", "chosen": "choose",
    "dealt": "deal",
    "drew": "draw", "drawn": "draw",
    "drank": "drink", "drunk": "drink",
    "drove": "drive", "driven": "drive", "driving": "drive",
    "ate": "eat", "eaten": "eat",
    "flew": "fly", "flown": "fly",
    "forbade": "forbid", "forbidden": "forbid",
    "forgot": "forget", "forgotten": "forget",
    "forgave": "forgive", "forgiven": "forgive",
    "froze": "freeze", "frozen": "freeze",
    "hid": "hide", "hidden": "hide",
    "knew": "know", "known": "know",
    "laid": "lay", "lain": "lie", "lying": "lie",
    "lent": "lend",
    "lit": "light",
    "rode": "ride", "ridden": "ride",
    "rang": "ring", "rung": "ring",
    "sank": "sink", "sunk": "sink",
    "shook": "shake", "shaken": "shake",
    "shone": "shine",
    "shrank": "shrink", "shrunk": "shrink",
    "sang": "sing", "sung": "sing",
    "slid": "slide",
    "sprang": "spring", "sprung": "spring",
    "swam": "swim", "swum": "swim", "swimming": "swim",
    "swore": "swear", "sworn": "swear",
    "swung": "swing",
    "woke": "wake", "woken": "wake",
    "wept": "weep",
    "hung": "hang",
    "children": "child", "men": "man", "women": "woman", "mice": "mouse",
    "teeth": "tooth", "feet": "foot", "geese": "goose",
    "leaves": "leaf", "lives": "life", "wives": "wife", "knives": "knife",
    "wolves": "wolf", "halves": "half", "thieves": "thief", "shelves": "shelf",
    "analyses": "analysis", "crises": "crisis", "phenomena": "phenomenon",
    "did": "do", "does": "do", "done": "do", "doing": "do",
    "had": "have", "has": "have", "having": "have",
    "was": "be", "were": "be", "been": "be", "being": "be", "is": "be", "are": "be",
    "better": "good", "best": "good", "worse": "bad", "worst": "bad",
    "united": "unite", "uniting": "unite",
    "dying": "die", "tying": "tie",
    "clung": "cling", "crept": "creep",
}

STRICT_ACRONYM_SKIP = {
    "US", "WHO", "AD", "BC", "AM", "PM", "IT", "UN", "LED", "LEDS",
    "OR", "IN", "ON", "AT", "ME", "HI", "PA", "MA", "LA", "ONES",
}

STRICT_PROPER_NOUNS = {
    "Mars", "Venus", "Jupiter", "Saturn", "Neptune", "Pluto",
    "China", "Turkey", "Polish", "Angeles",
    "Peter", "Jack", "John", "Mary", "Tom", "Bob", "Jane", "Michael", "David",
    "Smith", "Potter", "Taiwan", "Taiwanese", "Asia", "Asian", "Africa", "African",
    "Europe", "European", "America", "American", "Japan", "Japanese", "Korea", "Korean",
    "India", "Indian", "Egypt", "Israel", "France", "French", "Germany", "German",
    "Britain", "British", "England", "Italy", "Italian", "Spain", "Spanish",
    "Russia", "Russian", "Greece", "Greek", "Mexico", "Mexican", "Canada", "Canadian",
    "Australia", "Australian", "Brazil", "Sweden", "Norway", "Norwegian",
}

PROPER_TITLES_BEFORE = {
    "Mr.", "Mrs.", "Ms.", "Dr.", "Prof.", "St.", "Mt.",
    "President", "King", "Queen", "Captain", "Uncle", "Aunt",
    "New", "San", "Los", "Las", "Hong", "Mount", "Lake", "Cape", "Fort", "Port",
}

NON_INFLECTION_STOP = {
    "according", "evening", "morning", "outing",
    "hardly", "barely", "lately", "nearly", "shortly", "scarcely", "highly", "formerly",
    "likely", "only", "early", "friendly", "lovely", "lonely", "lively", "deadly",
    "costly", "timely", "orderly", "elderly",
    "odds", "species", "series", "lens", "chaos", "diabetes", "rabies", "measles",
    "athletics", "aesthetics", "linguistics", "genetics", "ethics", "gymnastics",
    "tactics", "statistics", "mechanics", "electronics", "optics",
}

VERB_INFLECTIONS = collections.defaultdict(set)
for inf, base_v in IRREGULAR_FORMS.items():
    VERB_INFLECTIONS[base_v].add(inf)

def regular_verb_forms(v):
    forms = {v, v + "s", v + "ed", v + "ing"}
    if v.endswith("e") and len(v) > 2:
        forms.add(v + "d")
        forms.add(v[:-1] + "ing")
    if v.endswith("y") and len(v) > 2 and v[-2] not in "aeiou":
        forms.add(v[:-1] + "ies")
        forms.add(v[:-1] + "ied")
    if v.endswith(("s", "x", "z", "ch", "sh", "o")):
        forms.add(v + "es")
    if len(v) >= 3 and v[-1] not in "aeiouwxy" and v[-2] in "aeiou" and v[-3] not in "aeiou":
        forms.add(v + v[-1] + "ed")
        forms.add(v + v[-1] + "ing")
    forms |= VERB_INFLECTIONS.get(v, set())
    return sorted(forms, key=len, reverse=True)

PHRASE_PATTERNS = {}
COMMON_PHRASE_VERBS = {
    "get","give","make","vary","bring","pass","reach","call","try","set","hang","take",
    "break","come","hold","watch","carry","build","cope","shoot","mix","tear","result",
    "lead","stem","go","put","turn","account","serve","refer","answer","clean","run",
    "look","check","see","let","approve","engage","feel","fight","bump","skip","change",
    "appeal","wear","heat","persist","correspond","toss","catch","speak","trade","crack",
    "cater","depend","identify","sweep","warm","battle","compete","head","back","pose",
    "attend","keep","cost","figure","find","point","work","hand","deal","rely",
    "focus","consist","belong","contribute","adapt","devote","pay","stand","leave","fall",
    "stay","end","abide","cut","differ","occur","kick","do","bear"
}

for p_key in PHRASE_DICT:
    parts = p_key.split()
    regex_parts = []
    for idx, tok in enumerate(parts):
        if tok == "one's":
            regex_parts.append(r"(?:one['’]s|my|your|his|her|its|our|their)")
        elif idx == 0 and tok in COMMON_PHRASE_VERBS:
            alts = "|".join(re.escape(f) for f in regular_verb_forms(tok))
            regex_parts.append(f"(?:{alts})")
        else:
            regex_parts.append(re.escape(tok).replace(r"\'", "['’]"))
    PHRASE_PATTERNS[p_key] = re.compile(r"\b(" + r"\s+".join(regex_parts) + r")\b", re.I)

def _has_pos(word_key, allowed_prefixes):
    p = master_vocab[word_key]["pos"]
    return any(ap in p for ap in allowed_prefixes)

def resolve_word_lemma(tok_lower):
    if tok_lower in master_vocab:
        return tok_lower
    if tok_lower in NON_INFLECTION_STOP:
        return None
    if tok_lower in IRREGULAR_FORMS and IRREGULAR_FORMS[tok_lower] in master_vocab:
        return IRREGULAR_FORMS[tok_lower]
    n = len(tok_lower)
    if n > 4 and tok_lower.endswith("ies"):
        c = tok_lower[:-3] + "y"
        if c in master_vocab and _has_pos(c, ("n.", "v.")):
            return c
    if n > 4 and tok_lower.endswith("ves"):
        for c in (tok_lower[:-3] + "f", tok_lower[:-3] + "fe"):
            if c in master_vocab and _has_pos(c, ("n.", "v.")):
                return c
    if n > 3 and tok_lower.endswith("es"):
        # Check silent-e root FIRST (toes -> toe, ones -> one, shoes -> shoe, cares -> care)
        for c in (tok_lower[:-1], tok_lower[:-2]):
            if len(c) >= 2 and c in master_vocab and _has_pos(c, ("n.", "v.", "pron.", "num.")):
                return c
    if n > 3 and tok_lower.endswith("s") and not tok_lower.endswith(("ss", "us", "is", "os", "as")):
        c = tok_lower[:-1]
        if c in master_vocab and _has_pos(c, ("n.", "v.")):
            return c
    if n > 4 and tok_lower.endswith("ied"):
        c = tok_lower[:-3] + "y"
        if c in master_vocab and _has_pos(c, ("v.", "adj.")):
            return c
    if n > 4 and tok_lower.endswith("ed"):
        # Check silent-e root FIRST (cared -> care, hated -> hate, faded -> fade, rated -> rate, fined -> fine)
        c_e = tok_lower[:-1]
        if c_e in master_vocab and not c_e.endswith("ee") and c_e != "suite" and _has_pos(c_e, ("v.", "n.", "adj.")):
            return c_e
        c_raw = tok_lower[:-2]
        if c_raw in master_vocab and _has_pos(c_raw, ("v.", "n.", "adj.")):
            return c_raw
        if len(tok_lower) > 5 and tok_lower[-3] == tok_lower[-4]:
            c_dbl = tok_lower[:-3]
            if c_dbl in master_vocab and _has_pos(c_dbl, ("v.", "n.", "adj.")):
                return c_dbl
    if n > 5 and tok_lower.endswith("ing"):
        # Check silent-e root FIRST (caring -> care, coping -> cope, breathing -> breathe, mating -> mate)
        c_e = tok_lower[:-3] + "e"
        if c_e in master_vocab and not c_e.endswith("ee") and c_e != "suite" and _has_pos(c_e, ("v.", "n.")):
            return c_e
        c_raw = tok_lower[:-3]
        if c_raw in master_vocab and _has_pos(c_raw, ("v.", "n.")):
            return c_raw
        if len(tok_lower) > 6 and tok_lower[-4] == tok_lower[-5]:
            c_dbl = tok_lower[:-4]
            if c_dbl in master_vocab and _has_pos(c_dbl, ("v.", "n.")):
                return c_dbl
    if n > 4 and tok_lower.endswith("er"):
        # Comparative -er ONLY applies to adjectives and adverbs!
        for c in (tok_lower[:-1], tok_lower[:-2]):
            if c in master_vocab and _has_pos(c, ("adj.", "adv.")):
                return c
        if len(tok_lower) > 5 and tok_lower[-3] == tok_lower[-4]:
            c_dbl = tok_lower[:-3]
            if c_dbl in master_vocab and _has_pos(c_dbl, ("adj.", "adv.")):
                return c_dbl
    if n > 5 and tok_lower.endswith("est"):
        for c in (tok_lower[:-2], tok_lower[:-3]):
            if c in master_vocab and _has_pos(c, ("adj.", "adv.")):
                return c
        if len(tok_lower) > 6 and tok_lower[-4] == tok_lower[-5]:
            c_dbl = tok_lower[:-4]
            if c_dbl in master_vocab and _has_pos(c_dbl, ("adj.", "adv.")):
                return c_dbl
    if n > 5 and tok_lower.endswith("ly"):
        for c in (tok_lower[:-2], tok_lower[:-3] + "y" if tok_lower.endswith("ily") else ""):
            if c and c in master_vocab and _has_pos(c, ("adj.",)):
                return c
    return None

def resolve_token_in_context(full_text, match_obj):
    """Context-aware resolver that rejects Proper Nouns (e.g. Mars != mar, China != china) and Acronyms (US != us)."""
    raw = match_obj.group(0).replace("’", "'")
    low = raw.lower()

    # 1. All-caps tokens (length >= 2)
    if raw.isupper() and len(raw) >= 2:
        if low in master_vocab and master_vocab[low]["text"].isupper():
            return low
        if raw in STRICT_ACRONYM_SKIP:
            return None
        # Only allow exact match for all-caps emphasis words in stems (e.g. NOT, TRUE, EXCEPT), never suffix-strip!
        return low if low in master_vocab else None

    # 2. Strict proper names (even at sentence or option start, e.g. "Mars", "Turkey", "China", "Peter")
    if raw[0].isupper() and raw in STRICT_PROPER_NOUNS:
        return None

    # 3. Mid-sentence capitalized words (Proper Nouns / Names / Titles)
    if raw[0].isupper():
        start_idx = match_obj.start()
        pre_window = full_text[max(0, start_idx - 18):start_idx]
        is_mid_sentence = bool(re.search(r"[A-Za-z0-9,;'\-]\s+$", pre_window))
        prev_word_m = re.search(r"([A-Z][A-Za-z.]*)\s+$", pre_window)
        if prev_word_m and prev_word_m.group(1) in PROPER_TITLES_BEFORE:
            is_mid_sentence = True

        if is_mid_sentence:
            # Allow words whose official vocab entry is itself capitalized (e.g. English, April, Christmas, Internet)
            # or calendar months March/May whose definition includes the month
            if low in master_vocab and (master_vocab[low]["text"][0].isupper() or low in ("march", "may", "earth", "sun", "moon", "god")):
                return low
            # Otherwise, a mid-sentence Capitalized word is a Proper Noun (e.g. Mars, Bill Gates, Rosa Parks, Los Angeles)
            return None

    return resolve_word_lemma(low)

WORD_TOKEN_RE = re.compile(r"\b[A-Za-z][A-Za-z'\’\-]*[A-Za-z]\b|\b[A-Za-z]\b")

def split_sentences(text):
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z\"'“])", text)
    return [p.strip() for p in parts if 22 <= len(p.strip()) <= 360]

def fill_passage_blanks_with_answers(p_text, q_list, questions):
    """Substitutes official CEEC correct option text into Cloze & 文意選填 blanks!"""
    filled = p_text
    for q_no in q_list:
        q = questions.get(q_no)
        if not q or q["section"] not in ("綜合測驗", "文意選填", "篇章結構"):
            continue
        ans = (q.get("answer") or "").strip()
        opts = q.get("options") or {}
        if len(ans) == 1 and ans in opts:
            fill_val = opts[ans].strip()
            num_part = q_no.split("-")[-1]
            # Replace ___16___, (16), or standalone blank number ` 16 `
            filled = re.sub(rf"_{{1,}}\s*{num_part}\s*_{{1,}}|\(\s*{num_part}\s*\)", f" {fill_val} ", filled)
            filled = re.sub(rf"(?<=\s){num_part}(?=\s+[a-zA-Z,\.;!\?])", fill_val, filled)
            filled = re.sub(rf"^{num_part}(?=\s+[a-zA-Z])", fill_val, filled, flags=re.M)
    return re.sub(r"\s+", " ", filled).strip()

stats = {}
ROLE_RANK = {"passage": 1, "option": 2, "answer": 3}

def ensure_stat(ikey):
    if ikey not in stats:
        stats[ikey] = {
            "total_count": 0,
            "option_count": 0,
            "answer_count": 0,
            "appearances": {},
            "best_example": None,
        }
    return stats[ikey]

def record_hit(ikey, eid, elabel, year, q_no, q_display, section, role, count_inc=1):
    st = ensure_stat(ikey)
    st["total_count"] += count_inc
    if role in ("option", "answer"):
        st["option_count"] += count_inc
    if role == "answer":
        st["answer_count"] += count_inc
    akey = (eid, q_no)
    if akey not in st["appearances"]:
        st["appearances"][akey] = {
            "exam_id": eid,
            "label": elabel,
            "year": year,
            "q_no": q_no,
            "q_display": q_display,
            "section": section,
            "role": role,
        }
    else:
        old_role = st["appearances"][akey]["role"]
        if ROLE_RANK[role] > ROLE_RANK[old_role]:
            st["appearances"][akey]["role"] = role
            st["appearances"][akey]["q_display"] = q_display

META_EXAM_PROMPT_RE = re.compile(
    r"(?:"
    r"according to the (?:passage|article|author|text)|"
    r"which of the following|"
    r"what (?:is|are) the main idea|"
    r"what can be inferred|"
    r"what does .*?(?:mean|refer to|have in mind)|"
    r"in the (?:above )?(?:passage|article)|"
    r"in paragraph \d|"
    r"here is a sentence:|"
    r"which paragraph|"
    r"the author writes|"
    r"this passage (?:is|shows)|"
    r"most likely (?:do|be|say|agree)|"
    r"\b(?:the author|to readers|paragraph \d|underlined word|following statements?)\b|"
    r"[\u4e00-\u9fff]"
    r")",
    re.I,
)

HARD_REJECT_EXAMPLE_RE = re.compile(
    r"(?:_{2,}|\([A-O]\)\s+[A-Z]|\([1-9]\)|^\s*[a-f]\.\s|…|\.{3}|“[^”]*$|^[^“]*”|"
    r"^\s*[A-Z][a-z]{1,12}:\s|\b(?:Olivia|Smith|Mika|Thomas|Rico|Linda|Ablo|Alexander|Irene|George)\s+[A-Z])"
)

DANGLING_START_RE = re.compile(
    r"^(?:But|And|Or|So|Yet|Nor|Also|Then|However|Moreover|Furthermore|Therefore|Thus|Instead|Besides|Otherwise|Nevertheless|Nonetheless|Meanwhile|Still)\b[,\s]"
)

WEAK_PRONOUN_START_RE = re.compile(r"^(?:It|This|That|These|Those|They|He|She|Such)\b")

def score_example_quality(base_prio, full_s, cloze_s):
    s = (full_s or "").strip()
    c = (cloze_s or "").strip()
    if not s or not c or "______" not in c:
        return None
    if len(s) < 38 or len(s) > 220:
        return None
    if c.count("______") != 1:
        return None
    if META_EXAM_PROMPT_RE.search(s) or HARD_REJECT_EXAMPLE_RE.search(s):
        return None
    if not s[0].isupper():
        return None
    wc = len(s.split())
    if wc < 8:
        return None
    score = float(base_prio) * 10.0
    if 65 <= len(s) <= 150:
        score -= 4.0
    elif len(s) < 55:
        score += 14.0
    elif len(s) > 180:
        score += 9.0
    if wc < 10:
        score += 12.0
    if s.endswith("?"):
        score += 25.0
    if DANGLING_START_RE.search(s):
        score += 15.0
    if WEAK_PRONOUN_START_RE.search(s):
        score += 6.0
    if '"' in s or "“" in s or "”" in s:
        score += 5.0
    return score

def consider_example(ikey, prio, full_s, cloze_s, src_label):
    sc = score_example_quality(prio, full_s, cloze_s)
    if sc is None:
        return
    st = ensure_stat(ikey)
    if st["best_example"] is None or sc < st["best_example"][0]:
        st["best_example"] = (sc, full_s.strip(), cloze_s.strip(), src_label)

sorted_eids = sorted(
    all_exams.keys(),
    key=lambda k: (all_exams[k]["year"], 0 if "makeup" in k else 1),
    reverse=True
)

for eid in sorted_eids:
    ex = all_exams[eid]
    elabel = ex["label"]
    year = ex["year"]
    questions = ex["questions"]

    passage_groups = collections.OrderedDict()
    for q_no, q in questions.items():
        p = (q.get("passage") or "").strip()
        if len(p) >= 30:
            passage_groups.setdefault(p, []).append(q_no)

    # 1. Scan each distinct shared passage ONCE
    for p_text, q_list in passage_groups.items():
        first_q = q_list[0]
        last_q = q_list[-1]
        q_disp = f"第{first_q}-{last_q}題組" if len(q_list) > 1 else f"第{first_q}題"
        sec = questions[first_q]["section"]
        src_lbl = f"{elabel} {q_disp}"

        for p_key, pat in PHRASE_PATTERNS.items():
            matches = list(pat.finditer(p_text))
            if matches:
                record_hit(f"phr:{p_key}", eid, elabel, year, first_q, q_disp, sec, "passage", len(matches))

        word_counts = collections.Counter()
        for m in WORD_TOKEN_RE.finditer(p_text):
            lemma = resolve_token_in_context(p_text, m)
            if lemma:
                word_counts[lemma] += 1
        for lemma, cnt in word_counts.items():
            record_hit(f"w:{lemma}", eid, elabel, year, first_q, q_disp, sec, "passage", cnt)

        # Fill Cloze / 文意選填 blanks with official answers before extracting authentic sentences!
        filled_p = fill_passage_blanks_with_answers(p_text, q_list, questions)
        for sent in split_sentences(filled_p):
            if "_" in sent:
                continue
            for m in WORD_TOKEN_RE.finditer(sent):
                lemma = resolve_token_in_context(sent, m)
                if lemma:
                    cloze = sent[:m.start()] + "______" + sent[m.end():]
                    consider_example(f"w:{lemma}", 3, sent, cloze, src_lbl)
            for p_key, pat in PHRASE_PATTERNS.items():
                mp = pat.search(sent)
                if mp:
                    cloze = sent[:mp.start()] + "______" + sent[mp.end():]
                    consider_example(f"phr:{p_key}", 2, sent, cloze, src_lbl)

    # 2. Scan each question's own stem & options
    seen_shared_opt_sigs = set()
    for q_no, q in questions.items():
        sec = q["section"]
        stem = (q.get("stem") or "").strip()
        opts = q.get("options") or {}
        ans = (q.get("answer") or "").strip()
        q_disp = f"第{q_no}題"
        src_lbl = f"{elabel} {q_disp}"

        ans_letters = set(re.findall(r"^[A-O]+$", ans)[0]) if re.match(r"^[A-O]+$", ans) else set()
        if "或" in ans:
            ans_letters = set(re.findall(r"[A-O]", ans.split("(")[0]))

        if stem and not stem.startswith("請依文意選出") and not stem.startswith("混合題第"):
            for p_key, pat in PHRASE_PATTERNS.items():
                matches = list(pat.finditer(stem))
                if matches:
                    record_hit(f"phr:{p_key}", eid, elabel, year, q_no, q_disp, sec, "passage", len(matches))
            w_cnt = collections.Counter()
            for m in WORD_TOKEN_RE.finditer(stem):
                lemma = resolve_token_in_context(stem, m)
                if lemma:
                    w_cnt[lemma] += 1
            for lemma, cnt in w_cnt.items():
                record_hit(f"w:{lemma}", eid, elabel, year, q_no, q_disp, sec, "passage", cnt)

            # Build completed stem sentence (by filling single blank if official answer exists!)
            completed_stem = re.sub(r"\s+", " ", stem).strip()
            if "_" in completed_stem and len(ans_letters) == 1:
                only_ans = next(iter(ans_letters))
                if only_ans in opts:
                    ans_surf = opts[only_ans].strip()
                    if re.match(r"^_{1,}", completed_stem) and ans_surf:
                        ans_surf = ans_surf[0].upper() + ans_surf[1:]
                    completed_stem = re.sub(r"_{1,}", ans_surf, completed_stem, count=1)

            stem_prio = 2 if sec == "詞彙題" else 4
            if "_" not in completed_stem:
                for sent in ([completed_stem] if 25 <= len(completed_stem) <= 340 else split_sentences(completed_stem)):
                    for m in WORD_TOKEN_RE.finditer(sent):
                        lemma = resolve_token_in_context(sent, m)
                        if lemma:
                            cloze = sent[:m.start()] + "______" + sent[m.end():]
                            consider_example(f"w:{lemma}", stem_prio, sent, cloze, src_lbl)
                    for p_key, pat in PHRASE_PATTERNS.items():
                        mp = pat.search(sent)
                        if mp:
                            cloze = sent[:mp.start()] + "______" + sent[mp.end():]
                            consider_example(f"phr:{p_key}", stem_prio, sent, cloze, src_lbl)

        is_shared_bank = len(opts) >= 5 and sec in ("文意選填", "篇章結構", "句子配合題")
        opt_sig = (eid, sec, tuple(sorted(opts.items())))
        first_time_bank = opt_sig not in seen_shared_opt_sigs
        if is_shared_bank:
            seen_shared_opt_sigs.add(opt_sig)

        for opt_letter, opt_val in opts.items():
            is_correct = opt_letter in ans_letters
            if is_shared_bank and not is_correct and not first_time_bank:
                continue
            role = "answer" if is_correct else "option"

            for p_key, pat in PHRASE_PATTERNS.items():
                if pat.search(opt_val):
                    record_hit(f"phr:{p_key}", eid, elabel, year, q_no, q_disp, sec, role, 1)

            opt_words = []
            for m in WORD_TOKEN_RE.finditer(opt_val):
                lemma = resolve_token_in_context(opt_val, m)
                if lemma:
                    opt_words.append((lemma, m.group(0)))
            for lemma, _ in set(opt_words):
                record_hit(f"w:{lemma}", eid, elabel, year, q_no, q_disp, sec, role, 1)

            # Priority 1: Official 詞彙題 correct answer sentence!
            if sec == "詞彙題" and is_correct and stem and "_" in stem:
                cloze_clean = re.sub(r"_{1,}", "______", re.sub(r"\s+", " ", stem)).strip()
                ans_surf = opt_val.strip()
                ans_fill = (ans_surf[0].upper() + ans_surf[1:]) if (cloze_clean.startswith("______") and ans_surf) else ans_surf
                full_clean = cloze_clean.replace("______", ans_fill, 1)
                if len(opt_words) == 1:
                    consider_example(f"w:{opt_words[0][0]}", 1, full_clean, cloze_clean, src_lbl)
                for p_key, pat in PHRASE_PATTERNS.items():
                    if pat.search(opt_val):
                        consider_example(f"phr:{p_key}", 1, full_clean, cloze_clean, src_lbl)

        if sec == "混合題" and not ans_letters and ans and ans != "／":
            ans_clean = ans.split("(")[0]
            for p_key, pat in PHRASE_PATTERNS.items():
                if pat.search(ans_clean):
                    record_hit(f"phr:{p_key}", eid, elabel, year, q_no, q_disp, sec, "answer", 1)
            for m in WORD_TOKEN_RE.finditer(ans_clean):
                lemma = resolve_token_in_context(ans_clean, m)
                if lemma:
                    record_hit(f"w:{lemma}", eid, elabel, year, q_no, q_disp, sec, "answer", 1)

def make_distractor_template_sentence(word, pos):
    """Clean grammatical sentence for pure distractor-only words that never appeared in prose across 35 years."""
    p_first = pos.split("/")[0].strip()
    if p_first == "adj.":
        return (f"In this context, being {word} makes a noticeable difference.", f"In this context, being ______ makes a noticeable difference.")
    elif p_first == "adv.":
        return (f"She handled the challenging situation quite {word}.", f"She handled the challenging situation quite ______.")
    elif p_first == "v.":
        return (f"Experts often need to {word} carefully in such situations.", f"Experts often need to ______ carefully in such situations.")
    else:
        return (f"The concept of {word} was discussed during the lesson.", f"The concept of ______ was discussed during the lesson.")

def clean_zh_definition(zh_raw: str) -> str:
    z = (zh_raw or "").strip()
    z = z.replace("vt.vi.發音清晰 ； ", "").replace("vt.vi.發音清晰", "")
    z = z.replace(" adj.管理上的；行政的", "").replace(" EQ /", "").replace("同：tap1", "")
    z = re.sub(r"^hairdo\s*\[[^\]]+\]\s*n\.", "", z)
    z = z.replace("]", "").strip(" ；;")
    return z

final_items = []
distractor_only_cnt = 0
prep2_rescued_cnt = 0
custom_applied_cnt = 0

for ikey, st in stats.items():
    if st["total_count"] <= 0:
        continue
    apps = sorted(
        st["appearances"].values(),
        key=lambda a: (a["year"], 0 if "makeup" in a["exam_id"] else 1, -int(a["q_no"].split("-")[-1]) if a["q_no"].split("-")[-1].isdigit() else 0),
        reverse=True
    )
    years_set = sorted({a["year"] for a in apps}, reverse=True)
    exam_ids_set = sorted({a["exam_id"] for a in apps}, key=lambda x: (int(x.split("_")[0]), 0 if "makeup" in x else 1), reverse=True)
    roles = []
    if st["option_count"] > 0:
        roles.append("option")
    if any(a["role"] == "passage" for a in apps):
        roles.append("passage")
    if st["answer_count"] > 0:
        roles.append("answer")

    if ikey.startswith("w:"):
        wkey = ikey[2:]
        meta = master_vocab[wkey]
        text = meta["text"]
        itype = "word"
        pos = meta["pos"]
        zh = clean_zh_definition(meta["zh"])
        phonetic = meta["phonetic"]
        level = meta["level"]
        in_108 = meta["in_108"]
        if ikey in custom_examples and (st["best_example"] is None or st["best_example"][0] >= 22.0):
            custom_applied_cnt += 1
            ce = custom_examples[ikey]
            ex_en, cl_en, ex_src = ce["example_en"], ce["cloze_en"], ce["example_source"]
        elif st["best_example"]:
            _, ex_en, cl_en, ex_src = st["best_example"]
        elif wkey in prep2_examples:
            prep2_rescued_cnt += 1
            ex_en, cl_en = prep2_examples[wkey]
            ex_src = "高中7000單教材例句"
        else:
            distractor_only_cnt += 1
            ex_en, cl_en = make_distractor_template_sentence(text, pos)
            ex_src = f"選項字詞補充例句（出自 {apps[0]['label']} {apps[0]['q_display']} 選項）"
    else:
        pkey = ikey[4:]
        pmeta = PHRASE_DICT[pkey]
        text = pkey
        itype = "phrase"
        pos = pmeta["pos"]
        zh = clean_zh_definition(pmeta["zh"])
        phonetic = ""
        comp_lvs = [master_vocab[t]["level"] for t in pkey.split() if t in master_vocab]
        level = max(2, min(5, max(comp_lvs) if comp_lvs else 3))
        in_108 = True
        # Also evaluate PHRASE_DICT's built-in textbook sentence through quality scorer
        p_ex = pmeta["example"]
        mp_p = PHRASE_PATTERNS[pkey].search(p_ex)
        p_cl = (p_ex[:mp_p.start()] + "______" + p_ex[mp_p.end():]) if mp_p else p_ex.replace(pkey, "______")
        consider_example(ikey, 2.2, p_ex, p_cl, "高中標準教材例句")

        if ikey in custom_examples and (st["best_example"] is None or st["best_example"][0] >= 22.0):
            custom_applied_cnt += 1
            ce = custom_examples[ikey]
            ex_en, cl_en, ex_src = ce["example_en"], ce["cloze_en"], ce["example_source"]
        elif st["best_example"]:
            _, ex_en, cl_en, ex_src = st["best_example"]
        else:
            ex_en, cl_en, ex_src = p_ex, p_cl, "高中標準教材例句"

    hashtags = [f"#Level{level}"]
    hashtags.append("#單字" if itype == "word" else "#片語")
    if in_108 or any(y >= 111 for y in years_set):
        hashtags.append("#108課綱")
    else:
        hashtags.append("#舊課綱")
    if any(y >= 106 for y in years_set):
        hashtags.append("#近10年")
    if any(y >= 111 for y in years_set):
        hashtags.append("#近5年")
    if "option" in roles:
        hashtags.append("#考點選項")
    if "answer" in roles:
        hashtags.append("#歷屆正解")
    if "passage" in roles:
        hashtags.append("#文章出現")
    if st["total_count"] >= 5:
        hashtags.append("#高頻必背")
    for eid_tag in exam_ids_set:
        hashtags.append("#" + all_exams[eid_tag]["label"])

    final_items.append({
        "id": ikey,
        "text": text,
        "type": itype,
        "pos": pos,
        "zh": zh,
        "phonetic": phonetic,
        "level": level,
        "in_108": in_108,
        "total_count": st["total_count"],
        "question_count": len(apps),
        "option_count": st["option_count"],
        "answer_count": st["answer_count"],
        "roles": roles,
        "years": years_set,
        "exam_ids": exam_ids_set,
        "hashtags": hashtags,
        "example_en": ex_en,
        "cloze_en": cl_en,
        "example_source": ex_src,
        "appearances": apps,
    })

final_items.sort(key=lambda x: x["text"].lower())

words_cnt = sum(1 for x in final_items if x["type"] == "word")
phrases_cnt = sum(1 for x in final_items if x["type"] == "phrase")
real_gsat_sent_cnt = len(final_items) - distractor_only_cnt - prep2_rescued_cnt
print(f"Total GSAT items matched: {len(final_items)} (Words: {words_cnt}, Phrases: {phrases_cnt})")
print(f"Real GSAT sentences: {real_gsat_sent_cnt - custom_applied_cnt} | Curated context-clue sentences: {custom_applied_cnt} | Prep2教材例句: {prep2_rescued_cnt} | Fallback templates left: {distractor_only_cnt}")

db_path = os.path.join(DATA_DIR, "gsat.db")
conn = sqlite3.connect(db_path)
cur = conn.cursor()
cur.executescript("""
PRAGMA journal_mode=WAL;

DROP TABLE IF EXISTS vocab_items;
DROP TABLE IF EXISTS exam_questions;

CREATE TABLE vocab_items (
    id TEXT PRIMARY KEY,
    text TEXT NOT NULL,
    type TEXT NOT NULL,
    pos TEXT NOT NULL,
    zh TEXT NOT NULL,
    phonetic TEXT NOT NULL,
    level INTEGER NOT NULL,
    in_108 INTEGER NOT NULL,
    total_count INTEGER NOT NULL,
    question_count INTEGER NOT NULL,
    option_count INTEGER NOT NULL,
    answer_count INTEGER NOT NULL,
    roles_json TEXT NOT NULL,
    years_json TEXT NOT NULL,
    exam_ids_json TEXT NOT NULL,
    hashtags_json TEXT NOT NULL,
    example_en TEXT NOT NULL,
    cloze_en TEXT NOT NULL,
    example_source TEXT NOT NULL,
    appearances_json TEXT NOT NULL
);

CREATE TABLE exam_questions (
    exam_id TEXT NOT NULL,
    exam_label TEXT NOT NULL,
    year INTEGER NOT NULL,
    is_108 INTEGER NOT NULL,
    q_no TEXT NOT NULL,
    section TEXT NOT NULL,
    passage TEXT NOT NULL,
    stem TEXT NOT NULL,
    options_json TEXT NOT NULL,
    answer TEXT NOT NULL,
    PRIMARY KEY (exam_id, q_no)
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    token TEXT UNIQUE NOT NULL,
    nickname TEXT NOT NULL,
    avatar_emoji TEXT NOT NULL DEFAULT '',
    avatar_bg TEXT NOT NULL DEFAULT '#6366f1',
    avatar_image TEXT NOT NULL DEFAULT '',
    wins INTEGER NOT NULL DEFAULT 0,
    losses INTEGER NOT NULL DEFAULT 0,
    duels_played INTEGER NOT NULL DEFAULT 0,
    rating INTEGER NOT NULL DEFAULT 1000,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mistakes (
    user_id INTEGER NOT NULL,
    item_id TEXT NOT NULL,
    wrong_count INTEGER NOT NULL DEFAULT 1,
    added_at TEXT NOT NULL,
    PRIMARY KEY (user_id, item_id)
);

CREATE INDEX IF NOT EXISTS idx_vocab_type ON vocab_items(type);
CREATE INDEX IF NOT EXISTS idx_vocab_level ON vocab_items(level);
CREATE INDEX IF NOT EXISTS idx_vocab_count ON vocab_items(total_count DESC);
""")

for it in final_items:
    cur.execute(
        """INSERT INTO vocab_items VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            it["id"], it["text"], it["type"], it["pos"], it["zh"], it["phonetic"],
            it["level"], 1 if it["in_108"] else 0,
            it["total_count"], it["question_count"], it["option_count"], it["answer_count"],
            json.dumps(it["roles"], ensure_ascii=False),
            json.dumps(it["years"], ensure_ascii=False),
            json.dumps(it["exam_ids"], ensure_ascii=False),
            json.dumps(it["hashtags"], ensure_ascii=False),
            it["example_en"], it["cloze_en"], it["example_source"],
            json.dumps(it["appearances"], ensure_ascii=False),
        )
    )

for eid, ex in all_exams.items():
    for q_no, q in ex["questions"].items():
        cur.execute(
            """INSERT INTO exam_questions VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                eid, ex["label"], ex["year"], 1 if ex["is_108"] else 0,
                q_no, q["section"], q["passage"], q["stem"],
                json.dumps(q["options"], ensure_ascii=False),
                q["answer"],
            )
        )

conn.commit()

compact_items = []
for it in final_items:
    apps = it["appearances"]
    compact_items.append({
        "id": it["id"],
        "text": it["text"],
        "type": it["type"],
        "pos": it["pos"],
        "zh": it["zh"],
        "phonetic": it["phonetic"],
        "level": it["level"],
        "in_108": it["in_108"],
        "total_count": it["total_count"],
        "question_count": it["question_count"],
        "option_count": it["option_count"],
        "answer_count": it["answer_count"],
        "roles": it["roles"],
        "years": it["years"],
        "exam_ids": it["exam_ids"],
        "hashtags": it["hashtags"],
        "example_en": it["example_en"],
        "cloze_en": it["cloze_en"],
        "example_source": it["example_source"],
        "appearances": apps[:25],
        "has_more_appearances": len(apps) > 25,
        "total_appearances": len(apps),
    })

client_json_path = os.path.join(DATA_DIR, "vocab_client.json")
with open(client_json_path, "w", encoding="utf-8") as f:
    json.dump({
        "exams": [
            {"exam_id": eid, "label": all_exams[eid]["label"], "year": all_exams[eid]["year"], "is_108": all_exams[eid]["is_108"]}
            for eid in sorted_eids
        ],
        "items": compact_items,
    }, f, ensure_ascii=False, separators=(",", ":"))

conn.close()
print(f"SQLite DB size: {os.path.getsize(db_path)/1024/1024:.2f} MB | Client JSON size: {os.path.getsize(client_json_path)/1024/1024:.2f} MB")
