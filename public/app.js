/* ==========================================================================
   GSAT Vocab Arena Frontend Application (Emoji-Free + Uploadable Profile Photo)
   ========================================================================== */

const AVATAR_COLORS = ['#6366f1','#ef4444','#f59e0b','#10b981','#0ea5e9','#8b5cf6','#ec4899','#14b8a6','#f97316','#3b82f6'];

const state = {
  exams: [],
  items: [],
  itemMap: new Map(),

  // User & Auth
  token: localStorage.getItem('gsat_token') || '',
  user: null,
  authMode: 'quick', // quick | register | login
  draftAvatarImage: '',
  draftColor: '#6366f1',

  // Mistake Notebook (Set of item IDs)
  mistakes: new Set(JSON.parse(localStorage.getItem('gsat_mistakes') || '[]')),

  // Settings
  settings: Object.assign({
    showWordOutline: true,
    autoSpeak: false,
    voiceAccent: 'en-US',
  }, JSON.parse(localStorage.getItem('gsat_settings') || '{}')),

  // Flashcard Filter & Study Session
  fcQuizMode: localStorage.getItem('gsat_fc_quiz_mode') || 'spelling', // spelling | mcq
  fcMcqChoices: [],
  fcMcqAnswer: '',
  fcMcqPicked: '',
  fcTypes: new Set(['word', 'phrase']),
  fcTags: new Set(),
  studyingMistakes: false,
  deck: [],
  deckIndex: 0,
  cardGraded: false,
  letterHintCount: 0,
  sessionCorrect: 0,
  sessionWrong: 0,
  justAutoAddedId: null,

  // Directory Pagination
  dirFiltered: [],
  dirPage: 1,
  dirPageSize: 50,

  // Duel WebSocket State
  ws: null,
  wsConnected: false,
  duelRoom: null,
  duelMcqPicked: '',
  duelRenderedRound: -1,
  duelTags: new Set(),
  duelTimerHandle: null,
  duelClientDeadline: 0,
  rtPrompt: null,
  rtMatchDeadline: 0,
  rtWrongTimer: null,
  displayedHp: new Map(),
  hpAnimFrames: new Map(),
};

// ============================================================================
// Utilities & Avatar Rendering
// ============================================================================
function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function getInitialChar(name) {
  const s = String(name || '').trim();
  if (!s) return 'U';
  return Array.from(s)[0].toUpperCase();
}

function renderAvatarCircleHtml(avatarImage, avatarBg, nickname, sizePx = 40, fontSizeRem = 1.05) {
  const bg = escapeHtml(avatarBg || '#6366f1');
  const style = `background:${bg};width:${sizePx}px;height:${sizePx}px;font-size:${fontSizeRem}rem;`;
  if (avatarImage && String(avatarImage).startsWith('data:image/')) {
    return `<span class="avatar-circle" style="${style}"><img src="${escapeHtml(avatarImage)}" alt="頭像" /></span>`;
  }
  return `<span class="avatar-circle" style="${style}">${escapeHtml(getInitialChar(nickname))}</span>`;
}

function setAvatarElementContent(el, avatarImage, avatarBg, nickname) {
  el.style.background = avatarBg || '#6366f1';
  if (avatarImage && String(avatarImage).startsWith('data:image/')) {
    el.innerHTML = `<img src="${escapeHtml(avatarImage)}" alt="頭像" />`;
  } else {
    el.textContent = getInitialChar(nickname);
  }
}

function processAvatarImageFile(file) {
  return new Promise((resolve, reject) => {
    if (!file || !file.type.startsWith('image/')) {
      reject(new Error('請選擇有效的圖片檔案（PNG / JPG / WebP / GIF）'));
      return;
    }
    if (file.size > 12 * 1024 * 1024) {
      reject(new Error('圖片大小請勿超過 12 MB'));
      return;
    }
    const reader = new FileReader();
    reader.onerror = () => reject(new Error('讀取圖片失敗'));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error('無法解析此圖片格式'));
      img.onload = () => {
        const size = 160;
        const canvas = document.createElement('canvas');
        canvas.width = size;
        canvas.height = size;
        const ctx = canvas.getContext('2d');
        // Center-crop square
        const minSide = Math.min(img.width, img.height);
        const sx = (img.width - minSide) / 2;
        const sy = (img.height - minSide) / 2;
        ctx.drawImage(img, sx, sy, minSide, minSide, 0, 0, size, size);
        const dataUrl = canvas.toDataURL('image/jpeg', 0.86);
        resolve(dataUrl);
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(file);
  });
}

function showToast(msg) {
  const box = document.getElementById('toastContainer');
  const el = document.createElement('div');
  el.className = 'toast';
  el.textContent = msg;
  box.appendChild(el);
  setTimeout(() => el.remove(), 3200);
}

function speakText(text) {
  if (!('speechSynthesis' in window) || !text) return;
  window.speechSynthesis.cancel();
  const utter = new SpeechSynthesisUtterance(text);
  utter.lang = state.settings.voiceAccent || 'en-US';
  utter.rate = 0.92;
  window.speechSynthesis.speak(utter);
}

