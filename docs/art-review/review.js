(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const labels = ['미분류', '구체화', '보류', '제외'];
  const taxonomy = [
    ['이미지 속성', [
      ['실루엣', '둥근·세로형·삼각형·넓은 어깨·비대칭·원형 후광'],
      ['색', '옻칠 밤색·옥색·주홍·금색·남색·상아색·담청·호박색'],
      ['재질', '대나무·옻칠 목재·한지·황동·비단·털·나무 구슬'],
      ['장식', '갓·탈·복건·수염·꽃 장식·매듭·깃털·긴 소매'],
    ]],
    ['기호 속성', [
      ['역할', '딜러·길잡이·기록관·전략가·수문장·전령·동화의 안내자'],
      ['태도', '중립·익살·침착·친절·신비·공정·호기심'],
      ['상징', '윷가락·장부·등불·보드·까치·인형·주판·달·방울·점통·고양이·용·토끼·부채'],
    ]],
  ].map(([family, groups]) => [family, groups.map(([group, words]) => [group, words.split('·')])]);
  const known = new Set(taxonomy.flatMap(([family, groups]) => groups.flatMap(([group, words]) =>
    words.map(word => [family, group, word].join('/')))));
  const starterTerms = [
    ['삼각형','주홍','탈','딜러','익살','윷가락'], ['세로형','옥색','꽃 장식','기록관','침착','장부'],
    ['비대칭','호박색','갓','길잡이','호기심','등불'], ['세로형','남색','복건','전략가','침착','보드'],
    ['비대칭','담청','깃털','전령','신비','까치'], ['세로형','주홍','옻칠 목재','딜러','침착','인형'],
    ['넓은 어깨','옥색','나무 구슬','기록관','친절','주판'], ['원형 후광','상아색','비단','수문장','신비','달'],
    ['둥근','주홍','대나무','딜러','친절','윷가락'], ['비대칭','남색','갓','딜러','익살','점통'],
    ['세로형','담청','황동','전령','침착','방울'], ['둥근','호박색','털','동화의 안내자','친절','고양이'],
    ['넓은 어깨','호박색','수염','수문장','침착','나무 구슬'], ['비대칭','옥색','비단','길잡이','신비','용'],
    ['둥근','상아색','털','동화의 안내자','호기심','토끼'], ['비대칭','주홍','꽃 장식','딜러','익살','부채'],
  ];
  const makeCandidates = useStarter => Array.from({length: 16}, (_, index) => ({
    label: labels[0], note: '',
    tags: useStarter ? [...known].filter(tag => starterTerms[index].includes(tag.split('/').at(-1))) : [],
  }));
  const initial = () => ({
    version: 1, active: 1, candidate: 0, combined: [],
    sheets: [{id: 1, file: 'game-master-round-01.png', parents: [], candidates: makeCandidates(true)}],
  });
  const storageKey = 'yuto-art-review-v1';
  const pictures = new Map([[1, 'game-master-round-01.png']]);
  const sheetName = id => '시트 ' + String(id).padStart(2, '0');
  const candidateName = (sheet, index) => sheetName(sheet) + ' · ' + String.fromCharCode(65 + Math.floor(index / 4)) + (index % 4 + 1);
  const activeSheet = () => project.sheets.find(sheet => sheet.id === project.active);
  const activeCandidate = () => activeSheet().candidates[project.candidate];
  let project = initial(), relinking = false;
  function status(message) { $('status').textContent = message; }

  function readProject(text) {
    const value = JSON.parse(text.replace(/^\uFEFF/, ''));
    const sheetIds = new Set();
    if (value?.version !== 1 || !Array.isArray(value.sheets) || !value.sheets.length || value.sheets.length > 100 ||
        !Array.isArray(value.combined)) throw new Error('검토 기록 형식이 올바르지 않습니다.');
    const sheets = value.sheets.map(sheet => {
      if (!Number.isInteger(sheet.id) || sheet.id < 1 || sheetIds.has(sheet.id) ||
          !Array.isArray(sheet.candidates) || sheet.candidates.length !== 16) throw new Error('시트 또는 후보 수를 확인하세요.');
      sheetIds.add(sheet.id);
      return {
        id: sheet.id, file: typeof sheet.file === 'string' ? sheet.file.slice(0, 140) : '',
        parents: Array.isArray(sheet.parents) ? sheet.parents.filter(text => typeof text === 'string').slice(0, 64) : [],
        candidates: sheet.candidates.map(candidate => ({
          label: labels.includes(candidate.label) ? candidate.label : labels[0],
          note: typeof candidate.note === 'string' ? candidate.note.slice(0, 600) : '',
          tags: Array.isArray(candidate.tags) ? [...new Set(candidate.tags.filter(tag => known.has(tag)))] : [],
        })),
      };
    });
    const isCandidate = index => Number.isInteger(index) && index >= 0 && index < 16;
    const combined = value.combined.filter(item => item && sheetIds.has(item.sheet) && isCandidate(item.candidate) && known.has(item.tag));
    return {version: 1, sheets, combined, active: sheetIds.has(value.active) ? value.active : sheets[0].id,
      candidate: isCandidate(value.candidate) ? value.candidate : 0};
  }
  try {
    const saved = localStorage.getItem(storageKey);
    if (saved) project = readProject(saved);
  } catch {}

  function save() {
    try { localStorage.setItem(storageKey, JSON.stringify(project)); } catch {}
  }
  const element = (tag, text, className) => {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const option = (text, value) => Object.assign(element('option', text), {value});
  const action = (text, fn) => {
    const node = Object.assign(element('button', text), {type: 'button'});
    node.addEventListener('click', fn);
    return node;
  };
  function focusCandidate() {
    $('cards').children[project.candidate]?.focus({preventScroll:true});
  }
  function renderCards() {
    const sheet = activeSheet();
    $('sheet').replaceChildren(...project.sheets.map(sheet => option(sheetName(sheet.id), sheet.id)));
    $('sheet').value = sheet.id;
    $('sheet-title').textContent = sheetName(sheet.id) + ' · 4×4 후보';
    $('sheet-description').textContent = sheet.parents.length ? '이전 선택 ' + sheet.parents.join(' / ') : '후보를 누른 뒤 라벨을 붙이세요.';
    const picture = pictures.get(sheet.id);
    $('relink').hidden = !!picture;
    $('cards').replaceChildren(...sheet.candidates.map((candidate, index) => {
      const name = candidateName(sheet.id, index);
      const button = action('', () => {
        project.candidate = index;
        save();
        render();
        focusCandidate();
      });
      button.className = 'candidate';
      button.setAttribute('aria-pressed', String(project.candidate === index));
      button.setAttribute('aria-label', name + ' ' + candidate.label);
      const portrait = element('span', '', 'portrait');
      if (picture) portrait.style.backgroundImage = 'url(' + JSON.stringify(picture) + ')';
      portrait.style.backgroundPosition = (index % 4) * 100 / 3 + '% ' + Math.floor(index / 4) * 100 / 3 + '%';
      const caption = element('span', '', 'caption');
      caption.append(element('b', name.split(' · ')[1]), element('small', candidate.label));
      button.append(portrait, caption);
      return button;
    }));
  }
  function tagRow(words, family, group) {
    const row = element('div', '', 'tags');
    for (const word of words) {
      const tag = [family, group, word].join('/');
      const button = action(word, () => {
        const candidate = activeCandidate();
        candidate.tags = candidate.tags.includes(tag) ? candidate.tags.filter(id => id !== tag) : [...candidate.tags, tag];
        save();
        renderAttributes(tag);
        renderBrief();
      });
      button.dataset.tag = tag;
      button.setAttribute('aria-pressed', String(activeCandidate().tags.includes(tag)));
      row.append(button);
    }
    return row;
  }
  function renderAttributes(focusTag) {
    const selected = activeCandidate();
    $('candidate-title').textContent = candidateName(project.active, project.candidate);
    $('label').value = selected.label;
    $('note').value = selected.note;
    $('taxonomy').replaceChildren(...taxonomy.map(([family, groups]) => {
      const box = document.createElement('fieldset');
      box.append(element('legend', family));
      for (const [group, words] of groups) {
        const pair = element('dl', '', 'terms');
        const buttons = document.createElement('dd');
        buttons.append(tagRow(words, family, group));
        pair.append(element('dt', group), buttons);
        box.append(pair);
      }
      const pickable = selected.tags.filter(tag => tag.startsWith(family + '/'));
      if (pickable.length) {
        box.append(element('p', '이 후보에서 조합에 넣기', 'muted'));
        const choices = element('div', '', 'tags');
        for (const tag of pickable) {
          const picked = project.combined.some(item => item.sheet === project.active && item.candidate === project.candidate && item.tag === tag);
          const button = action(tag.split('/').at(-1), () => {
            if (picked) project.combined = project.combined.filter(item =>
              !(item.sheet === project.active && item.candidate === project.candidate && item.tag === tag));
            else project.combined.push({sheet: project.active, candidate: project.candidate, tag});
            save();
            renderAttributes('pick-' + tag);
            renderBrief();
          });
          button.dataset.tag = 'pick-' + tag;
          button.setAttribute('aria-pressed', String(picked));
          choices.append(button);
        }
        box.append(choices);
      }
      return box;
    }));
    if (focusTag) [...$('taxonomy').querySelectorAll('button')].find(button => button.dataset.tag === focusTag)?.focus();
  }

  function parents() {
    return activeSheet().candidates.flatMap((candidate, index) =>
      candidate.label === '구체화' ? [{name: candidateName(project.active, index), note: candidate.note, tags: candidate.tags}] : []);
  }
  function renderBrief() {
    const selected = parents();
    $('combined').replaceChildren(...project.combined.map((item, index) => {
      const label = item.tag.split('/').join(' · ') + ' · ' + candidateName(item.sheet, item.candidate);
      const row = element('li', label);
      row.append(action('빼기', () => {
        project.combined.splice(index, 1);
        save();
        renderAttributes();
        renderBrief();
      }));
      return row;
    }));
    const lines = [];
    if (selected.length || project.combined.length) {
      lines.push('윷토체스의 중립적 게임마스터 초상 후보 16개. 균일한 4×4 시트에 한 칸당 한 초상을 넣는다. 각 칸 가장자리는 비우고 글자나 번호를 그리지 않는다.');
      if (selected.length) {
        lines.push('', '구체화할 후보');
        for (const item of selected) lines.push('- ' + item.name +
          (item.note ? ' · ' + item.note : '') + (item.tags.length ? ' · ' + item.tags.map(tag => tag.split('/').at(-1)).join(', ') : ''));
      }
      for (const [family] of taxonomy) {
        const chosen = project.combined.filter(item => item.tag.startsWith(family + '/'));
        if (chosen.length) {
          lines.push('', family);
          for (const item of chosen) lines.push('- ' + item.tag.split('/').slice(1).join(' · ') + ' · ' + candidateName(item.sheet, item.candidate));
        }
      }
      lines.push('', '첨부하는 원본 시트의 지정 칸과 속성에 근거해 다음 후보를 제작한다.');
    }
    $('brief').value = lines.join('\n');
    $('copy').disabled = !lines.length;
    $('new-sheet').disabled = !lines.length;
  }
  function render() {
    renderCards();
    renderAttributes();
    renderBrief();
  }
  $('label').replaceChildren(...labels.map(label => option(label, label)));
  $('sheet').addEventListener('change', event => { project.active = Number(event.target.value); project.candidate = 0; save(); render(); });
  $('label').addEventListener('change', event => { activeCandidate().label = event.target.value; save(); renderCards(); renderBrief(); });
  $('note').addEventListener('input', event => { activeCandidate().note = event.target.value; save(); renderBrief(); });
  $('new-sheet').addEventListener('click', () => { relinking = false; $('image-file').click(); });
  $('relink').addEventListener('click', () => { relinking = true; $('image-file').click(); });
  $('image-file').addEventListener('change', async event => {
    const file = event.target.files[0];
    event.target.value = '';
    if (!file) return;
    const image = new Image(), url = URL.createObjectURL(file);
    try {
      image.src = url;
      await image.decode();
      if (image.width !== image.height || image.width < 256) throw new Error('256px 이상의 정사각형 4×4 시트를 선택하세요.');
      if (relinking) {
        const previous = pictures.get(project.active);
        if (previous?.startsWith('blob:')) URL.revokeObjectURL(previous);
        pictures.set(project.active, url);
      } else {
        const id = Math.max(...project.sheets.map(sheet => sheet.id)) + 1;
        const sources = new Set([...parents().map(item => item.name),
          ...project.combined.map(item => candidateName(item.sheet, item.candidate))]);
        project.sheets.push({id, file: file.name, parents: [...sources], candidates: makeCandidates(false)});
        project.active = id;
        project.candidate = 0;
        pictures.set(id, url);
      }
      save(); render(); status('시트 이미지를 연결했습니다. 다음에 열 때 후속 시트 파일을 다시 선택할 수 있습니다.');
    } catch (error) { URL.revokeObjectURL(url); status(error.message); }
  });
  $('export').addEventListener('click', () => {
    const url = URL.createObjectURL(new Blob(['\uFEFF' + JSON.stringify(project, null, 2)], {type:'application/json'}));
    const link = Object.assign(document.createElement('a'), {href: url, download:'yuto-art-review.json'});
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  $('import').addEventListener('click', () => $('review-file').click());
  $('review-file').addEventListener('change', async event => {
    const file = event.target.files[0];
    event.target.value = '';
    if (!file) return;
    try {
      const restored = readProject(await file.text());
      for (const [id, picture] of pictures) {
        if (!picture.startsWith('blob:')) continue;
        URL.revokeObjectURL(picture);
        pictures.delete(id);
      }
      project = restored;
      save(); render(); status('검토 기록을 열었습니다. 후속 시트 이미지는 다시 연결하세요.');
    } catch (error) { status(error.message); }
  });
  $('copy').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText($('brief').value); status('생성 지시서를 복사했습니다.'); }
    catch { $('brief').focus(); $('brief').select(); status('선택한 지시서를 Ctrl+C로 복사하세요.'); }
  });
  render();
})();