function normalizeSpelling(s) {
  return String(s || '')
    .trim()
    .toLowerCase()
    .replace(/[’`]/g, "'")
    .replace(/\s+/g, ' ');
}

function buildWordPattern(text, useHeadTail, extraReveals) {
  const words = String(text || '').trim().split(/\s+/);
  let budget = extraReveals;

  const formattedWords = words.map((word) => {
    const chars = Array.from(word);
    const n = chars.length;
    const revealed = new Array(n).fill(false);

    chars.forEach((ch, i) => {
      if (!/[A-Za-z]/.test(ch)) revealed[i] = true;
    });

    if (useHeadTail) {
      if (n === 2) {
        revealed[0] = true;
      } else if (n >= 3) {
        revealed[0] = true;
        revealed[n - 1] = true;
      }
    }

    for (let i = 0; i < n && budget > 0; i++) {
      if (!revealed[i]) {
        revealed[i] = true;
        budget--;
      }
    }

    return chars.map((ch, i) => (revealed[i] ? ch : '_')).join(' ');
  });

  return formattedWords.join('   ');
}

async function apiFetch(path, options = {}) {
  const headers = Object.assign({ 'Content-Type': 'application/json' }, options.headers || {});
  if (state.token) {
    headers['Authorization'] = 'Bearer ' + state.token;
  }
  const resp = await fetch(path, Object.assign({}, options, { headers }));
  const data = await resp.json();
  if (!resp.ok) {
    throw new Error(data.error || '請求失敗');
  }
  return data;
}

// ============================================================================
// Mistake Notebook Management (Feature 5 & 7)
// ============================================================================
function persistMistakesLocal() {
  localStorage.setItem('gsat_mistakes', JSON.stringify(Array.from(state.mistakes)));
  document.getElementById('mistakeCountBadge').textContent = state.mistakes.size;
}

async function addMistake(itemId, silent = false) {
  state.mistakes.add(itemId);
  persistMistakesLocal();
  if (state.token) {
    apiFetch('/api/mistakes/add', {
      method: 'POST',
      body: JSON.stringify({ item_id: itemId }),
    }).catch(() => {});
  }
  if (!silent) showToast('已加入錯題本');
  refreshCurrentBookmarkUI();
}

async function removeMistake(itemId, silent = false) {
  state.mistakes.delete(itemId);
  persistMistakesLocal();
  if (state.token) {
    apiFetch('/api/mistakes/remove', {
      method: 'POST',
      body: JSON.stringify({ item_id: itemId }),
    }).catch(() => {});
  }
  if (!silent) showToast('已從錯題本移除');
  refreshCurrentBookmarkUI();
  if (document.getElementById('panel-mistakes').classList.contains('active')) {
    renderMistakesTab();
  }
}

function refreshCurrentBookmarkUI() {
  const card = state.deck[state.deckIndex];
  const btn = document.getElementById('fcToggleMistakeBtn');
  if (card && btn) {
    const inM = state.mistakes.has(card.id);
    btn.classList.toggle('in-mistakes', inM);
    btn.textContent = inM ? '已在錯題本（點擊移除）' : '+ 加入錯題本';
  }
}

// ============================================================================
// Hashtag Filtering & Flashcard Engine (Features 1, 2, 3, 4, 5)
// ============================================================================
function filterItemsByHashtags(typesSet, selectedTags) {
  const levelTags = [];
  const yearTags = [];
  const roleAndScopeTags = [];

  selectedTags.forEach((t) => {
    if (t.startsWith('#Level')) levelTags.push(t);
    else if (/^#\d+學測/.test(t)) yearTags.push(t);
    else roleAndScopeTags.push(t);
  });

  return state.items.filter((it) => {
    if (!typesSet.has(it.type)) return false;
    const hset = it._tagSet;
    if (levelTags.length > 0 && !levelTags.some((t) => hset.has(t))) return false;
    if (yearTags.length > 0 && !yearTags.some((t) => hset.has(t))) return false;
    if (roleAndScopeTags.length > 0 && !roleAndScopeTags.every((t) => hset.has(t))) return false;
    return true;
  });
}

function initFlashcardFilters() {
  const yearWrap = document.getElementById('fcYearChips');
  const duelYearWrap = document.getElementById('duelYearChips');
  const dirYearSelect = document.getElementById('dirYearSelect');

  yearWrap.innerHTML = '';
  duelYearWrap.innerHTML = '';

  state.exams.forEach((ex) => {
    const tag = '#' + ex.label;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'chip';
    btn.dataset.tag = tag;
    btn.textContent = tag;
    btn.addEventListener('click', () => toggleFcTag(tag));
    yearWrap.appendChild(btn);

    const dbtn = document.createElement('button');
    dbtn.type = 'button';
    dbtn.className = 'chip';
    dbtn.dataset.tag = tag;
    dbtn.textContent = tag;
    dbtn.addEventListener('click', () => toggleDuelTag(tag));
    duelYearWrap.appendChild(dbtn);

    const opt = document.createElement('option');
    opt.value = 'exam:' + ex.exam_id;
    opt.textContent = ex.label;
    dirYearSelect.appendChild(opt);
  });

  document.querySelectorAll('#fcTypeChips .chip').forEach((btn) => {
    btn.addEventListener('click', () => {
      const t = btn.dataset.type;
      if (state.fcTypes.has(t) && state.fcTypes.size > 1) {
        state.fcTypes.delete(t);
      } else {
        state.fcTypes.add(t);
      }
      syncFcChipsUI();
    });
  });

  document.querySelectorAll('#fcLevelChips .chip, #fcRoleChips .chip').forEach((btn) => {
    btn.addEventListener('click', () => toggleFcTag(btn.dataset.tag));
  });

  document.querySelectorAll('#panel-flashcard .chip-preset').forEach((btn) => {
    btn.addEventListener('click', () => {
      const p = btn.dataset.preset;
      state.fcTypes = new Set(['word', 'phrase']);
      state.fcTags.clear();
      if (p === 'all') {
        ['#Level1','#Level2','#Level3','#Level4','#Level5','#Level6'].forEach((t) => state.fcTags.add(t));
        state.exams.forEach((ex) => state.fcTags.add('#' + ex.label));
      } else if (p === '108') {
        state.fcTags.add('#108課綱');
      } else if (p === 'recent10') {
        state.fcTags.add('#近10年');
      } else if (p === 'recent5') {
        state.exams.filter((e) => e.year >= 111).forEach((e) => state.fcTags.add('#' + e.label));
      } else if (p === 'tested') {
        state.fcTags.add('#考點選項');
      }
      syncFcChipsUI();
      buildDeckAndStart(true);
    });
  });

  document.getElementById('fcSelectAllLevels').addEventListener('click', () => {
    ['#Level1','#Level2','#Level3','#Level4','#Level5','#Level6'].forEach((t) => state.fcTags.add(t));
    syncFcChipsUI();
  });

  document.getElementById('fcSelectAllYears').addEventListener('click', () => {
    state.exams.forEach((ex) => state.fcTags.add('#' + ex.label));
    syncFcChipsUI();
  });

  document.getElementById('fcClearYears').addEventListener('click', () => {
    state.exams.forEach((ex) => state.fcTags.delete('#' + ex.label));
    syncFcChipsUI();
  });

  document.getElementById('toggleHashtagCollapse').addEventListener('click', () => {
    const body = document.getElementById('hashtagBody');
    const btn = document.getElementById('toggleHashtagCollapse');
    body.hidden = !body.hidden;
    btn.textContent = body.hidden ? '展開篩選' : '收合篩選';
  });

  document.getElementById('fcShuffleBtn').addEventListener('click', () => buildDeckAndStart(true));
  document.getElementById('fcApplyBtn').addEventListener('click', () => {
    state.studyingMistakes = false;
    buildDeckAndStart(true);
    showToast('已套用 Hashtag 範圍並開始背誦');
  });

  syncFcChipsUI();
}

function toggleFcTag(tag) {
  if (state.fcTags.has(tag)) state.fcTags.delete(tag);
  else state.fcTags.add(tag);
  syncFcChipsUI();
}

function syncFcChipsUI() {
  document.querySelectorAll('#fcTypeChips .chip').forEach((btn) => {
    btn.classList.toggle('active', state.fcTypes.has(btn.dataset.type));
  });
  document.querySelectorAll('#fcLevelChips .chip, #fcRoleChips .chip, #fcYearChips .chip').forEach((btn) => {
    btn.classList.toggle('active', state.fcTags.has(btn.dataset.tag));
  });
  const matched = filterItemsByHashtags(state.fcTypes, state.fcTags);
  document.getElementById('fcPoolCount').textContent = matched.length;
}

function shuffleArray(arr) {
  const copy = arr.slice();
  for (let i = copy.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy;
}

function buildDeckAndStart(shuffle = true) {
  let pool;
  const modeBadge = document.getElementById('fcModeBadge');
  const exitBtn = document.getElementById('exitMistakeStudyBtn');

  if (state.studyingMistakes) {
    pool = state.items.filter((it) => state.mistakes.has(it.id));
    modeBadge.textContent = `刷錯題本模式（共 ${pool.length} 題）`;
    exitBtn.hidden = false;
  } else {
    pool = filterItemsByHashtags(state.fcTypes, state.fcTags);
    modeBadge.textContent = `背單字卡模式（題庫 ${pool.length} 題）`;
    exitBtn.hidden = true;
  }

  state.deck = shuffle ? shuffleArray(pool) : pool.slice();
  state.deckIndex = 0;
  state.sessionCorrect = 0;
  state.sessionWrong = 0;
  updateSessionCounters();
  renderCurrentFlashcard();
}

function updateSessionCounters() {
  document.getElementById('fcCorrectCount').textContent = state.sessionCorrect;
  document.getElementById('fcWrongCount').textContent = state.sessionWrong;
}

function buildFlashcardMcqChoices(targetCard) {
  const targetZh = (targetCard.zh || '').trim();
  const targetType = targetCard.type;
  const targetPos = (targetCard.pos || '').split('/')[0].trim();
  const targetLv = targetCard.level || 3;

  const tier1 = [];
  const tier2 = [];
  const tier3 = [];
  for (let i = 0; i < state.items.length; i++) {
    const it = state.items[i];
    const z = (it.zh || '').trim();
    if (!z || z === targetZh || it.id === targetCard.id) continue;
    if (it.type === targetType) {
      const itPos = (it.pos || '').split('/')[0].trim();
      if (itPos === targetPos && Math.abs((it.level || 3) - targetLv) <= 1) tier1.push(z);
      else if (itPos === targetPos) tier2.push(z);
      else tier3.push(z);
    }
  }

  const chosen = [];
  const seen = new Set([targetZh]);
  for (const bucket of [tier1, tier2, tier3]) {
    if (chosen.length >= 3) break;
    const shuffled = shuffleArray(bucket);
    for (const z of shuffled) {
      if (!seen.has(z)) {
        seen.add(z);
        chosen.push(z);
        if (chosen.length >= 3) break;
      }
    }
  }
  if (chosen.length < 3) {
    for (const it of shuffleArray(state.items)) {
      const z = (it.zh || '').trim();
      if (z && !seen.has(z)) {
        seen.add(z);
        chosen.push(z);
        if (chosen.length >= 3) break;
      }
    }
  }

  const allFour = shuffleArray([
    { isAns: true, zh: targetZh },
    ...chosen.slice(0, 3).map((z) => ({ isAns: false, zh: z })),
  ]);
  const letters = ['A', 'B', 'C', 'D'];
  let ansKey = 'A';
  const choices = allFour.map((entry, idx) => {
    const key = letters[idx];
    if (entry.isAns) ansKey = key;
    return { key, zh: entry.zh };
  });
  return { choices, ansKey };
}

function renderCurrentFlashcard() {
  const box = document.getElementById('flashcardBox');
  const card = state.deck[state.deckIndex];
  const isMcq = state.fcQuizMode === 'mcq';

  state.cardGraded = false;
  state.letterHintCount = 0;
  state.justAutoAddedId = null;
  state.fcMcqPicked = '';

  document.querySelectorAll('#fcQuizModeSwitch .quiz-mode-btn').forEach((b) => {
    b.classList.toggle('active', b.dataset.fcquiz === state.fcQuizMode);
  });

  document.getElementById('quickOutlineWrap').hidden = isMcq;
  document.getElementById('hintLetterBtn').hidden = isMcq;
  document.getElementById('hintSentenceBtn').textContent = isMcq ? '顯示英文範例句' : '顯示範例句（挖空）';
  document.getElementById('fcForm').hidden = isMcq;
  document.getElementById('fcMcqArea').hidden = !isMcq;

  document.getElementById('fcClozeBox').hidden = true;
  document.getElementById('fcFeedback').hidden = true;
  document.getElementById('fcMistakeNotice').hidden = true;
  document.getElementById('fcMistakeMastered').hidden = true;

  const input = document.getElementById('fcInput');
  input.value = '';
  input.disabled = false;
  document.getElementById('fcSubmitBtn').textContent = '批改答案';

  const promptEl = document.getElementById('fcZh');
  const promptPhonEl = document.getElementById('fcPromptPhonetic');

  if (!card) {
    document.getElementById('fcProgressText').textContent = '0 / 0 張';
    document.getElementById('fcPos').textContent = '-';
    promptEl.classList.remove('fc-en-word-title');
    promptEl.textContent = state.studyingMistakes
      ? '錯題本目前沒有單字，點上方「返回一般題庫」繼續背單字吧！'
      : '目前篩選條件下沒有符合的單字或片語，請在左側調整 Hashtag 範圍！';
    promptPhonEl.hidden = true;
    document.getElementById('fcCardTags').innerHTML = '';
    document.getElementById('fcPatternBox').hidden = true;
    document.getElementById('fcMcqGrid').innerHTML = '';
    return;
  }

  box.hidden = false;
  document.getElementById('fcProgressText').textContent = `第 ${state.deckIndex + 1} / ${state.deck.length} 張`;
  document.getElementById('fcPos').textContent = card.pos;

  if (isMcq) {
    promptEl.classList.add('fc-en-word-title');
    promptEl.textContent = card.text;
    if (card.phonetic) {
      promptPhonEl.hidden = false;
      promptPhonEl.textContent = card.phonetic;
    } else {
      promptPhonEl.hidden = true;
    }
    const built = buildFlashcardMcqChoices(card);
    state.fcMcqChoices = built.choices;
    state.fcMcqAnswer = built.ansKey;
    document.getElementById('fcMcqGiveUpBtn').hidden = false;
    document.getElementById('fcMcqNextBtn').hidden = true;
    document.getElementById('fcMcqGrid').innerHTML = built.choices.map((c) => `
      <button type="button" class="mcq-option-btn fc-mcq-opt" data-mcqkey="${c.key}">
        <span class="mcq-opt-key">${c.key}</span>
        <span>${escapeHtml(c.zh)}</span>
      </button>
    `).join('');
  } else {
    promptEl.classList.remove('fc-en-word-title');
    promptEl.textContent = card.zh;
    promptPhonEl.hidden = true;
  }

  const tagsHtml = [
    `<span class="tag-badge tag-lv-${card.level}">#Level${card.level}</span>`,
    card.type === 'phrase'
      ? `<span class="tag-badge tag-phrase">#片語 (${card.text.split(/\s+/).length}字)</span>`
      : `<span class="tag-badge">#單字</span>`,
    `<span class="tag-badge">歷屆出現 ${card.total_count} 次</span>`,
  ];
  if (card.option_count > 0) {
    tagsHtml.push(`<span class="tag-badge">#考點選項 (${card.option_count}次)</span>`);
  }
  document.getElementById('fcCardTags').innerHTML = tagsHtml.join('');

  refreshCurrentBookmarkUI();
  updateFlashcardPatternUI();
  if (!isMcq) {
    input.focus();
  }
}

function updateFlashcardPatternUI() {
  const card = state.deck[state.deckIndex];
  const patBox = document.getElementById('fcPatternBox');
  const patText = document.getElementById('fcPatternText');
  if (!card || state.fcQuizMode === 'mcq') {
    patBox.hidden = true;
    return;
  }
  const useOutline = state.settings.showWordOutline;
  if (!useOutline && state.letterHintCount === 0) {
    patBox.hidden = true;
  } else {
    patBox.hidden = false;
    patText.textContent = buildWordPattern(card.text, useOutline, state.letterHintCount);
  }
}

function gradeCurrentFlashcard(gaveUp = false, mcqChoiceKey = '') {
  const card = state.deck[state.deckIndex];
  if (!card) return;

  if (state.cardGraded) {
    goNextCard();
    return;
  }

  const isMcq = state.fcQuizMode === 'mcq';
  let isCorrect = false;
  let userVal = '';

  if (isMcq) {
    state.fcMcqPicked = mcqChoiceKey;
    isCorrect = !gaveUp && mcqChoiceKey === state.fcMcqAnswer;
    document.querySelectorAll('#fcMcqGrid .fc-mcq-opt').forEach((btn) => {
      btn.disabled = true;
      if (btn.dataset.mcqkey === state.fcMcqAnswer) {
        btn.classList.add('is-correct');
      } else if (mcqChoiceKey && btn.dataset.mcqkey === mcqChoiceKey) {
        btn.classList.add('is-wrong');
      }
    });
    document.getElementById('fcMcqGiveUpBtn').hidden = true;
    document.getElementById('fcMcqNextBtn').hidden = false;
  } else {
    userVal = document.getElementById('fcInput').value;
    isCorrect = !gaveUp && normalizeSpelling(userVal) === normalizeSpelling(card.text);
  }

  state.cardGraded = true;

  const fb = document.getElementById('fcFeedback');
  const fbMain = document.getElementById('fcFeedbackMain');
  fb.hidden = false;
  fb.classList.toggle('is-correct', isCorrect);
  fb.classList.toggle('is-wrong', !isCorrect);

  document.getElementById('fcSubmitBtn').textContent = '下一張';
  document.getElementById('fcAnswerWord').textContent = isMcq ? `${card.text} — ${card.zh}` : card.text;
  document.getElementById('fcAnswerPhonetic').textContent = card.phonetic || '';
  document.getElementById('fcFullExample').innerHTML =
    `<strong>例句：</strong>${escapeHtml(card.example_en)} <span class="muted">（${escapeHtml(card.example_source)}）</span>`;

  const miniApps = (card.appearances || []).slice(0, 8).map((a) => renderAppearancePillHtml(a, card.text)).join('');
  document.getElementById('fcAppearancesMini').innerHTML = miniApps;

  const noticeBox = document.getElementById('fcMistakeNotice');
  const masteredBox = document.getElementById('fcMistakeMastered');
  noticeBox.hidden = true;
  masteredBox.hidden = true;

  if (isCorrect) {
    state.sessionCorrect++;
    fbMain.innerHTML = isMcq
      ? `回答正確！正解為 (${escapeHtml(state.fcMcqAnswer)})（按 Enter 進入下一張）`
      : '拼字完全正確！（再按一次 Enter 進入下一張）';
    if (state.studyingMistakes || state.mistakes.has(card.id)) {
      masteredBox.hidden = false;
    }
  } else {
    state.sessionWrong++;
    if (gaveUp) {
      fbMain.innerHTML = '已顯示正確答案（按 Enter 進入下一張）';
    } else if (isMcq) {
      fbMain.innerHTML = `選擇錯誤，你選了 (${escapeHtml(mcqChoiceKey)})，正確答案為 (${escapeHtml(state.fcMcqAnswer)})`;
    } else {
      fbMain.innerHTML = `拼字錯誤，你的輸入：<code>${escapeHtml(userVal || '（空白）')}</code>`;
    }

    const alreadyIn = state.mistakes.has(card.id);
    addMistake(card.id, true);
    noticeBox.hidden = false;
    document.getElementById('fcMistakeNoticeText').textContent = alreadyIn
      ? '此單字已在你的錯題本中（已累計錯題紀錄）'
      : '答錯已自動加入錯題本';
    document.getElementById('fcUndoMistakeBtn').hidden = false;
    state.justAutoAddedId = card.id;
  }

  updateSessionCounters();
  if (state.settings.autoSpeak) {
    speakText(card.text);
  }
}

function goNextCard() {
  if (state.deck.length === 0) return;
  state.deckIndex = (state.deckIndex + 1) % state.deck.length;
  renderCurrentFlashcard();
}

function goPrevCard() {
  if (state.deck.length === 0) return;
  state.deckIndex = (state.deckIndex - 1 + state.deck.length) % state.deck.length;
  renderCurrentFlashcard();
}

// ============================================================================
// Master Vocabulary & Phrase Directory (Features 7, 8, 9)
// ============================================================================
function renderAppearancePillHtml(a, highlightWord = '') {
  const roleCls = a.role === 'answer' ? 'role-answer' : (a.role === 'option' ? 'role-option' : '');
  const roleTag = a.role === 'answer' ? '・正解' : (a.role === 'option' ? '・選項' : '');
  return `<button type="button" class="exam-q-pill ${roleCls}" data-eid="${escapeHtml(a.exam_id)}" data-qno="${escapeHtml(a.q_no)}" data-hl="${escapeHtml(highlightWord)}" title="點擊查看 ${escapeHtml(a.label)} ${escapeHtml(a.q_display)} (${escapeHtml(a.section)}) 原題">${escapeHtml(a.label)} ${escapeHtml(a.q_display)}${roleTag}</button>`;
}

function applyDirectoryFilters() {
  const q = document.getElementById('dirSearchInput').value.trim().toLowerCase();
  const typeVal = document.getElementById('dirTypeSelect').value;
  const lvVal = document.getElementById('dirLevelSelect').value;
  const yrVal = document.getElementById('dirYearSelect').value;
  const roleVal = document.getElementById('dirRoleSelect').value;
  const freqPreset = document.getElementById('dirFreqPreset').value;
  const customInput = document.getElementById('dirCustomFreq');
  const sortVal = document.getElementById('dirSortSelect').value;

  customInput.hidden = freqPreset !== 'custom';
  const minExclusive = freqPreset === 'custom'
    ? Math.max(0, parseInt(customInput.value || '0', 10))
    : parseInt(freqPreset, 10);

  const filtered = state.items.filter((it) => {
    if (typeVal !== 'all' && it.type !== typeVal) return false;
    if (lvVal !== 'all' && it.level !== parseInt(lvVal, 10)) return false;
    if (it.total_count <= minExclusive) return false;

    if (yrVal === '108' && !it._tagSet.has('#108課綱')) return false;
    else if (yrVal === 'recent10' && !it._tagSet.has('#近10年')) return false;
    else if (yrVal === 'recent5' && !it._tagSet.has('#近5年')) return false;
    else if (yrVal.startsWith('exam:')) {
      const targetEid = yrVal.slice(5);
      if (!it.exam_ids.includes(targetEid)) return false;
    }

    if (roleVal === 'option' && it.option_count <= 0) return false;
    if (roleVal === 'answer' && it.answer_count <= 0) return false;
    if (roleVal === 'passage' && !it.roles.includes('passage')) return false;

    if (q) {
      const inEn = it.text.toLowerCase().includes(q);
      const inZh = it.zh.toLowerCase().includes(q);
      if (!inEn && !inZh) return false;
    }
    return true;
  });

  filtered.sort((a, b) => {
    if (sortVal === 'freq_desc') return b.total_count - a.total_count || a.text.localeCompare(b.text);
    if (sortVal === 'freq_asc') return a.total_count - b.total_count || a.text.localeCompare(b.text);
    if (sortVal === 'opt_desc') return b.option_count - a.option_count || b.total_count - a.total_count;
    if (sortVal === 'level_desc') return b.level - a.level || b.total_count - a.total_count;
    if (sortVal === 'level_asc') return a.level - b.level || b.total_count - a.total_count;
    if (sortVal === 'az') return a.text.localeCompare(b.text);
    if (sortVal === 'za') return b.text.localeCompare(a.text);
    if (sortVal === 'year_desc') return (b.years[0] || 0) - (a.years[0] || 0) || b.total_count - a.total_count;
    return 0;
  });

  state.dirFiltered = filtered;
  state.dirPage = 1;
  document.getElementById('dirTotalMatched').textContent = filtered.length;
  renderDirectoryPage();
}

function renderVocabRowCardHtml(it, inMistakeTab = false) {
  const inM = state.mistakes.has(it.id);
  const appsHtml = (it.appearances || []).map((a) => renderAppearancePillHtml(a, it.text)).join('');
  const moreBtn = it.has_more_appearances
    ? `<button type="button" class="btn-mini expand-apps-btn" data-id="${escapeHtml(it.id)}">展開全部 ${it.total_appearances} 筆出處</button>`
    : '';

  const mistakeActionBtn = inMistakeTab
    ? `<button type="button" class="btn btn-danger-outline btn-sm remove-mistake-row-btn" data-id="${escapeHtml(it.id)}">從錯題本刪掉</button>`
    : `<button type="button" class="btn-bookmark toggle-mistake-row-btn ${inM ? 'in-mistakes' : ''}" data-id="${escapeHtml(it.id)}">${inM ? '已在錯題本' : '+ 加入錯題本'}</button>`;

  return `
    <div class="vocab-row-card" data-itemid="${escapeHtml(it.id)}">
      <div class="vr-top">
        <div class="vr-word-group">
          <span class="vr-word">${escapeHtml(it.text)}</span>
          ${it.phonetic ? `<span class="vr-phonetic">${escapeHtml(it.phonetic)}</span>` : ''}
          <button type="button" class="btn-audio-sm speak-row-btn" data-word="${escapeHtml(it.text)}">發音</button>
          <span class="vr-pos">${escapeHtml(it.pos)}</span>
          <span class="tag-badge tag-lv-${it.level}">Level ${it.level}</span>
          ${it.type === 'phrase' ? '<span class="tag-badge tag-phrase">#片語</span>' : '<span class="tag-badge">#單字</span>'}
        </div>
        <div class="vr-actions">
          <span class="freq-pill" title="整份考卷總出現次數 / 選項考點出現次數">出現 ${it.total_count} 次${it.option_count ? `（考點 ${it.option_count} 次）` : ''}</span>
          ${mistakeActionBtn}
        </div>
      </div>
      <div class="vr-zh">${escapeHtml(it.zh)}</div>
      <div class="vr-example">例句：${escapeHtml(it.example_en)} <span class="muted">（${escapeHtml(it.example_source)}）</span></div>
      <div class="vr-appearances" id="apps-${escapeHtml(it.id)}">
        <span class="vr-app-label">歷屆學測出處（點題號看原題）：</span>
        ${appsHtml}
        ${moreBtn}
      </div>
    </div>
  `;
}

function renderDirectoryPage() {
  const totalPages = Math.max(1, Math.ceil(state.dirFiltered.length / state.dirPageSize));
  state.dirPage = Math.min(Math.max(1, state.dirPage), totalPages);
  const start = (state.dirPage - 1) * state.dirPageSize;
  const slice = state.dirFiltered.slice(start, start + state.dirPageSize);

  const listEl = document.getElementById('directoryList');
  if (slice.length === 0) {
    listEl.innerHTML = `<div class="card empty-state"><h3>沒有符合篩選條件的單字或片語</h3><p class="muted" style="margin-top:8px;">請試著放寬出現次數或更換篩選條件。</p></div>`;
  } else {
    listEl.innerHTML = slice.map((it) => renderVocabRowCardHtml(it, false)).join('');
  }

  document.getElementById('dirPageInfo').textContent = `第 ${state.dirPage} / ${totalPages} 頁（共 ${state.dirFiltered.length} 筆）`;
  document.getElementById('dirPrevPage').disabled = state.dirPage <= 1;
  document.getElementById('dirNextPage').disabled = state.dirPage >= totalPages;
}

function renderMistakesTab() {
  const items = state.items.filter((it) => state.mistakes.has(it.id));
  const emptyEl = document.getElementById('mistakesEmptyState');
  const listEl = document.getElementById('mistakesList');
  document.getElementById('practiceMistakesBtn').disabled = items.length === 0;
  document.getElementById('clearAllMistakesBtn').disabled = items.length === 0;

  if (items.length === 0) {
    emptyEl.hidden = false;
    listEl.innerHTML = '';
  } else {
    emptyEl.hidden = true;
    listEl.innerHTML = items.map((it) => renderVocabRowCardHtml(it, true)).join('');
  }
}

// ============================================================================
// Original GSAT Exam Question Modal Viewer (Feature 8)
// ============================================================================
let currentModalQuestion = null;

function highlightExamPassage(text, qNo, targetWord, allowBlankHighlight = false) {
  let html = escapeHtml(text);
  if (allowBlankHighlight && qNo) {
    const numPart = String(qNo).includes('-') ? String(qNo).split('-')[1] : String(qNo);
    const explicitRe = new RegExp(`(_{1,}\\s*\\(\\s*${numPart}\\s*\\)\\s*_{1,}|_{1,}\\s*${numPart}\\s*_{1,}|\\(\\s*${numPart}\\s*\\))`, 'g');
    const badgeHtml = '<mark class="hl-blank">【第 ' + escapeHtml(qNo) + ' 題空格】</mark>';
    if (explicitRe.test(html)) {
      html = html.replace(explicitRe, badgeHtml);
    } else {
      const bareRe = new RegExp(`(?<=[\\s—\\-“"']|^)${numPart}(?=[\\s.,;:!?—\\-”"']|$)`, 'g');
      html = html.replace(bareRe, badgeHtml);
    }
  }

  if (targetWord && targetWord.length >= 3) {
    const escapedW = targetWord.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    const wordRe = new RegExp(`\\b(${escapedW}(?:s|es|ed|ing|d)?)\\b`, 'gi');
    html = html.replace(wordRe, (match, g1, offset, fullStr) => {
      // Avoid nested <mark> inside an existing <mark class="hl-blank"> tag
      const before = fullStr.slice(Math.max(0, offset - 35), offset);
      if (before.includes('<mark')) return match;
      return `<mark class="hl-word">${g1}</mark>`;
    });
  }
  return html;
}

async function openOriginalQuestionModal(examId, qNo, highlightWord = '') {
  const modal = document.getElementById('questionModal');
  const passageBox = document.getElementById('qmPassageBox');
  const stemBox = document.getElementById('qmStemBox');
  const optsBox = document.getElementById('qmOptionsBox');
  const ansText = document.getElementById('qmAnswerText');
  const showAnsBtn = document.getElementById('qmShowAnswerBtn');

  modal.hidden = false;
  passageBox.hidden = true;
  stemBox.textContent = '正在載入大考中心歷屆原題…';
  optsBox.innerHTML = '';
  ansText.hidden = true;
  showAnsBtn.hidden = false;

  try {
    const q = await apiFetch(`/api/question?exam_id=${encodeURIComponent(examId)}&q_no=${encodeURIComponent(qNo)}`);
    currentModalQuestion = q;

    document.getElementById('qmBadge').textContent = `${q.exam_label}・${q.section}`;
    document.getElementById('qmTitle').textContent = `${q.exam_label} 英文考科 — 第 ${q.q_no} 題（官方原題）`;

    const hasPassageBlanks = ['綜合測驗', '文意選填', '篇章結構', '對話與閱讀題組', '混合題'].includes(q.section);
    if (q.passage && q.passage.trim()) {
      passageBox.hidden = false;
      passageBox.innerHTML = highlightExamPassage(q.passage, q.q_no, highlightWord, hasPassageBlanks);
      requestAnimationFrame(() => {
        const blankEl = passageBox.querySelector('.hl-blank');
        if (blankEl) {
          blankEl.scrollIntoView({ block: 'center', behavior: 'instant' });
        } else {
          passageBox.scrollTop = 0;
        }
      });
    } else {
      passageBox.hidden = true;
    }

    const isSystemPromptStem = !q.stem || q.stem.startsWith('請依文意選出最適合填入文章第');
    if (isSystemPromptStem) {
      stemBox.textContent = `請依上方文章選出第 ${q.q_no} 題空格最適當的選項：`;
    } else {
      stemBox.innerHTML = highlightExamPassage(q.stem, '', highlightWord, false);
    }

    const optEntries = Object.entries(q.options || {});
    optsBox.innerHTML = optEntries.map(([letter, val]) => `
      <div class="exam-opt-item" data-opt="${escapeHtml(letter)}">
        <strong>(${escapeHtml(letter)})</strong>
        <span>${highlightExamPassage(val, '', highlightWord, false)}</span>
      </div>
    `).join('');
  } catch (err) {
    stemBox.textContent = '原題載入失敗：' + err.message;
  }
}

function revealModalAnswer() {
  if (!currentModalQuestion) return;
  const ans = String(currentModalQuestion.answer || '').trim();
  const ansText = document.getElementById('qmAnswerText');
  ansText.hidden = false;
  ansText.textContent = `大考中心標準答案：${ans}`;
  document.getElementById('qmShowAnswerBtn').hidden = true;

  const cleanPart = ans.split('(')[0];
  const letters = new Set((cleanPart.match(/[A-O]/g) || []));
  if (/^[A-O]+$/.test(ans) || ans.includes('或')) {
    document.querySelectorAll('#qmOptionsBox .exam-opt-item').forEach((el) => {
      if (letters.has(el.dataset.opt)) {
        el.classList.add('is-answer');
      }
    });
  }
}

// ============================================================================
// Account / Nickname / Uploadable Profile Picture (Feature 6)
// ============================================================================
function initProfileModal() {
  const colorGrid = document.getElementById('avatarColorGrid');
  const fileInput = document.getElementById('avatarFileInput');
  const uploadBtn = document.getElementById('uploadAvatarBtn');
  const clearImgBtn = document.getElementById('clearAvatarImageBtn');
  const dropZone = document.getElementById('avatarDropZone');

  colorGrid.innerHTML = AVATAR_COLORS.map((col) =>
    `<button type="button" class="color-swatch ${col === state.draftColor ? 'active' : ''}" data-color="${col}" style="background:${col}"></button>`
  ).join('');

  colorGrid.addEventListener('click', (e) => {
    const btn = e.target.closest('.color-swatch');
    if (!btn) return;
    state.draftColor = btn.dataset.color;
    syncProfilePreviewUI();
  });

  uploadBtn.addEventListener('click', () => fileInput.click());

  fileInput.addEventListener('change', async () => {
    const file = fileInput.files && fileInput.files[0];
    if (!file) return;
    try {
      state.draftAvatarImage = await processAvatarImageFile(file);
      syncProfilePreviewUI();
      showToast('已載入頭像圖片');
    } catch (err) {
      showToast(err.message);
    } finally {
      fileInput.value = '';
    }
  });

  // Drag and drop image onto preview banner
  dropZone.addEventListener('dragover', (e) => {
    e.preventDefault();
  });
  dropZone.addEventListener('drop', async (e) => {
    e.preventDefault();
    const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (!file) return;
    try {
      state.draftAvatarImage = await processAvatarImageFile(file);
      syncProfilePreviewUI();
      showToast('已載入頭像圖片');
    } catch (err) {
      showToast(err.message);
    }
  });

  clearImgBtn.addEventListener('click', () => {
    state.draftAvatarImage = '';
    syncProfilePreviewUI();
  });

  document.getElementById('profNicknameInput').addEventListener('input', syncProfilePreviewUI);

  document.querySelectorAll('.auth-mode-tabs .chip').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.authMode = btn.dataset.authmode;
      document.querySelectorAll('.auth-mode-tabs .chip').forEach((b) => b.classList.toggle('active', b === btn));
      const credBox = document.getElementById('authCredentialsFields');
      const submitBtn = document.getElementById('authSubmitBtn');
      credBox.hidden = state.authMode === 'quick';
      if (state.authMode === 'quick') submitBtn.textContent = '立即啟用角色';
      else if (state.authMode === 'register') submitBtn.textContent = '註冊並登入帳號';
      else submitBtn.textContent = '登入帳號';
    });
  });

  document.getElementById('authSubmitBtn').addEventListener('click', handleAuthSubmit);
  document.getElementById('saveProfileBtn').addEventListener('click', handleSaveProfile);
  document.getElementById('logoutBtn').addEventListener('click', handleLogout);
}

function syncProfilePreviewUI() {
  const nick = document.getElementById('profNicknameInput').value.trim() || (state.user ? state.user.nickname : '學測戰士');
  const circle = document.getElementById('previewAvatarCircle');
  setAvatarElementContent(circle, state.draftAvatarImage, state.draftColor, nick);
  document.getElementById('previewNicknameText').textContent = nick;
  document.getElementById('clearAvatarImageBtn').hidden = !state.draftAvatarImage;

  document.querySelectorAll('#avatarColorGrid .color-swatch').forEach((b) =>
    b.classList.toggle('active', b.dataset.color === state.draftColor)
  );
}

function updateTopbarUserUI() {
  const av = document.getElementById('topAvatar');
  const nk = document.getElementById('topNickname');
  const duelProf = document.getElementById('duelProfileSummary');

  if (state.user) {
    setAvatarElementContent(av, state.user.avatar_image, state.user.avatar_bg, state.user.nickname);
    nk.textContent = state.user.nickname;
    document.getElementById('authFormsBox').hidden = true;
    document.getElementById('loggedInActionsBox').hidden = false;
    const userRating = state.user.rating || 1000;
    document.getElementById('previewStatsText').textContent =
      `帳號：${state.user.username} ｜ Rating：${userRating} ｜ 戰績：${state.user.wins} 勝 ${state.user.losses} 敗（共 ${state.user.duels_played} 場）`;

    duelProf.innerHTML = `
      <div style="display:flex;align-items:center;gap:12px;">
        ${renderAvatarCircleHtml(state.user.avatar_image, state.user.avatar_bg, state.user.nickname, 46, 1.15)}
        <div>
          <div style="font-weight:800;font-size:1.05rem;">${escapeHtml(state.user.nickname)} <span class="tag-badge">Rating ${userRating}</span></div>
          <div class="muted">戰績：${state.user.wins} 勝 / ${state.user.losses} 敗（共 ${state.user.duels_played} 場）</div>
        </div>
      </div>
      <button type="button" class="btn btn-outline btn-sm" onclick="openProfileModal()">更換頭像／暱稱</button>
    `;
  } else {
    setAvatarElementContent(av, '', '#6366f1', 'U');
    nk.textContent = '建立帳號 / 頭像';
    document.getElementById('authFormsBox').hidden = false;
    document.getElementById('loggedInActionsBox').hidden = true;
    document.getElementById('previewStatsText').textContent = '可上傳個人照片作為頭像，即可同步錯題本並參加對決。';

    duelProf.innerHTML = `
      <div class="muted">參加對決前請先設定你的<strong>帳號暱稱與個人頭像</strong>（支援上傳圖片與一鍵建立角色）</div>
      <button type="button" class="btn btn-primary btn-sm" onclick="openProfileModal()">設定帳號與頭像</button>
    `;
  }
}

window.openProfileModal = function openProfileModal() {
  if (state.user) {
    state.draftAvatarImage = state.user.avatar_image || '';
    state.draftColor = state.user.avatar_bg || '#6366f1';
    document.getElementById('profNicknameInput').value = state.user.nickname;
  }
  document.getElementById('authErrorMsg').hidden = true;
  syncProfilePreviewUI();
  updateTopbarUserUI();
  document.getElementById('profileModal').hidden = false;
};

async function handleAuthSubmit() {
  const errEl = document.getElementById('authErrorMsg');
  errEl.hidden = true;
  const nickname = document.getElementById('profNicknameInput').value.trim() || '學測戰士';
  const username = document.getElementById('authUsernameInput').value.trim();
  const password = document.getElementById('authPasswordInput').value;

  try {
    let res;
    if (state.authMode === 'quick') {
      res = await apiFetch('/api/auth/guest', {
        method: 'POST',
        body: JSON.stringify({ nickname, avatar_image: state.draftAvatarImage, avatar_bg: state.draftColor }),
      });
    } else if (state.authMode === 'register') {
      res = await apiFetch('/api/auth/register', {
        method: 'POST',
        body: JSON.stringify({ username, password, nickname, avatar_image: state.draftAvatarImage, avatar_bg: state.draftColor }),
      });
    } else {
      res = await apiFetch('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({ username, password }),
      });
    }

    state.token = res.token;
    state.user = res.user;
    localStorage.setItem('gsat_token', state.token);

    const merged = await apiFetch('/api/mistakes/sync', {
      method: 'POST',
      body: JSON.stringify({ item_ids: Array.from(state.mistakes) }),
    });
    state.mistakes = new Set(merged.mistakes || []);
    persistMistakesLocal();

    updateTopbarUserUI();
    document.getElementById('profileModal').hidden = true;
    showToast(`歡迎，${state.user.nickname}`);
    ensureDuelWebSocket();
  } catch (err) {
    errEl.textContent = err.message;
    errEl.hidden = false;
  }
}

async function handleSaveProfile() {
  const nickname = document.getElementById('profNicknameInput').value.trim() || state.user.nickname;
  try {
    const res = await apiFetch('/api/auth/profile', {
      method: 'POST',
      body: JSON.stringify({ nickname, avatar_image: state.draftAvatarImage, avatar_bg: state.draftColor }),
    });
    state.user = res.user;
    updateTopbarUserUI();
    if (state.duelRoom && state.duelRoom.status === 'lobby') {
      const meInRoom = state.duelRoom.players.find((p) => p.id === state.user.id);
      if (meInRoom) {
        meInRoom.nickname = state.user.nickname;
        meInRoom.avatar_image = state.user.avatar_image;
        meInRoom.avatar_bg = state.user.avatar_bg;
        renderDuelLobby();
      }
    }
    document.getElementById('profileModal').hidden = true;
    showToast('已更新暱稱與頭像');
  } catch (err) {
    showToast(err.message);
  }
}

function handleLogout() {
  state.token = '';
  state.user = null;
  state.draftAvatarImage = '';
  localStorage.removeItem('gsat_token');
  if (state.ws) {
    state.ws.close();
    state.ws = null;
  }
  updateTopbarUserUI();
  document.getElementById('profileModal').hidden = true;
  showToast('已登出帳號');
}

// ============================================================================
// Real-Time WebSocket GeoGuessr Duel System (Feature 6)
// ============================================================================
function ensureDuelWebSocket(onReady) {
  if (!state.token) {
    if (onReady) window.openProfileModal();
    return;
  }
  if (state.ws && state.ws.readyState === WebSocket.OPEN) {
    if (onReady) onReady();
    return;
  }
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
  const ws = new WebSocket(`${proto}//${location.host}/ws`);
  state.ws = ws;

  ws.onopen = () => {
    state.wsConnected = true;
    wsSend({ action: 'auth', token: state.token });
    wsSend({ action: 'list_rooms' });
    if (onReady) setTimeout(onReady, 80);
  };

  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    handleDuelWsMessage(msg);
  };

  ws.onclose = () => {
    state.wsConnected = false;
  };
}

function wsSend(obj) {
  if (state.ws && state.ws.readyState === WebSocket.OPEN) {
    state.ws.send(JSON.stringify(obj));
  }
}

function spawnHudFloatPopup(uid, text, kind = 'is-dmg') {
  const slotEl = document.querySelector(`.duel-player-hud[data-uid="${uid}"] .dmg-float-layer`);
  if (!slotEl) return;
  const pill = document.createElement('span');
  pill.className = `dmg-float-pill ${kind}`;
  pill.textContent = text;
  slotEl.innerHTML = '';
  slotEl.appendChild(pill);
  setTimeout(() => {
    if (pill.parentNode === slotEl) pill.remove();
  }, 1500);
}

function triggerHudFlashClass(uid, cls, durationMs = 560) {
  const hudEl = document.querySelector(`.duel-player-hud[data-uid="${uid}"]`);
  if (!hudEl) return;
  hudEl.classList.remove('hud-hit-flash', 'hud-heavy-hit', 'hud-block-flash');
  void hudEl.offsetWidth;
  hudEl.classList.add(cls);
  setTimeout(() => hudEl.classList.remove(cls), durationMs);
}

function animateRollingHpNumber(uid, numEl, fromHp, toHp, startHp) {
  const oldFrame = state.hpAnimFrames.get(uid);
  if (oldFrame) cancelAnimationFrame(oldFrame);
  const t0 = performance.now();
  const dur = 640;
  numEl.classList.add('is-draining');

  function step(now) {
    const p = Math.min(1, (now - t0) / dur);
    const eased = 1 - Math.pow(1 - p, 3);
    const cur = Math.round(fromHp + (toHp - fromHp) * eased);
    numEl.textContent = `${cur} / ${startHp} HP`;
    if (p < 1) {
      state.hpAnimFrames.set(uid, requestAnimationFrame(step));
    } else {
      numEl.textContent = `${toHp} / ${startHp} HP`;
      numEl.classList.remove('is-draining');
      state.hpAnimFrames.delete(uid);
    }
  }
  state.hpAnimFrames.set(uid, requestAnimationFrame(step));
}

function setClashFeedBanner(text, variant = '') {
  const el = document.getElementById('duelClashFeed');
  if (!el) return;
  if (!text) {
    el.hidden = true;
    return;
  }
  el.hidden = false;
  el.className = `duel-clash-banner ${variant}`.trim();
  el.textContent = text;
}

function showRealtimeWrongPauseOverlay(msg) {
  const ov = document.getElementById('rtWrongOverlay');
  const reasonEl = document.getElementById('rtWrongReason');
  const ansEl = document.getElementById('rtWrongAnswerText');
  const fillEl = document.getElementById('rtWrongBarFill');
  if (!ov) return;

  if (state.rtWrongTimer) clearTimeout(state.rtWrongTimer);
  const pauseMs = msg.pause_ms || 550;
  const isMcq = state.duelRoom && state.duelRoom.config && state.duelRoom.config.question_type === 'mcq';

  if (isMcq) {
    document.querySelectorAll('#duelMcqGrid .duel-mcq-opt').forEach((btn) => {
      btn.disabled = true;
      if (msg.correct_choice && btn.dataset.mcqkey === msg.correct_choice) {
        btn.classList.add('is-correct');
      } else if (msg.guess && btn.dataset.mcqkey === msg.guess) {
        btn.classList.add('is-wrong');
      }
    });
  } else {
    document.getElementById('duelGuessInput').disabled = true;
    document.getElementById('duelSubmitBtn').disabled = true;
  }

  reasonEl.textContent = msg.reason === 'timeout'
    ? '逾時未答（連擊歸零・0.55 秒後下一題）'
    : '答錯暫停 0.55 秒（連擊歸零）';
  ansEl.textContent = msg.correct_choice
    ? `正解：(${msg.correct_choice}) ${msg.reveal_zh} — ${msg.reveal_word}`
    : `正解：${msg.reveal_word} — ${msg.reveal_zh}`;

  ov.hidden = false;
  fillEl.style.transition = 'none';
  fillEl.style.transform = 'scaleX(1)';
  requestAnimationFrame(() => {
    requestAnimationFrame(() => {
      fillEl.style.transition = `transform ${pauseMs}ms linear`;
      fillEl.style.transform = 'scaleX(0)';
    });
  });

  state.rtWrongTimer = setTimeout(() => {
    ov.hidden = true;
  }, pauseMs + 60);
}

function handleDuelWsMessage(msg) {
  if (msg.type === 'error') {
    showToast(msg.message);
    return;
  }

  if (msg.type === 'room_list') {
    renderOpenRoomsList(msg.rooms || []);
    return;
  }

  if (msg.type === 'left_room') {
    state.duelRoom = null;
    state.rtPrompt = null;
    state.displayedHp.clear();
    stopClientDuelTimer();
    setClashFeedBanner('');
    renderDuelViews();
    wsSend({ action: 'list_rooms' });
    return;
  }

  if (msg.type === 'rt_wrong_pause') {
    showRealtimeWrongPauseOverlay(msg);
    return;
  }

  if (msg.type === 'guess_feedback') {
    const st = document.getElementById('duelLiveStatus');
    const isMcq = state.duelRoom && state.duelRoom.config && state.duelRoom.config.question_type === 'mcq';
    if (msg.correct) {
      st.innerHTML = `<span style="color:#34d399;">答對了！（耗時 ${msg.elapsed} 秒，本局獲得 +${msg.round_score} 分）等待回合結算…</span>`;
      document.getElementById('duelGuessInput').disabled = true;
      document.getElementById('duelSubmitBtn').disabled = true;
      if (isMcq) {
        document.querySelectorAll('#duelMcqGrid .duel-mcq-opt').forEach((btn) => {
          btn.disabled = true;
          if (btn.dataset.mcqkey === msg.guess) btn.classList.add('is-correct');
        });
      }
    } else if (isMcq || msg.locked) {
      st.innerHTML = `<span style="color:#f87171;">選項 (${escapeHtml(msg.guess)}) 不正確（四選一每局僅限作答 1 次，等待回合結算…）</span>`;
      document.querySelectorAll('#duelMcqGrid .duel-mcq-opt').forEach((btn) => {
        btn.disabled = true;
        if (btn.dataset.mcqkey === msg.guess) btn.classList.add('is-wrong');
      });
    } else {
      st.innerHTML = `<span style="color:#f87171;">「${escapeHtml(msg.guess)}」拼字不正確，再試一次！</span>`;
      const inp = document.getElementById('duelGuessInput');
      inp.select();
    }
    return;
  }

  if (msg.room) {
    state.duelRoom = msg.room;
  }

  if (msg.type === 'practice_interrupted') {
    state.rtPrompt = null;
    state.displayedHp.clear();
    stopClientDuelTimer();
    setClashFeedBanner('');
    renderDuelViews();
    showToast(`真人對手 ${msg.challenger_nickname} 已加入房間！已自動返回等待室準備對決`);
    return;
  }

  if (msg.type === 'room_joined' || msg.type === 'config_updated' || msg.type === 'player_left') {
    if (state.duelRoom && state.duelRoom.status === 'lobby') {
      state.rtPrompt = null;
      state.displayedHp.clear();
      stopClientDuelTimer();
      setClashFeedBanner('');
    }
    renderDuelViews();
  } else if (msg.type === 'match_countdown') {
    state.duelMcqPicked = '';
    state.duelRenderedRound = -1;
    state.rtPrompt = null;
    state.displayedHp.clear();
    setClashFeedBanner('');
    document.getElementById('rtWrongOverlay').hidden = true;
    renderDuelViews();
    document.getElementById('duelFinishCard').hidden = true;
    document.getElementById('duelRoundSummary').hidden = true;
    document.getElementById('duelPatternBox').hidden = true;
    document.getElementById('duelMcqGrid').hidden = true;
    document.getElementById('duelQZh').textContent = `對決將於 ${msg.seconds} 秒後開始`;
    document.getElementById('duelGuessInput').disabled = true;
    document.getElementById('duelSubmitBtn').disabled = true;
  } else if (msg.type === 'rt_match_start') {
    state.rtMatchDeadline = performance.now() + (msg.duration_sec || 180) * 1000;
    document.getElementById('duelFinishCard').hidden = true;
    document.getElementById('duelRoundSummary').hidden = true;
    document.getElementById('rtWrongOverlay').hidden = true;
    setClashFeedBanner('即時連擊對決開始！連續答對累積連擊傷害，0.9 秒內同步答對即可格擋對手攻擊！');
    renderDuelViews();
  } else if (msg.type === 'rt_next_question') {
    state.rtPrompt = msg.prompt;
    state.duelMcqPicked = '';
    state.duelRenderedRound = -1;
    document.getElementById('rtWrongOverlay').hidden = true;
    document.getElementById('duelRoundSummary').hidden = true;
    document.getElementById('duelFinishCard').hidden = true;
    document.getElementById('duelLiveStatus').textContent = '';
    renderDuelViews();
    startClientDuelTimer(msg.prompt.q_remaining_sec || state.duelRoom.config.time_limit);
    const isMcq = msg.prompt.question_type === 'mcq';
    const inp = document.getElementById('duelGuessInput');
    inp.value = '';
    inp.disabled = isMcq;
    document.getElementById('duelSubmitBtn').disabled = isMcq;
    if (!isMcq) inp.focus();
  } else if (msg.type === 'rt_combat_event') {
    renderDuelArenaHUD();
    if (msg.blocked_amt > 0) {
      triggerHudFlashClass(msg.actor_id, 'hud-block-flash', 520);
      spawnHudFloatPopup(msg.actor_id, `格擋抵銷 ${msg.blocked_amt}`, 'is-block');
      if (msg.queued_dmg > 0) {
        setClashFeedBanner(`${msg.actor_nickname} (${msg.combo} 連擊) 同步格擋抵銷 ${msg.blocked_amt} 傷害，並反擊 ${msg.queued_dmg}！`, 'is-block');
      } else {
        setClashFeedBanner(`${msg.actor_nickname} 同步答對！完美格擋抵銷 ${msg.blocked_amt} 點傷害！`, 'is-block');
      }
    } else if (msg.queued_dmg > 0) {
      const multTxt = msg.combo >= 2 ? `（${msg.combo} 連擊 ${msg.mult.toFixed(2)}x）` : '';
      setClashFeedBanner(`${msg.actor_nickname} 答對發動 ${msg.queued_dmg} 傷害攻擊${multTxt} — 0.9 秒內答對即可格擋！`);
    }
  } else if (msg.type === 'rt_damage_landed') {
    renderDuelArenaHUD();
    const isCrit = msg.combo >= 3 || msg.dmg >= 430;
    const tagTxt = msg.combo >= 2 ? `${msg.combo}連擊 -${msg.dmg} HP` : `-${msg.dmg} HP`;
    spawnHudFloatPopup(msg.to_uid, tagTxt, isCrit ? 'is-crit' : 'is-dmg');
    setClashFeedBanner(`攻擊命中！造成 -${msg.dmg} HP 傷害${msg.combo >= 2 ? `（${msg.combo} 連擊 ${msg.mult.toFixed(2)}x）` : ''}`, isCrit ? 'is-heavy' : '');
  } else if (msg.type === 'rt_state_sync') {
    renderDuelArenaHUD();
  } else if (msg.type === 'round_start') {
    state.duelMcqPicked = '';
    state.duelRenderedRound = -1;
    setClashFeedBanner('');
    renderDuelViews();
    startClientDuelTimer(state.duelRoom.remaining_sec);
    document.getElementById('duelRoundSummary').hidden = true;
    document.getElementById('duelFinishCard').hidden = true;
    document.getElementById('duelLiveStatus').textContent = '';
    const isMcq = state.duelRoom && state.duelRoom.config && state.duelRoom.config.question_type === 'mcq';
    const inp = document.getElementById('duelGuessInput');
    inp.value = '';
    inp.disabled = isMcq;
    document.getElementById('duelSubmitBtn').disabled = isMcq;
    if (!isMcq) inp.focus();
  } else if (msg.type === 'player_attempt') {
    renderDuelArenaHUD();
  } else if (msg.type === 'player_solved') {
    startClientDuelTimer(state.duelRoom.remaining_sec);
    renderDuelArenaHUD();
    if (msg.panic_just_started && state.user && msg.solver_id !== state.user.id) {
      showToast(`${msg.solver_nickname} 已率先答對！剩餘 10 秒緊急倒數！`);
    }
  } else if (msg.type === 'round_result') {
    stopClientDuelTimer();
    renderDuelArenaHUD();
    renderDuelRoundSummary(msg.summary);
  } else if (msg.type === 'match_finished') {
    stopClientDuelTimer();
    document.getElementById('rtWrongOverlay').hidden = true;
    renderDuelArenaHUD();
    renderDuelFinishPodium(msg.winner_id, msg.rating_changes || {});
    if (state.token) {
      apiFetch('/api/auth/me').then((r) => {
        state.user = r.user;
        updateTopbarUserUI();
      }).catch(() => {});
    }
  }
}

function renderOpenRoomsList(rooms) {
  const box = document.getElementById('openRoomsList');
  if (!rooms.length) {
    box.innerHTML = `<div class="muted">目前沒有等待中的公開房間，立即建立一間邀請朋友或與 AI 對手對決吧！</div>`;
    return;
  }
  const modeLabel = (m) => {
    if (m === 'realtime') return '即時連擊對決制';
    if (m === 'hp') return '6000Hp血量對決制';
    return '積分制';
  };
  box.innerHTML = rooms.map((r) => `
    <div class="open-room-item">
      <div style="display:flex;align-items:center;gap:10px;">
        ${renderAvatarCircleHtml(r.host_avatar_image, r.host_avatar_bg, r.host_nickname, 36, 0.95)}
        <div>
          <strong>${escapeHtml(r.host_nickname)} 的房間 <span class="tag-badge">Rating ${r.host_rating || 1000}</span></strong>
          <div class="muted">房號：<code>${escapeHtml(r.code)}</code> ｜ ${modeLabel(r.mode)} ｜ ${r.question_type === 'mcq' ? '四選一對決' : '拼字對決'} ｜ 每題 ${r.time_limit} 秒${r.is_practicing ? ' ｜ 房主 AI 暖身中（可直接加入開戰）' : ''}</div>
        </div>
      </div>
      <button type="button" class="btn btn-primary btn-sm join-open-room-btn" data-code="${escapeHtml(r.code)}">加入對決</button>
    </div>
  `).join('');
}

function renderDuelViews() {
  const home = document.getElementById('duelHomeView');
  const lobby = document.getElementById('duelLobbyView');
  const arena = document.getElementById('duelArenaView');

  if (!state.duelRoom) {
    home.hidden = false;
    lobby.hidden = true;
    arena.hidden = true;
    return;
  }

  if (state.duelRoom.status === 'lobby') {
    home.hidden = true;
    lobby.hidden = false;
    arena.hidden = true;
    renderDuelLobby();
  } else {
    home.hidden = true;
    lobby.hidden = true;
    arena.hidden = false;
    renderDuelArenaHUD();
    renderDuelPrompt();
  }
}

function renderDuelLobby() {
  const r = state.duelRoom;
  if (!r) return;
  const isHost = state.user && r.host_id === state.user.id;
  document.getElementById('lobbyRoomCode').textContent = r.code;
  document.getElementById('duelPoolCount').textContent = r.pool_size;

  const p1 = r.players[0];
  const p2 = r.players[1];
  const myRating = (p1 && p1.rating) || (state.user && state.user.rating) || 1000;
  const slotHtml = (p) => p ? `
    <div class="player-slot-card">
      ${renderAvatarCircleHtml(p.avatar_image, p.avatar_bg, p.nickname, 52, 1.3)}
      <div>
        <div style="font-weight:800;font-size:1.1rem;">${escapeHtml(p.nickname)} ${p.id === r.host_id ? '<span class="tag-badge">房主</span>' : ''}</div>
        <div class="muted">${p.is_bot ? 'AI 對決選手' : '真人連線玩家'} ｜ Rating ${p.rating || 1000}</div>
      </div>
    </div>
  ` : `
    <div class="player-slot-card" style="opacity:0.92;border-style:dashed;">
      <span class="avatar-circle" style="background:#1e293b;width:52px;height:52px;font-size:1.1rem;">?</span>
      <div>
        <div style="font-weight:700;">等待對手加入…</div>
        <div class="muted">分享房號 <code>${escapeHtml(r.code)}</code>，或先與同級 AI 暖身（房間仍保持開放）</div>
        ${isHost ? `<button type="button" class="btn btn-primary btn-sm start-waiting-practice-btn" style="margin-top:8px;">AI 練習對戰（依 Rating ${myRating} 強度）</button>` : ''}
      </div>
    </div>
  `;

  document.getElementById('lobbyPlayersRow').innerHTML =
    slotHtml(p1) + `<div class="vs-badge">VS</div>` + slotHtml(p2);

  document.getElementById('duelModeSelect').value = r.config.mode;
  document.getElementById('duelQuizTypeSelect').value = r.config.question_type || 'spelling';
  document.getElementById('duelTimeSelect').value = String(r.config.time_limit);
  document.getElementById('duelRoundsSelect').value = String(r.config.max_rounds);
  document.getElementById('duelIncWords').checked = r.config.include_words;
  document.getElementById('duelIncPhrases').checked = r.config.include_phrases;
  document.getElementById('botDiffSelect').value = r.config.bot_difficulty || 'rating';

  state.duelTags = new Set(r.config.hashtags || []);
  document.querySelectorAll('#duelTagChips .chip, #duelYearChips .chip').forEach((btn) => {
    btn.classList.toggle('active', state.duelTags.has(btn.dataset.tag));
    btn.disabled = !isHost;
  });
  document.querySelectorAll('.duel-preset').forEach((b) => { b.disabled = !isHost; });

  ['duelModeSelect','duelQuizTypeSelect','duelTimeSelect','duelRoundsSelect','duelIncWords','duelIncPhrases'].forEach((id) => {
    document.getElementById(id).disabled = !isHost;
  });

  const hasBot = r.players.some((p) => p.is_bot);
  document.getElementById('botControlsBox').hidden = !isHost;
  document.getElementById('practiceWhileWaitingBtn').hidden = r.players.length >= 2;
  document.getElementById('addBotBtn').hidden = r.players.length >= 2;
  document.getElementById('removeBotBtn').hidden = !hasBot;
  document.getElementById('startDuelMatchBtn').disabled = !isHost || r.players.length < 2;
  document.getElementById('startDuelMatchBtn').textContent = isHost ? '開始對決' : '等待房主開始對決…';
}

function pushHostDuelConfig() {
  if (!state.duelRoom || !state.user || state.duelRoom.host_id !== state.user.id) return;
  wsSend({
    action: 'update_config',
    config: {
      mode: document.getElementById('duelModeSelect').value,
      question_type: document.getElementById('duelQuizTypeSelect').value,
      time_limit: parseInt(document.getElementById('duelTimeSelect').value, 10),
      max_rounds: parseInt(document.getElementById('duelRoundsSelect').value, 10),
      include_words: document.getElementById('duelIncWords').checked,
      include_phrases: document.getElementById('duelIncPhrases').checked,
      hashtags: Array.from(state.duelTags),
      bot_difficulty: document.getElementById('botDiffSelect').value,
    },
  });
}

function toggleDuelTag(tag) {
  if (state.duelTags.has(tag)) state.duelTags.delete(tag);
  else state.duelTags.add(tag);
  pushHostDuelConfig();
}

function updatePersistentHudSide(slotId, p, r) {
  const slotEl = document.getElementById(slotId);
  if (!slotEl) return;
  if (!p) {
    slotEl.innerHTML = '';
    slotEl.removeAttribute('data-uid');
    return;
  }

  const mode = r.config.mode;
  const usesHp = mode === 'hp' || mode === 'realtime';
  const startHp = r.config.start_hp || 6000;
  const uidKey = String(p.id);

  if (slotEl.dataset.uid !== uidKey || slotEl.dataset.mode !== mode) {
    slotEl.dataset.uid = uidKey;
    slotEl.dataset.mode = mode;
    slotEl.innerHTML = `
      <div class="dmg-float-layer"></div>
      <div class="hud-user-row">
        <div class="hud-avatar-wrap">${renderAvatarCircleHtml(p.avatar_image, p.avatar_bg, p.nickname, 42, 1.1)}</div>
        <div>
          <div class="hud-name-line" style="font-weight:800;"></div>
          <div class="hp-numbers"></div>
        </div>
      </div>
      ${usesHp ? `<div class="hp-bar-outer"><div class="hp-bar-trail" style="width:100%"></div><div class="hp-bar-inner" style="width:100%"></div></div>` : ''}
      <div class="hud-sub-badges"></div>
    `;
    state.displayedHp.set(p.id, p.hp);
  }

  const nameLine = slotEl.querySelector('.hud-name-line');
  const numEl = slotEl.querySelector('.hp-numbers');
  const subEl = slotEl.querySelector('.hud-sub-badges');

  let statusTag = '';
  if (mode === 'realtime') {
    statusTag = `<span style="color:#a5b4fc;font-size:0.78rem;">[答對 ${p.solved_count || 0} 題]</span>`;
  } else if (p.round_solved) {
    statusTag = `<span style="color:#34d399;font-size:0.8rem;">[已答對 ${p.round_time}s]</span>`;
  } else if (p.round_locked) {
    statusTag = `<span style="color:#f87171;font-size:0.8rem;">[已作答]</span>`;
  }
  nameLine.innerHTML = `${escapeHtml(p.nickname)} ${statusTag}`;

  if (usesHp) {
    const innerBar = slotEl.querySelector('.hp-bar-inner');
    const trailBar = slotEl.querySelector('.hp-bar-trail');
    const prevHp = state.displayedHp.has(p.id) ? state.displayedHp.get(p.id) : p.hp;
    const pct = Math.max(0, Math.min(100, (p.hp / startHp) * 100));
    const barCls = pct <= 30 ? 'hp-low' : (pct <= 60 ? 'hp-mid' : '');

    innerBar.className = `hp-bar-inner ${barCls}`.trim();
    innerBar.style.width = `${pct}%`;

    if (p.hp < prevHp) {
      const dmgTaken = prevHp - p.hp;
      const prevPct = Math.max(0, Math.min(100, (prevHp / startHp) * 100));
      trailBar.style.transition = 'none';
      trailBar.style.width = `${prevPct}%`;
      setTimeout(() => {
        trailBar.style.transition = 'width 0.68s cubic-bezier(0.22, 1, 0.36, 1)';
        trailBar.style.width = `${pct}%`;
      }, 260);

      animateRollingHpNumber(p.id, numEl, prevHp, p.hp, startHp);
      const isHeavy = dmgTaken >= 850 || (mode === 'realtime' && dmgTaken >= 430);
      triggerHudFlashClass(p.id, isHeavy ? 'hud-heavy-hit' : 'hud-hit-flash', isHeavy ? 620 : 480);

      if (mode === 'hp') {
        const multTxt = r.multiplier > 1.0 ? `${r.multiplier.toFixed(1)}x ` : '';
        spawnHudFloatPopup(p.id, `${multTxt}-${dmgTaken} HP`, isHeavy ? 'is-crit' : 'is-dmg');
      }
      state.displayedHp.set(p.id, p.hp);
    } else if (p.hp > prevHp) {
      trailBar.style.transition = 'none';
      trailBar.style.width = `${pct}%`;
      numEl.textContent = `${p.hp} / ${startHp} HP`;
      state.displayedHp.set(p.id, p.hp);
    } else if (!state.hpAnimFrames.has(p.id)) {
      numEl.textContent = `${p.hp} / ${startHp} HP`;
    }
  } else {
    numEl.textContent = `${p.total_score} 分`;
  }

  const badges = [];
  if (mode === 'realtime') {
    if ((p.combo || 0) >= 2) {
      const cMult = { 2: '1.10x', 3: '1.20x', 4: '1.28x', 5: '1.35x', 6: '1.40x' }[p.combo] || '1.45x MAX';
      badges.push(`<span class="combo-badge-pill">${p.combo} COMBO (${cMult})</span>`);
    }
    if ((p.incoming_dmg || 0) > 0) {
      badges.push(`<span class="incoming-warning-pill">即將受擊 ${p.incoming_dmg}！答對格擋</span>`);
    }
  }
  subEl.innerHTML = badges.join('');
}

function renderDuelArenaHUD() {
  const r = state.duelRoom;
  if (!r) return;
  const pracBanner = document.getElementById('duelPracticeBanner');
  if (pracBanner) {
    pracBanner.hidden = !r.is_practice;
    pracBanner.style.display = r.is_practice ? 'flex' : 'none';
    const hintEl = document.getElementById('duelPracticeRoomHint');
    if (hintEl) {
      hintEl.textContent = `房號 ${r.code} 仍開放等待中，真人對手加入時將自動返回房間開戰`;
    }
  }

  const isRt = r.config.mode === 'realtime';
  const rtClockEl = document.getElementById('duelRtMatchClock');
  if (isRt) {
    const qSeq = (state.rtPrompt && state.rtPrompt.q_seq) ? state.rtPrompt.q_seq : 1;
    document.getElementById('duelRoundLabel').textContent = `即時對決 ・ 第 ${qSeq} 題`;
    document.getElementById('duelMultLabel').textContent = '連擊 & 同步格擋';
    document.getElementById('duelPanicBanner').hidden = true;
    document.getElementById('duelTimerBox').classList.remove('panic');
    if (rtClockEl) rtClockEl.hidden = r.status !== 'playing';
  } else {
    const maxR = r.config.max_rounds > 0 ? ` / ${r.config.max_rounds}` : '';
    document.getElementById('duelRoundLabel').textContent = `ROUND ${Math.max(1, r.round_no)}${maxR}`;
    document.getElementById('duelMultLabel').textContent =
      r.config.mode === 'hp' ? `${r.multiplier.toFixed(1)}x 傷害倍率` : '積分對決模式';
    document.getElementById('duelPanicBanner').hidden = !r.panic_triggered;
    document.getElementById('duelTimerBox').classList.toggle('panic', !!r.panic_triggered);
    if (rtClockEl) rtClockEl.hidden = true;
  }

  updatePersistentHudSide('hudLeft', r.players[0], r);
  updatePersistentHudSide('hudRight', r.players[1], r);
}

function renderDuelPrompt() {
  const r = state.duelRoom;
  const patBox = document.getElementById('duelPatternBox');
  const patText = document.getElementById('duelPatternText');
  const guessForm = document.getElementById('duelGuessForm');
  const mcqGrid = document.getElementById('duelMcqGrid');
  const ruleTag = document.getElementById('duelRuleTag');
  const qZhEl = document.getElementById('duelQZh');

  if (!r) return;
  const isRt = r.config.mode === 'realtime';
  const pr = isRt ? state.rtPrompt : r.prompt;

  if (!pr) {
    if (patBox) patBox.hidden = true;
    if (mcqGrid) mcqGrid.hidden = true;
    return;
  }
  const isMcq = pr.question_type === 'mcq';

  if (ruleTag) {
    if (isRt) {
      ruleTag.textContent = isMcq
        ? '即時連擊對決（四選一）：連續搶答攻擊、0.9秒內同步答對格擋、答錯暫停 0.55 秒顯示正解'
        : '即時連擊對決（拼字）：連續搶答攻擊、0.9秒內同步答對格擋、答錯暫停 0.55 秒顯示正解';
    } else {
      ruleTag.textContent = isMcq
        ? '對決模式（四選一）：看英文選出正確中文意思（每局僅限作答 1 次，可按鍵盤 1–4 / A–D）'
        : '對決模式（拼字）：顯示首尾字母與字長底線（無範例句、無發音提示）';
    }
  }

  document.getElementById('duelQMeta').textContent = isMcq
    ? (pr.type === 'phrase' ? '英文片語（四選一選中文）' : '英文單字（四選一選中文）')
    : (pr.type === 'phrase' ? `英文片語（共 ${pr.word_count} 個字，以空白分隔）` : '英文單字');
  document.getElementById('duelQPos').textContent = pr.pos;

  const renderKey = isRt ? `rt-${pr.q_seq}` : `tb-${r.round_no}`;
  if (isMcq) {
    qZhEl.classList.add('fc-en-word-title');
    qZhEl.textContent = pr.phonetic ? `${pr.word}  ${pr.phonetic}` : pr.word;
    if (patBox) patBox.hidden = true;
    if (guessForm) guessForm.hidden = true;
    if (mcqGrid) {
      if (r.status === 'countdown') {
        mcqGrid.hidden = true;
      } else {
        mcqGrid.hidden = false;
        if (state.duelRenderedRound !== renderKey) {
          state.duelRenderedRound = renderKey;
          const me = (!isRt && state.user) ? r.players.find((x) => x.id === state.user.id) : null;
          const locked = !!(me && (me.round_locked || me.round_solved));
          mcqGrid.innerHTML = (pr.choices || []).map((c) => `
            <button type="button" class="mcq-option-btn duel-mcq-opt" data-mcqkey="${escapeHtml(c.key)}" ${locked ? 'disabled' : ''}>
              <span class="mcq-opt-key">${escapeHtml(c.key)}</span>
              <span>${escapeHtml(c.zh)}</span>
            </button>
          `).join('');
        }
      }
    }
  } else {
    qZhEl.classList.remove('fc-en-word-title');
    qZhEl.textContent = pr.zh;
    if (guessForm) guessForm.hidden = false;
    if (mcqGrid) mcqGrid.hidden = true;
    if (patBox && patText) {
      if (pr.outline && r.status !== 'countdown') {
        patBox.hidden = false;
        patText.textContent = pr.outline;
      } else {
        patBox.hidden = true;
      }
    }
  }
}

function renderDuelRoundSummary(summary) {
  const r = state.duelRoom;
  if (!r || !r.prompt) return;
  const box = document.getElementById('duelRoundSummary');
  box.hidden = false;
  document.getElementById('duelGuessInput').disabled = true;
  document.getElementById('duelSubmitBtn').disabled = true;

  if (r.prompt.question_type === 'mcq' && r.prompt.correct_choice) {
    document.querySelectorAll('#duelMcqGrid .duel-mcq-opt').forEach((btn) => {
      btn.disabled = true;
      if (btn.dataset.mcqkey === r.prompt.correct_choice) {
        btn.classList.add('is-correct');
      }
    });
  }

  let geoClashHtml = '';
  if (r.config.mode === 'hp' && r.players.length === 2 && summary && summary.damages) {
    const [pa, pb] = r.players;
    const dmgA = summary.damages[String(pa.id)] || 0;
    const dmgB = summary.damages[String(pb.id)] || 0;
    const mult = summary.multiplier || 1.0;
    if (dmgB > 0) {
      const diff = Math.max(0, pa.round_score - pb.round_score);
      geoClashHtml = `
        <div class="geo-clash-box">
          <span><strong>${escapeHtml(pa.nickname)}</strong> ${pa.round_score} 分</span>
          <span class="muted">分差 ${diff} × ${mult.toFixed(1)}x 倍率</span>
          <span class="geo-clash-dmg-tag">-${dmgB} HP 重擊 ${escapeHtml(pb.nickname)}</span>
        </div>`;
    } else if (dmgA > 0) {
      const diff = Math.max(0, pb.round_score - pa.round_score);
      geoClashHtml = `
        <div class="geo-clash-box">
          <span><strong>${escapeHtml(pb.nickname)}</strong> ${pb.round_score} 分</span>
          <span class="muted">分差 ${diff} × ${mult.toFixed(1)}x 倍率</span>
          <span class="geo-clash-dmg-tag">-${dmgA} HP 重擊 ${escapeHtml(pa.nickname)}</span>
        </div>`;
    } else {
      geoClashHtml = `<div class="geo-clash-box"><span class="muted">雙方本局同分（${pa.round_score} 分），互相抵銷 0 傷害</span></div>`;
    }
  }

  const lines = r.players.map((p) => {
    const dmg = summary && summary.damages ? (summary.damages[String(p.id)] || 0) : 0;
    const dmgHtml = dmg > 0 ? `<strong style="color:#f87171;"> -${dmg} HP</strong>` : '';
    const st = p.round_solved ? `答對 (${p.round_time}s, +${p.round_score}分)` : '未答對 (+0分)';
    return `<div style="display:inline-flex;align-items:center;gap:6px;">${renderAvatarCircleHtml(p.avatar_image, p.avatar_bg, p.nickname, 24, 0.72)} <strong>${escapeHtml(p.nickname)}</strong>：${st}${dmgHtml}</div>`;
  }).join('');

  const ansHeadline = r.prompt.question_type === 'mcq'
    ? `(${escapeHtml(r.prompt.correct_choice || '')}) ${escapeHtml(r.prompt.answer_zh || '')} — ${escapeHtml(r.prompt.answer)}`
    : `${escapeHtml(r.prompt.answer)} <span class="muted">${escapeHtml(r.prompt.phonetic || '')}</span>`;

  box.innerHTML = `
    ${geoClashHtml}
    <div style="font-size:0.85rem;color:#a5b4fc;font-weight:700;">第 ${r.round_no} 局正解揭曉</div>
    <div style="font-size:1.5rem;font-weight:900;font-family:'JetBrains Mono','Noto Sans TC',sans-serif;margin:4px 0;">
      ${ansHeadline}
    </div>
    <div class="muted" style="margin-bottom:10px;">${escapeHtml(r.prompt.example_en || '')}</div>
    <div style="display:flex;justify-content:center;gap:22px;flex-wrap:wrap;font-size:0.92rem;">${lines}</div>
  `;
}

function renderDuelFinishPodium(winnerId, ratingChanges = {}) {
  const r = state.duelRoom;
  if (!r) return;
  const card = document.getElementById('duelFinishCard');
  card.hidden = false;
  const winner = r.players.find((p) => p.id === winnerId);
  const title = winner
    ? `勝者：${escapeHtml(winner.nickname)}`
    : '平手！雙方實力相當';

  const usesHp = r.config.mode === 'hp' || r.config.mode === 'realtime';
  const statsRows = r.players.map((p) => {
    const rc = ratingChanges[String(p.id)];
    const rcHtml = rc
      ? ` ｜ Rating ${rc.new} (${rc.delta >= 0 ? '+' : ''}${rc.delta})`
      : (r.is_practice ? ' ｜ 陪練暖身（不計 Rating）' : '');
    const rtExtra = r.config.mode === 'realtime'
      ? ` ｜ 答對 ${p.solved_count || 0} 題・最高 ${p.max_combo || 0} 連擊・格擋 ${p.blocked_total || 0}`
      : '';
    return `
    <div style="padding:10px 16px;background:var(--bg-input);border-radius:10px;border:1px solid var(--border);display:inline-flex;align-items:center;gap:8px;flex-wrap:wrap;">
      ${renderAvatarCircleHtml(p.avatar_image, p.avatar_bg, p.nickname, 28, 0.8)}
      <strong>${escapeHtml(p.nickname)}</strong>｜
      ${usesHp ? `剩餘 ${p.hp} HP` : ''}（總積分 ${p.total_score} 分）${rtExtra}${rcHtml}
    </div>`;
  }).join('');

  card.innerHTML = `
    <h2 style="font-size:1.8rem;margin-bottom:12px;">${title}</h2>
    <div style="display:flex;justify-content:center;gap:14px;flex-wrap:wrap;margin-bottom:20px;">${statsRows}</div>
    <div style="display:flex;justify-content:center;gap:12px;flex-wrap:wrap;">
      <button type="button" class="btn btn-duel-create" id="rematchDuelBtn">${r.is_practice ? '繼續 AI 陪練下一場' : '返回房間再戰一場'}</button>
      ${r.is_practice ? '<button type="button" class="btn btn-primary" id="backToWaitingLobbyBtn">返回等待室等對手</button>' : ''}
      <button type="button" class="btn btn-outline" id="exitAfterDuelBtn">離開對決房間</button>
    </div>
  `;

  document.getElementById('rematchDuelBtn').addEventListener('click', () => wsSend({ action: 'rematch' }));
  document.getElementById('exitAfterDuelBtn').addEventListener('click', () => wsSend({ action: 'leave_room' }));
}

function startClientDuelTimer(remainingSec) {
  stopClientDuelTimer();
  state.duelClientDeadline = performance.now() + remainingSec * 1000;
  const el = document.getElementById('duelTimerSec');
  const rtClockEl = document.getElementById('duelRtMatchClock');
  const timerBox = document.getElementById('duelTimerBox');
  state.duelTimerHandle = setInterval(() => {
    const now = performance.now();
    const rem = Math.max(0, (state.duelClientDeadline - now) / 1000);
    el.textContent = rem.toFixed(1);
    if (state.duelRoom && state.duelRoom.config && state.duelRoom.config.mode === 'realtime') {
      timerBox.classList.toggle('panic', rem <= 1.8);
      if (rtClockEl && state.rtMatchDeadline > 0) {
        const mRem = Math.max(0, Math.ceil((state.rtMatchDeadline - now) / 1000));
        const mm = String(Math.floor(mRem / 60)).padStart(2, '0');
        const ss = String(mRem % 60).padStart(2, '0');
        rtClockEl.textContent = `總時限 ${mm}:${ss}`;
      }
    }
  }, 80);
}

function stopClientDuelTimer() {
  if (state.duelTimerHandle) {
    clearInterval(state.duelTimerHandle);
    state.duelTimerHandle = null;
  }
}

// ============================================================================
// Event Wiring & App Bootstrap
// ============================================================================
function switchTab(tabName) {
  document.querySelectorAll('.nav-tab').forEach((b) => b.classList.toggle('active', b.dataset.tab === tabName));
  document.querySelectorAll('.tab-panel').forEach((p) => p.classList.toggle('active', p.id === `panel-${tabName}`));

  if (tabName === 'directory') {
    applyDirectoryFilters();
  } else if (tabName === 'mistakes') {
    renderMistakesTab();
  } else if (tabName === 'duel') {
    updateTopbarUserUI();
    if (state.token) {
      ensureDuelWebSocket(() => wsSend({ action: 'list_rooms' }));
    }
  }
}

async function bootstrap() {
  initProfileModal();

  const resp = await fetch('/api/bootstrap');
  const data = await resp.json();
  state.exams = data.exams || [];
  state.items = (data.items || []).map((it) => {
    it._tagSet = new Set(it.hashtags || []);
    state.itemMap.set(it.id, it);
    return it;
  });

  if (state.token) {
    try {
      const me = await apiFetch('/api/auth/me');
      state.user = me.user;
      (me.mistakes || []).forEach((id) => state.mistakes.add(id));
    } catch (_) {
      state.token = '';
      localStorage.removeItem('gsat_token');
    }
  }
  persistMistakesLocal();
  updateTopbarUserUI();

  const quickToggle = document.getElementById('quickOutlineToggle');
  const modalOutline = document.getElementById('settingShowWordOutline');
  quickToggle.checked = state.settings.showWordOutline;
  modalOutline.checked = state.settings.showWordOutline;
  document.getElementById('settingAutoSpeak').checked = state.settings.autoSpeak;
  document.getElementById('settingVoiceAccent').value = state.settings.voiceAccent;

  quickToggle.addEventListener('change', () => {
    state.settings.showWordOutline = quickToggle.checked;
    modalOutline.checked = quickToggle.checked;
    localStorage.setItem('gsat_settings', JSON.stringify(state.settings));
    updateFlashcardPatternUI();
  });

  document.querySelectorAll('.nav-tab').forEach((btn) => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
  });
  document.getElementById('brandHome').addEventListener('click', () => switchTab('flashcard'));

  initFlashcardFilters();
  buildDeckAndStart(true);

  document.querySelectorAll('#fcQuizModeSwitch .quiz-mode-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const nextMode = btn.dataset.fcquiz;
      if (!nextMode || nextMode === state.fcQuizMode) return;
      state.fcQuizMode = nextMode;
      localStorage.setItem('gsat_fc_quiz_mode', nextMode);
      renderCurrentFlashcard();
    });
  });

  document.getElementById('fcMcqGrid').addEventListener('click', (e) => {
    const optBtn = e.target.closest('.fc-mcq-opt');
    if (!optBtn || optBtn.disabled) return;
    gradeCurrentFlashcard(false, optBtn.dataset.mcqkey);
  });
  document.getElementById('fcMcqGiveUpBtn').addEventListener('click', () => gradeCurrentFlashcard(true));
  document.getElementById('fcMcqNextBtn').addEventListener('click', goNextCard);

  document.getElementById('duelMcqGrid').addEventListener('click', (e) => {
    const optBtn = e.target.closest('.duel-mcq-opt');
    if (!optBtn || optBtn.disabled) return;
    const key = optBtn.dataset.mcqkey;
    state.duelMcqPicked = key;
    optBtn.classList.add('is-selected');
    document.querySelectorAll('#duelMcqGrid .duel-mcq-opt').forEach((b) => { b.disabled = true; });
    wsSend({ action: 'submit_guess', guess: key });
  });

  document.addEventListener('keydown', (e) => {
    const tag = (e.target && e.target.tagName) ? e.target.tagName.toUpperCase() : '';
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
    if (!document.getElementById('questionModal').hidden || !document.getElementById('profileModal').hidden || !document.getElementById('settingsModal').hidden) return;

    const keyMap = { '1': 'A', '2': 'B', '3': 'C', '4': 'D', 'a': 'A', 'b': 'B', 'c': 'C', 'd': 'D', 'A': 'A', 'B': 'B', 'C': 'C', 'D': 'D' };
    const mapped = keyMap[e.key];

    if (document.getElementById('panel-flashcard').classList.contains('active') && state.fcQuizMode === 'mcq') {
      if (mapped && !state.cardGraded) {
        e.preventDefault();
        gradeCurrentFlashcard(false, mapped);
      } else if ((e.key === 'Enter' || e.key === ' ') && state.cardGraded) {
        e.preventDefault();
        goNextCard();
      }
      return;
    }

    if (document.getElementById('panel-duel').classList.contains('active') && state.duelRoom && state.duelRoom.status === 'playing') {
      if (state.duelRoom.config && state.duelRoom.config.question_type === 'mcq' && mapped) {
        const targetBtn = document.querySelector(`#duelMcqGrid .duel-mcq-opt[data-mcqkey="${mapped}"]`);
        if (targetBtn && !targetBtn.disabled) {
          e.preventDefault();
          targetBtn.click();
        }
      }
    }
  });

  document.getElementById('fcForm').addEventListener('submit', (e) => {
    e.preventDefault();
    gradeCurrentFlashcard(false);
  });
  document.getElementById('fcGiveUpBtn').addEventListener('click', () => gradeCurrentFlashcard(true));
  document.getElementById('fcNextBtn').addEventListener('click', goNextCard);
  document.getElementById('fcPrevBtn').addEventListener('click', goPrevCard);
  document.getElementById('fcAnswerSpeakBtn').addEventListener('click', () => {
    const c = state.deck[state.deckIndex];
    if (c) speakText(c.text);
  });

  document.getElementById('hintSentenceBtn').addEventListener('click', () => {
    const c = state.deck[state.deckIndex];
    if (!c) return;
    const box = document.getElementById('fcClozeBox');
    box.hidden = false;
    document.getElementById('fcClozeSource').textContent = c.example_source;
    if (state.fcQuizMode === 'mcq') {
      document.getElementById('fcClozeText').innerHTML = highlightExamPassage(c.example_en, '', c.text, false);
    } else {
      document.getElementById('fcClozeText').innerHTML = escapeHtml(c.cloze_en)
        .replace(/_{3,}/g, '<mark class="hl-blank">______</mark>');
    }
  });

  document.getElementById('hintAudioBtn').addEventListener('click', () => {
    const c = state.deck[state.deckIndex];
    if (c) speakText(c.text);
  });

  document.getElementById('hintLetterBtn').addEventListener('click', () => {
    const c = state.deck[state.deckIndex];
    if (!c) return;
    state.letterHintCount++;
    updateFlashcardPatternUI();
    document.getElementById('fcInput').focus();
  });

  document.getElementById('fcToggleMistakeBtn').addEventListener('click', () => {
    const c = state.deck[state.deckIndex];
    if (!c) return;
    if (state.mistakes.has(c.id)) removeMistake(c.id);
    else addMistake(c.id);
  });

  document.getElementById('fcUndoMistakeBtn').addEventListener('click', () => {
    if (state.justAutoAddedId) {
      removeMistake(state.justAutoAddedId, true);
      document.getElementById('fcMistakeNoticeText').textContent = '已取消加入錯題本';
      document.getElementById('fcUndoMistakeBtn').hidden = true;
      showToast('已取消加入錯題本');
    }
  });

  document.getElementById('fcDeleteFromMistakeBtn').addEventListener('click', () => {
    const c = state.deck[state.deckIndex];
    if (!c) return;
    removeMistake(c.id);
    document.getElementById('fcMistakeMastered').hidden = true;
    if (state.studyingMistakes) {
      state.deck = state.deck.filter((x) => x.id !== c.id);
      if (state.deckIndex >= state.deck.length) state.deckIndex = 0;
      document.getElementById('fcModeBadge').textContent = `刷錯題本模式（共 ${state.deck.length} 題）`;
      renderCurrentFlashcard();
    }
  });

  document.getElementById('practiceMistakesBtn').addEventListener('click', () => {
    if (state.mistakes.size === 0) return;
    state.studyingMistakes = true;
    switchTab('flashcard');
    buildDeckAndStart(true);
  });

  document.getElementById('exitMistakeStudyBtn').addEventListener('click', () => {
    state.studyingMistakes = false;
    buildDeckAndStart(true);
  });

  document.getElementById('clearAllMistakesBtn').addEventListener('click', () => {
    if (!confirm('確定要清空錯題本內的所有單字與片語嗎？')) return;
    Array.from(state.mistakes).forEach((id) => removeMistake(id, true));
    renderMistakesTab();
    showToast('已清空錯題本');
  });

  ['dirSearchInput','dirTypeSelect','dirLevelSelect','dirYearSelect','dirRoleSelect','dirFreqPreset','dirCustomFreq','dirSortSelect'].forEach((id) => {
    const el = document.getElementById(id);
    el.addEventListener(el.tagName === 'INPUT' ? 'input' : 'change', applyDirectoryFilters);
  });

  document.getElementById('dirPrevPage').addEventListener('click', () => {
    state.dirPage--;
    renderDirectoryPage();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });
  document.getElementById('dirNextPage').addEventListener('click', () => {
    state.dirPage++;
    renderDirectoryPage();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });

  document.body.addEventListener('click', async (e) => {
    const qPill = e.target.closest('.exam-q-pill');
    if (qPill) {
      openOriginalQuestionModal(qPill.dataset.eid, qPill.dataset.qno, qPill.dataset.hl || '');
      return;
    }

    const speakBtn = e.target.closest('.speak-row-btn');
    if (speakBtn) {
      speakText(speakBtn.dataset.word);
      return;
    }

    const toggleMistakeRow = e.target.closest('.toggle-mistake-row-btn');
    if (toggleMistakeRow) {
      const id = toggleMistakeRow.dataset.id;
      if (state.mistakes.has(id)) {
        await removeMistake(id);
        toggleMistakeRow.classList.remove('in-mistakes');
        toggleMistakeRow.textContent = '+ 加入錯題本';
      } else {
        await addMistake(id);
        toggleMistakeRow.classList.add('in-mistakes');
        toggleMistakeRow.textContent = '已在錯題本';
      }
      return;
    }

    const rmMistakeRow = e.target.closest('.remove-mistake-row-btn');
    if (rmMistakeRow) {
      await removeMistake(rmMistakeRow.dataset.id);
      return;
    }

    const expandBtn = e.target.closest('.expand-apps-btn');
    if (expandBtn) {
      const id = expandBtn.dataset.id;
      expandBtn.textContent = '載入中…';
      try {
        const res = await apiFetch(`/api/item?id=${encodeURIComponent(id)}`);
        const it = state.itemMap.get(id);
        const container = document.getElementById(`apps-${id}`);
        if (container && res.appearances) {
          container.innerHTML = `<span class="vr-app-label">歷屆學測出處（全部 ${res.appearances.length} 筆）：</span>` +
            res.appearances.map((a) => renderAppearancePillHtml(a, it ? it.text : '')).join('');
        }
      } catch (_) {
        expandBtn.textContent = '載入失敗';
      }
      return;
    }

    const joinOpenBtn = e.target.closest('.join-open-room-btn');
    if (joinOpenBtn) {
      const code = joinOpenBtn.dataset.code;
      ensureDuelWebSocket(() => wsSend({ action: 'join_room', code }));
      return;
    }

    const startPracSlotBtn = e.target.closest('.start-waiting-practice-btn');
    if (startPracSlotBtn) {
      pushHostDuelConfig();
      wsSend({ action: 'start_practice' });
      return;
    }

    if (e.target.closest('#backToWaitingLobbyBtn')) {
      wsSend({ action: 'stop_practice' });
      return;
    }
  });

  document.getElementById('qmShowAnswerBtn').addEventListener('click', revealModalAnswer);
  document.getElementById('closeQuestionModal').addEventListener('click', () => {
    document.getElementById('questionModal').hidden = true;
  });
  document.getElementById('qmCloseBtn2').addEventListener('click', () => {
    document.getElementById('questionModal').hidden = true;
  });

  document.getElementById('openSettingsBtn').addEventListener('click', () => {
    document.getElementById('settingsModal').hidden = false;
  });
  document.getElementById('closeSettingsModal').addEventListener('click', () => {
    document.getElementById('settingsModal').hidden = true;
  });
  document.getElementById('saveSettingsBtn').addEventListener('click', () => {
    state.settings.showWordOutline = document.getElementById('settingShowWordOutline').checked;
    state.settings.autoSpeak = document.getElementById('settingAutoSpeak').checked;
    state.settings.voiceAccent = document.getElementById('settingVoiceAccent').value;
    document.getElementById('quickOutlineToggle').checked = state.settings.showWordOutline;
    localStorage.setItem('gsat_settings', JSON.stringify(state.settings));
    updateFlashcardPatternUI();
    document.getElementById('settingsModal').hidden = true;
    showToast('已儲存學習設定');
  });

  document.getElementById('openProfileBtn').addEventListener('click', () => window.openProfileModal());
  document.getElementById('closeProfileModal').addEventListener('click', () => {
    document.getElementById('profileModal').hidden = true;
  });

  document.getElementById('createDuelRoomBtn').addEventListener('click', () => {
    if (!state.token) {
      window.openProfileModal();
      return;
    }
    ensureDuelWebSocket(() => wsSend({ action: 'create_room', config: { mode: 'hp', time_limit: 25, max_rounds: 10 } }));
  });

  document.getElementById('joinDuelRoomBtn').addEventListener('click', () => {
    const code = document.getElementById('joinRoomCodeInput').value.trim().toUpperCase();
    if (!code) {
      showToast('請輸入 6 碼對決房號');
      return;
    }
    if (!state.token) {
      window.openProfileModal();
      return;
    }
    ensureDuelWebSocket(() => wsSend({ action: 'join_room', code }));
  });

  document.getElementById('refreshRoomsBtn').addEventListener('click', () => {
    ensureDuelWebSocket(() => wsSend({ action: 'list_rooms' }));
  });

  document.getElementById('leaveRoomBtn').addEventListener('click', () => wsSend({ action: 'leave_room' }));
  document.getElementById('copyRoomCodeBtn').addEventListener('click', () => {
    if (!state.duelRoom) return;
    navigator.clipboard.writeText(state.duelRoom.code);
    showToast('已複製房號：' + state.duelRoom.code);
  });
  document.getElementById('copyRoomLinkBtn').addEventListener('click', () => {
    if (!state.duelRoom) return;
    const url = `${location.origin}/?room=${state.duelRoom.code}`;
    navigator.clipboard.writeText(url);
    showToast('已複製對決邀請連結');
  });

  ['duelModeSelect','duelQuizTypeSelect','duelTimeSelect','duelRoundsSelect','duelIncWords','duelIncPhrases','botDiffSelect'].forEach((id) => {
    document.getElementById(id).addEventListener('change', pushHostDuelConfig);
  });

  document.querySelectorAll('#duelTagChips .chip').forEach((btn) => {
    btn.addEventListener('click', () => toggleDuelTag(btn.dataset.tag));
  });

  document.querySelectorAll('.duel-preset').forEach((btn) => {
    btn.addEventListener('click', () => {
      const p = btn.dataset.preset;
      state.duelTags.clear();
      if (p === '108') state.duelTags.add('#108課綱');
      else if (p === 'recent10') state.duelTags.add('#近10年');
      else if (p === 'tested') state.duelTags.add('#考點選項');
      pushHostDuelConfig();
    });
  });

  document.getElementById('practiceWhileWaitingBtn').addEventListener('click', () => {
    pushHostDuelConfig();
    wsSend({ action: 'start_practice' });
  });
  document.getElementById('stopPracticeBtn').addEventListener('click', () => {
    wsSend({ action: 'stop_practice' });
  });
  document.getElementById('addBotBtn').addEventListener('click', () => {
    pushHostDuelConfig();
    wsSend({ action: 'add_bot' });
  });
  document.getElementById('removeBotBtn').addEventListener('click', () => wsSend({ action: 'remove_bot' }));
  document.getElementById('startDuelMatchBtn').addEventListener('click', () => wsSend({ action: 'start_match' }));

  document.getElementById('duelGuessForm').addEventListener('submit', (e) => {
    e.preventDefault();
    const val = document.getElementById('duelGuessInput').value.trim();
    if (!val) return;
    wsSend({ action: 'submit_guess', guess: val });
  });

  document.getElementById('loadingScreen').hidden = true;
  document.getElementById('appMain').hidden = false;

  const urlRoom = new URLSearchParams(location.search).get('room');
  if (urlRoom) {
    switchTab('duel');
    document.getElementById('joinRoomCodeInput').value = urlRoom.toUpperCase();
    if (state.token) {
      ensureDuelWebSocket(() => wsSend({ action: 'join_room', code: urlRoom.toUpperCase() }));
    } else {
      window.openProfileModal();
    }
  }
}

window.addEventListener('DOMContentLoaded', bootstrap);
