'use strict';

// The same panel runs inside a Mac sheet and the local editor. Keep edits private until Apply.
// Passwords are entered in a separate native Keychain prompt, never in this document.
(() => {
  const $ = id => document.getElementById(id);
  const show = (id, visible) => { $(id).hidden = !visible; };
  const text = (id, value) => { $(id).textContent = value; };
  const click = (id, action) => { $(id).onclick = action; };
  function send(message) {
    if (window.webkit?.messageHandlers?.output) window.webkit.messageHandlers.output.postMessage(message);
    else if (window.parent !== window) window.parent.postMessage(message, location.origin);
  }
  const defaults = { name: '', width: 0, height: 0, rate: '', codec: 'h264', color: 'sdr', quality: 'high', mbps: 0, alpha: false, graphics_only: false };
  const codecs = { h264: 'H.264', hevc: 'HEVC', prores422hq: 'ProRes 422 HQ', prores4444: 'ProRes 4444', png: 'PNG' };
  const exact = { '24000/1001': '23.976', '30000/1001': '29.97', '60000/1001': '59.94' };
  const fractions = Object.values(exact);
  const clamp = (v, min, max) => Math.max(min, Math.min(max, v));
  const even = x => Math.round(x / 2) * 2;
  const integer = x => Number.isInteger(x) && x > 0;
  let data, format, canvas, output, provider, following, ratio, presets, queue, choices;
  const size = d => [d.width || format.width, d.height || format.height];
  const pair = (r, edge) => r > 1 ? [even(edge * r), edge] : [edge, even(edge / r)];
  function applySize(w, h, follow = false) {
    $('width').value = w;
    $('height').value = h;
    following = follow;
    ratio = w / h;
  }
  function validate(d) {
    const [w, h] = size(d);
    if (!Number.isInteger(w) || !Number.isInteger(h) || w < 64 || h < 64 || w > 8192 || h > 8192 || w % 2 || h % 2 || w * h > 35389440)
      return 'Use even dimensions between 64 and 8192 pixels, up to 8192 × 4320.';
    if (!canvas && d.codec === 'h264' && (w > 4096 || h > 4096 || w * h > 9437184))
      return 'Choose HEVC or ProRes for a frame this large.';
    if (d.rate && !(/^\d+$/.test(d.rate) && integer(+d.rate) && +d.rate <= 240) && (canvas || !fractions.includes(d.rate)))
      return canvas ? 'Choose a whole frame rate from 1 to 240 fps.' : 'Use 1–240 fps, 23.976, 29.97 or 59.94.';
    if (d.mbps !== 0 && (!integer(d.mbps) || d.mbps > 500)) return 'Choose a bitrate between 1 and 500 Mbps.';
    if (d.graphics_only && !data.project.layers?.length) return 'Add a layer in Motion before exporting graphics only.';
    return '';
  }
  const compressed = codec => codec === 'h264' || codec === 'hevc';
  const alphaOK = codec => codec === 'prores4444' || codec === 'png';
  function load(d) {
    d = { ...defaults, ...d };
    applySize(...size(d), !d.width);
    $('rate').value = canvas ? format.fps : d.rate === 'project' ? '' : exact[d.rate] || d.rate;
    $('codec').value = d.codec;
    $('color').value = d.color;
    $('quality').value = d.mbps ? 'custom' : d.quality;
    $('mbps').value = d.mbps || 40;
    $('alpha').value = d.graphics_only ? 'graphics' : d.alpha ? 'alpha' : 'opaque';
    update();
  }
  function current() {
    const codec = $('codec').value;
    const alpha = alphaOK(codec) && $('alpha').value !== 'opaque';
    const explicit = canvas || !following;
    const quality = compressed(codec) ? $('quality').value : 'high';
    const rate = $('rate').value.trim();
    return {
      ...defaults, codec, alpha, color: $('color').value, graphics_only: alpha && $('alpha').value === 'graphics',
      width: explicit ? +$('width').value : 0, height: explicit ? +$('height').value : 0,
      rate: exact[rate] || rate, quality: quality === 'custom' ? 'high' : quality,
      mbps: quality === 'custom' ? +$('mbps').value || -1 : 0
    };
  }
  function identity(d) {
    return [...size(d), +d.rate || format.fps, d.codec, d.color, d.mbps || d.quality, d.alpha, d.graphics_only].join('-');
  }
  function matching(d) {
    return choices.findIndex(p => identity(p) === identity(d) && !!d.width === !!p.width && !!p.rate === !!d.rate);
  }
  function populatePresets() {
    const [width, height] = pair(format.width / format.height, 2160);
    choices = [
      { name: 'Match canvas · H.264' },
      { name: '4K HDR · PQ', width, height, codec: 'hevc', color: 'pq' },
      { name: '4K HDR · HLG', width, height, codec: 'hevc', color: 'hlg' },
      { name: 'Vertical · 1080 × 1920', width: 1080, height: 1920 },
      { name: 'Editing master · ProRes 422 HQ', codec: 'prores422hq' },
      { name: 'Graphics · ProRes 4444', codec: 'prores4444', alpha: true, graphics_only: true }
    ].map(p => ({ ...defaults, ...p }));
    const options = [new Option('Custom', '-1')];
    options[0].disabled = true;
    for (const p of choices) options.push(new Option(p.name, options.length - 1));
    if (presets.length) {
      const group = document.createElement('optgroup');
      group.label = 'Saved in this project';
      for (const p of presets) {
        group.append(new Option(p.name, choices.length));
        choices.push(p);
      }
      options.push(group);
    }
    $('preset').replaceChildren(...options);
  }
  function update() {
    const d = current();
    const { codec, color, quality } = d;
    const [w, h] = size(d);
    const fps = +d.rate || format.fps;
    const invalid = !integer(+$('width').value) || !integer(+$('height').value) ?
      'Enter a width and height.' : validate(d);
    const isVideo = compressed(codec);
    const canHDR = codec !== 'h264' && codec !== 'png';
    $('color').disabled = !canHDR;
    $('color').options[0].textContent = codec === 'png' ? 'SDR · sRGB' : 'SDR · Rec. 709';
    show('qualityBox', isVideo);
    show('bitrateBox', isVideo && $('quality').value === 'custom');
    show('alphaBox', alphaOK(codec));
    for (const b of $('aspect').children) {
      const [x, y] = b.textContent.split(':').map(Number);
      b.setAttribute('aria-pressed', Math.abs(w - h * x / y) < 1.01);
    }
    for (const b of $('resolution').children) b.setAttribute('aria-pressed', Math.min(w,h) === +b.dataset.value);
    const r = clamp(w / h || 1, .06, 12);
    $('frame').style.width = Math.min($('summary').clientWidth - 54, 104 * r) + 'px';
    $('frame').style.aspectRatio = String(r);
    text('out', w + ' × ' + h);
    const seconds = (data.timeline?.total_ms || 0) / 1000;
    const details = [fps + ' fps' + (seconds ? '  ·  ' + Math.round(fps * seconds).toLocaleString() + ' frames' : '')];
    const hint = [];
    if (canvas) {
      text('info', 'Changes the size and timing of this project. Export settings can override them for each file.');
      text('match', 'Reset');
    } else {
      const match = matching(d);
      const selected = +$('preset').value;
      if (selected < 0 || !choices[selected] || identity(choices[selected]) !== identity(d) || !!choices[selected].width !== !!d.width)
        $('preset').value = match;
      show('removePreset', +$('preset').value >= choices.length - presets.length);
      details.push(codecs[codec] + '  ·  ' + color.toUpperCase() + (d.alpha ? ' + alpha' : ''));
      if (isVideo) {
        const bpp = { draft: .042, standard: .085, high: .16, maximum: .32 }[quality];
        const target = d.mbps || clamp(w * h * fps * bpp * (codec === 'hevc' ? .75 : 1) / 1e6, .5, 250);
        details.push(+target.toFixed(1) + ' Mbps' + (seconds ? '  ·  ≈ ' + Math.ceil(target * seconds / 8).toLocaleString() + ' MB' : ''));
      }
      if (!canHDR && codec === 'h264') hint.push('Choose HEVC or ProRes to enable HDR.');
      if (color !== 'sdr') hint.push('The editor previews SDR. Check HDR on a compatible display in QuickTime.');
      if (d.graphics_only) hint.push('Only Motion layers are exported. The background is transparent.');
      if (codec === 'png' || d.graphics_only) hint.push('No audio is included.');
      if (Math.abs(w * format.height / h - format.width) > 1) hint.push('Framing changes with the aspect ratio. Review it in Motion.');
      text('hint', hint.join(' '));
      const messages = [];
      const batch = queue.length ? queue : [d];
      if (data.native && batch.every(p => p.graphics_only) && data.unmade > 0) {
        const price = data.variable ? ' Provider charges vary.' : data.cents > 0 ? ' Estimated cost $' + (data.cents / 100).toFixed(2) + '.' : '';
        messages.push('Send to Resolve also makes all missing clips.' + price);
      }
      if (batch.some(p => !p.graphics_only)) {
        if (data.unmade > 0) {
          let note = data.unmade + (data.unmade === 1 ? ' clip will be made first' : ' clips will be made first');
          if (data.variable) note += '. Provider charges vary';
          else if (data.cents > 0) note += ' for about $' + (data.cents / 100).toFixed(2);
          messages.push(note + '.');
        }
        if (data.silent && batch.some(p => !p.graphics_only && p.codec !== 'png'))
          messages.push(data.silent + (data.silent === 1 ? ' unmade sound will be skipped.' : ' unmade sounds will be skipped.'));
      }
      if (data.busy) messages.push('Wait for the current job to finish before exporting.');
      text('info', messages.join(' '));
      const duplicate = queue.some(p => identity(p) === identity(d));
      $('add').disabled = !!invalid || queue.length >= 12 || duplicate;
      text('add', duplicate ? 'Added' : '+ Add');
      text('apply', queue.length ? 'Export batch (' + queue.length + ')' : 'Export');
      text('count', queue.length ? 'Batch · ' + queue.length + '/12' : 'Batch');
      text('explain', queue.length ? 'Only the listed versions will export.' : 'Add this version, then choose another size or format.');
      $('resolve').disabled = !!data.busy;
      $('save').disabled = $('newPreset').disabled = !!invalid;
      $('draft').disabled = !!invalid || !!data.busy;
      show('draft', !queue.length && !d.graphics_only && codec !== 'png');
    }
    text('spec', details.join('\n'));
    text('error', invalid);
    $('apply').disabled = !!invalid || (output && !!data.busy);
  }
  function paintQueue() {
    $('queue').replaceChildren();
    queue.forEach((d, i) => {
      const li = document.createElement('li');
      const name = document.createElement('button');
      name.className = 'bare';
      name.textContent = size(d).join(' × ') + ' · ' + (d.rate || format.fps) + ' fps';
      const detail = document.createElement('small');
      detail.textContent = codecs[d.codec] + ' · ' + d.color.toUpperCase() + (d.graphics_only ? ' · Graphics' :
        d.alpha ? ' · Alpha' : compressed(d.codec) ? ' · ' + (d.mbps ? d.mbps + ' Mbps' : d.quality) : '');
      name.append(detail);
      name.onclick = () => load(d);
      const remove = document.createElement('button');
      remove.textContent = '×';
      remove.setAttribute('aria-label', 'Remove version ' + (i + 1));
      remove.className = 'bare';
      remove.onclick = () => { queue.splice(i, 1); paintQueue(); };
      li.append(name, remove);
      $('queue').append(li);
    });
    update();
  }
  function naming(on) {
    show('naming', on);
    show('presetRow', !on);
    if (on) {
      $('presetName').value = '';
      $('presetName').focus();
    }
  }
  function setupSizing() {
    const rates = [24, 25, 30, 48, 50, 60, 120];
    if (output) rates.push(...fractions);
    $('rates').replaceChildren(...rates.sort((a, b) => a - b).map(n => new Option(n, n)));
    $('rate').placeholder = 'Project · ' + format.fps;
    for (const side of ['width', 'height']) {
      $(side).oninput = () => {
        following = false;
        if ($('lock').getAttribute('aria-pressed') === 'true' && +$(side).value > 0) {
          if (side === 'width') $('height').value = even(+$('width').value / ratio);
          else $('width').value = even(+$('height').value * ratio);
        }
        update();
      };
    }
    click('lock', () => {
      const on = $('lock').getAttribute('aria-pressed') !== 'true';
      $('lock').setAttribute('aria-pressed', on);
      if (on) ratio = +$('width').value / +$('height').value || 1;
    });
    click('match', () => { applySize(format.width, format.height, true); $('rate').value = canvas ? format.fps : ''; update(); });
    click('swap', () => { applySize(+$('height').value, +$('width').value); update(); });
    for (const b of $('aspect').children) b.onclick = () => {
      const [a, h] = b.textContent.split(':').map(Number);
      applySize(...pair(a / h, Math.min(...size(current())) || Math.min(format.width,format.height)));
      update();
    };
    for (const b of $('resolution').children) b.onclick = () => {
      applySize(...pair(+$('width').value / +$('height').value || ratio, +b.dataset.value));
      update();
    };
    for (const id of ['mbps','rate','quality','alpha','color']) $(id).oninput = update;
    $('codec').onchange = () => {
      if (['h264','png'].includes($('codec').value)) $('color').value = 'sdr';
      update();
    };
    $('preset').onchange = () => { const choice = choices[+$('preset').value]; if (choice) load(choice); };
    click('add', () => { queue.push(current()); paintQueue(); });
    click('newPreset', () => naming(true));
    click('back', () => naming(false));
    click('store', () => {
      const name = $('presetName').value.trim();
      if (!name) return text('error', 'Enter a name for this preset.');
      if (presets.some(p => p.name.toLowerCase() === name.toLowerCase())) return text('error', 'This name is already in use.');
      if (presets.length >= 48) return text('error', 'Delete an old preset to add another.');
      if ($('save').disabled) return;
      presets.push({ ...current(), name });
      populatePresets();
      $('preset').value = choices.length - 1;
      naming(false);
      update();
    });
    click('removePreset', () => {
      presets.splice(+$('preset').value - choices.length + presets.length, 1);
      populatePresets();
      update();
    });
    populatePresets();
    naming(false);
    load(canvas ? defaults : data.project.delivery);
  }


  // Each task chooses an authentication route and a model independently.
  // The offline menu is available before refresh and after catalog errors.
  const vendors = {
    zen: 'OpenCode Zen', anthropic: 'Anthropic', gemini: 'Google Gemini',
    openai: 'OpenAI', opencode: 'OpenCode CLI', auto: 'Automatic',
  };
  const envNames = { openai: 'OPENAI_API_KEY', anthropic: 'ANTHROPIC_API_KEY', gemini: 'GEMINI_API_KEY', zen: 'OPENCODE_API_KEY' };
  const texts = {
    gemini: ['gemini-4-neon', 'gemini-4-carbon', 'gemini-helium', 'gemini-3.8-flash'],
    anthropic: ['claude-sonnet-5-6', 'claude-haiku-5-5', 'claude-opus-5-6'],
    openai: ['gpt-6.3-astra', 'gpt-6.2-sol', 'gpt-5.4-mini', 'gpt-5.4-nano'],
  };
  texts.zen = ['gpt-5.4-mini', ...texts.anthropic, ...texts.gemini, ...texts.openai];
  const media = {
    images: {
      zen: ['gemini-nano-banana-3', 'gemini-nano-banana-2.1', 'gpt-image-2.5-sunburst', 'grok-imagine-image-2.0', 'minimax-h3-image', 'seedream-5.5'],
      openai: ['gpt-image-2.5-flare', 'gpt-image-2.5-sunburst'],
      gemini: ['gemini-3.1-flash-lite-image', 'gemini-nano-banana-3', 'gemini-nano-banana-2.1'],
    },
    videos: {
      zen: ['gemini-omni-1.2-flash', 'seedance-2.5', 'seedance-2.5-flash', 'veo-3.1', 'veo-3.1-fast', 'grok-imagine-video-1.5', 'grok-imagine-video-1.5-lite', 'minimax-h3-video', 'minimax-h3-highspeed', 'minimax-h3-lite'],
      gemini: ['gemini-omni-1.2-flash'],
    },
    voices: {
      zen: ['gemini-3.8-flash-tts', 'gemini-3.8-flash-lite-tts', 'grok-voice-tts-1.0', 'kokoro-82m', 'sonic-3', 'voxtral-tts-3'],
      openai: ['gpt-realtime-2.1-mini', 'gpt-realtime-2.1'],
      gemini: ['gemini-3.8-flash-tts', 'gemini-3.8-flash-lite-tts'],
    },
    captions: { zen: ['whisper-large-v3-turbo', 'whisper-large-v3'] },
    music: { gemini: ['lyria-4', 'lyria-3.5', 'lyria-3-clip-preview'] },
  };
  const textSources = ['zen', 'anthropic', 'gemini', 'openai'];
  const tasks = [
    ['active', 'Storyboard', textSources, 'text'],
    ['director', 'Director', ['auto', ...textSources, 'opencode'], 'text'],
    ['images', 'Still images', ['zen', 'gemini', 'openai'], 'images'],
    ['videos', 'Text to video', ['zen', 'gemini'], 'videos'],
    ['image_video', 'Image to video', ['auto', 'zen', 'gemini'], 'videos'],
    ['voices', 'Voiceover', ['zen', 'gemini', 'openai'], 'voices'],
    ['captions', 'Captions', ['zen'], 'captions'],
    ['music', 'Music', ['gemini'], 'music'],
  ];
  const kits = [
    { name: 'Quick Draft', reason: 'Use smaller text models and short preview takes to iterate on pacing.',
      picks: ['gpt-5.4-mini', 'claude-haiku-5-5', 'gemini-nano-banana-2.1', 'grok-imagine-video-1.5-lite', 'seedance-2.5-flash', 'gemini-3.8-flash-lite-tts', 'whisper-large-v3-turbo', 'lyria-3-clip-preview'] },
    { name: 'Product Demo', reason: 'Plan a walkthrough, animate a product still and keep narration clear.',
      picks: ['gemini-4-neon', 'claude-sonnet-5-6', 'gemini-nano-banana-3', 'gemini-omni-1.2-flash', 'seedance-2.5', 'gemini-3.8-flash-tts', 'whisper-large-v3-turbo', 'lyria-4'] },
    { name: 'Social Reel', reason: 'Favor quick hooks, short vertical clips and a tightly timed voice track.',
      picks: ['claude-sonnet-5-6', 'gpt-5.4-mini', 'gpt-image-2.5-sunburst', 'seedance-2.5-flash', 'grok-imagine-video-1.5', 'grok-voice-tts-1.0', 'whisper-large-v3-turbo', 'lyria-3-clip-preview'] },
    { name: 'Cinematic', reason: 'Plan more detailed scenes and use longer individual takes. Review provider rates first.',
      picks: ['claude-opus-5-6', 'gpt-6.3-astra', 'gemini-nano-banana-3', 'veo-3.1', 'seedance-2.5', 'gemini-3.8-flash-tts', 'whisper-large-v3', 'lyria-4'] },
  ];
  const names = { 'gemini-nano-banana-3': 'Nano Banana 3', 'gemini-nano-banana-2.1': 'Nano Banana 2.1',
    'gpt-image-2.5-sunburst': 'GPT Image 2.5 Sunburst', 'gpt-image-2.5-flare': 'GPT Image 2.5 Flare',
    'whisper-large-v3-turbo': 'Whisper Large v3 Turbo', 'whisper-large-v3': 'Whisper Large v3' };
  const displayName = id => names[id] || id;
  const validID = id => /^(?!sk[-_]|oc_|AIza|-)[\w.-]{1,160}$/i.test(id) && !id.includes('..');
  const validModel = (route, id) => route === 'opencode' ?
    id.length <= 160 && id.split('/').length === 2 && id.split('/').every(validID) : validID(id);
  const optionsFor = (task, route) => {
    if (route === 'opencode') return [provider.opencode_model, 'anthropic/claude-sonnet-5-6', 'openai/gpt-6.3-astra'].filter(Boolean);
    const type = task[3], live = catalogs.get(route);
    if (!live || live.error && !live.models?.length) return (type === 'text' ? texts : media[type])[route] || [];
    if (type === 'music') return live.models.filter(id => id.startsWith('lyria-'));
    if (type !== 'text') return live[type] || [];
    const nonText = new Set(['images','voices','videos','captions'].flatMap(key => live[key] || []));
    return live.models.filter(id => !nonText.has(id) && !id.startsWith('lyria-'));
  };
  let savedKits = [], catalogs = new Map(), statusByID = new Map(), refreshTimer, kitMessage = '';
  const linked = id => id === 'opencode' ? data.opencodeReady : statusByID.get(id) === 'ready';
  const getRoute = key => key === 'music' ? 'gemini' : key === 'captions' ? 'zen' :
    provider[key] || (key === 'director' || key === 'image_video' ? 'auto' : 'gemini');
  const keyFor = (key, id) => {
    if (key === 'active') return id === 'gemini' ? 'gemini_text_model' : id + '_model';
    if (key === 'director' || key === 'image_video') return key + '_model';
    if (key === 'music') return 'gemini_music_model';
    return id + '_' + key.slice(0, -1) + '_model';
  };
  function useRoute(task, id, model) {
    const key = task[0];
    if (key !== 'music' && key !== 'captions') provider[key] = id === 'auto' ? '' : id;
    const field = keyFor(key, id);
    if (id === 'auto') { provider[field] = ''; return; }
    provider[field] = model ?? optionsFor(task, id)[0] ?? '';
  }
  function validateMix() {
    const problems = [];
    for (const [key, title] of tasks) {
      const id = getRoute(key);
      if (id !== 'auto' && !validModel(id, provider[keyFor(key, id)] || '')) problems.push(title);
    }
    for (const [field, id] of Object.entries(provider)) {
      if (!field.endsWith('_model') || !id) continue;
      const owner = field === 'opencode_model' ? 'opencode' : field === 'director_model' ? provider.director : '';
      if (!validModel(owner, id) && !problems.length) problems.push(field.replaceAll('_', ' '));
    }
    $('apply').disabled = $('saveKit').disabled = !!problems.length;
    text('error', problems.length ? 'Enter a valid model ID for ' + problems.join(', ') + '. Store keys only in Settings.' : '');
  }
  function populateKits(selected = '') {
    const choices = [new Option('Custom mix', '')];
    kits.forEach((k, i) => choices.push(new Option(k.name, 'kit-' + i)));
    savedKits.forEach((k, i) => choices.push(new Option('My kit · ' + k.name, 'saved-' + i)));
    $('kit').replaceChildren(...choices);
    $('kit').value = selected;
    show('removeKit', selected.startsWith('saved-'));
  }
  function helpFor(task, id, selected) {
    const [key] = task;
    if (id === 'auto') {
      return key === 'director' ? 'Uses the storyboard provider and model.' : 'Uses the text-to-video model.';
    }
    if (id === 'opencode') return 'Uses your local OpenCode login and a provider/model ID.';
    const options = optionsFor(task, id);
    if (catalogs.has(id) && !catalogs.get(id).error && !options.includes(selected)) return 'Your saved choice was missing from the last refresh. Check access.';
    if (key === 'images') return 'Generate a still for a scene or the first frame of a video.';
    if (key === 'music') return 'Import a track for free. Generating music needs a separate Gemini key.';
    if (key === 'captions') return 'Transcribe exported audio for a timed SRT subtitle file.';
    if (key === 'image_video') return 'Animate a still as the first frame of a shot.';
    if (key === 'videos') return 'Generate a clip from a written prompt. Duration limits vary by model.';
    if (key === 'voices' && id === 'zen' && selected?.startsWith('gemini-')) return 'Zen reads only the script. Choose Google Gemini to apply delivery notes.';
    if (key === 'voices') return 'Select a speaker and delivery on the voice clip.';
    return key === 'active' ? 'Turn a brief or website into a shot list.' : 'Review pacing, rewrite copy and edit clips.';
  }
  function refreshHints() {
    const required = [...new Set(tasks.slice(0, 6).map(t => getRoute(t[0])))].filter(id => id !== 'auto');
    const missing = required.filter(id => !linked(id) && (statusByID.has(id) || id === 'opencode'));
    const keys = missing.map(id => envNames[id] || vendors[id]);
    text('keyHint', data.native ? (missing.length ? 'Set up in Settings · ' + missing.map(id => vendors[id]).join(', ') :
      'Manage keys in Settings. A refresh lists models without sending your project.') :
      'Manage keys in Crimson Settings' + (keys.length ? ' or configure ' + keys.join(', ') : '') + '.');
    text('kitReason', kitMessage || 'Choose a kit as a starting point, then change any model.');
    validateMix();
  }
  function markCustom() {
    kitMessage = '';
    $('kit').value = '';
    show('removeKit', false);
  }
  function renderModels() {
    $('modelRows').replaceChildren();
    for (const task of tasks) {
      const [key, title, routes] = task;
      const row = document.createElement('div');
      row.className = 'modelRow';
      const label = document.createElement('label');
      label.textContent = title;
      label.htmlFor = key;
      const source = document.createElement('select');
      source.id = key;
      source.setAttribute('aria-label', title + ' provider');
      const route = getRoute(key);
      const order = id => id === 'auto' ? 0 : linked(id) ? 1 : 2;
      for (const id of [...routes].sort((a,b) => order(a) - order(b))) {
        const status = id !== 'auto' && !linked(id) && statusByID.has(id) ? ' · key needed' : '';
        source.add(new Option(vendors[id] + status, id));
      }
      source.value = route;
      source.disabled = routes.length === 1;
      const select = document.createElement('select');
      select.id = key === 'active' ? 'model' : key + 'Model';
      select.setAttribute('aria-label', title + ' model');
      const custom = document.createElement('input');
      Object.assign(custom, { hidden: true, type: 'text', spellcheck: false, autocomplete: 'off', maxLength: 160,
        id: key + 'Custom', placeholder: route === 'opencode' ? 'provider/model' : 'Model ID' });
      custom.setAttribute('aria-label', title + ' custom model ID');
      const field = keyFor(key, route);
      const initial = provider[field];
      const note = document.createElement('p');
      note.className = 'advice';
      const explain = () => { note.textContent = helpFor(task, route, provider[field]); };
      source.onchange = () => {
        const next = source.value;
        if (!validModel(route, provider[field] || '')) {
          if (initial && validModel(route, initial)) provider[field] = initial;
          else delete provider[field];
        }
        const separate = key === 'director' || key === 'image_video';
        const preset = next === 'opencode' ? provider.opencode_model :
          (separate ? undefined : provider[keyFor(key, next)]);
        useRoute(task, next, preset);
        markCustom();
        renderModels();
        $(key).focus();
      };
      if (route === 'auto') {
        const parent = key === 'director' ? 'active' : 'videos';
        const inherited = provider[keyFor(parent, getRoute(parent))];
        select.add(new Option(displayName(inherited || 'Automatic'), ''));
        select.disabled = true;
        provider[field] = '';
      } else {
        const options = [...new Set(optionsFor(task, route))].filter(id => validModel(route, id));
        if (!provider[field]) provider[field] = options[0] || '';
        const pick = provider[field];
        const addModel = id => {
          const option = new Option(displayName(id), id);
          option.title = id;
          select.add(option);
        };
        if (pick && validModel(route, pick) && !options.includes(pick)) addModel(pick);
        options.forEach(addModel);
        select.add(new Option('Custom model ID…', ''));
        select.value = validModel(route, pick) ? pick : '';
        select.title = select.value;
        custom.hidden = !!select.value;
        const choose = () => {
          custom.hidden = !!select.value;
          if (!custom.hidden) custom.focus();
          const value = select.value || custom.value.trim();
          provider[field] = validModel(route, value) ? value : '';
          const inherited = key === 'videos' ? 'image_video' : key === 'active' ? 'director' : '';
          if (inherited && getRoute(inherited) === 'auto') {
            $(inherited + 'Model').options[0].textContent = displayName(provider[field]) || 'Automatic';
          }
          select.title = provider[field];
          markCustom();
          if (custom.hidden && ((key === 'active' && !provider.director) || (key === 'videos' && !provider.image_video))) {
            renderModels();
            $(select.id).focus();
          } else {
            explain();
            refreshHints();
          }
        };
        select.onchange = choose;
        custom.oninput = choose;
      }
      explain();
      row.append(label, source, select, custom, note);
      $('modelRows').append(row);
    }
    refreshHints();
  }
  function applyKit(selection) {
    if (!selection) { markCustom(); refreshHints(); return; }
    const [kind, n] = selection.split('-');
    if (kind === 'saved') {
      provider = { ...savedKits[n].provider };
      kitMessage = 'Saved on this device. The kit contains model choices only.';
    } else {
      const kit = kits[n];
      let kept = 0;
      tasks.forEach((task, i) => {
        const [key,,routes] = task;
        const model = kit.picks[i];
        // Keep an existing connected route and respect account restrictions.
        const choices = [...new Set([getRoute(key), ...routes])].filter(id =>
          id !== 'auto' && id !== 'opencode' && routes.includes(id));
        const ready = choices.filter(linked);
        const candidates = ready.length ? ready : choices;
        const chosen = candidates.find(id => optionsFor(task, id).includes(model));
        if (chosen) useRoute(task, chosen, model);
        else if (ready.length && !linked(getRoute(key))) {
          const fallback = ready.find(id => optionsFor(task, id).length);
          if (fallback) useRoute(task, fallback);
          kept++;
        } else kept++;
      });
      kitMessage = kit.reason + (kept ? ' Some tasks keep compatible alternatives.' : '');
    }
    populateKits(selection);
    renderModels();
  }
  function allZen() {
    const unavailable = [];
    tasks.forEach((task, i) => {
      const [key, label, routes] = task;
      if (!routes.includes('zen')) return;
      const options = optionsFor(task, 'zen');
      const current = provider[keyFor(key, getRoute(key))];
      const pick = [current, kits[1].picks[i], ...options].find(id => options.includes(id));
      if (pick) useRoute(task, 'zen', pick); else unavailable.push(label);
    });
    markCustom();
    kitMessage = unavailable.length ? 'No Zen model found for ' + unavailable.join(', ') + '.' :
      'One Zen key for all tasks except music. Import music or use a Gemini key.';
    renderModels();
  }
  function onModels(rows = [], error = '') {
    clearTimeout(refreshTimer);
    $('refreshModels').disabled = false;
    text('refreshModels', 'Refresh models');
    const summaries = [];
    for (const row of rows) {
      if (!Object.hasOwn(vendors, row.id) || !Array.isArray(row.models)) continue;
      if (!row.error || !catalogs.has(row.id)) catalogs.set(row.id, row);
      if (!row.error) statusByID.set(row.id, 'ready');
      summaries.push(vendors[row.id] + (row.error ? ' · ' + row.error : ' · ' + row.models.length + ' models'));
    }
    $('catalogStatus').dataset.error = String(!!error || rows.some(row => row.error));
    text('catalogStatus', error || summaries.join('   /   ') || 'No linked keys found. Add a key in Settings.');
    const drafts = [...document.querySelectorAll('#modelRows input:not([hidden])')].map(el => [el.id, el.value]);
    renderModels();
    for (const [id, value] of drafts) {
      const input = $(id);
      input.value = value;
      input.hidden = false;
      input.previousElementSibling.value = '';
      const key = id.slice(0, -6);
      const route = getRoute(key);
      provider[keyFor(key, route)] = validModel(route, value.trim()) ? value.trim() : '';
    }
    validateMix();
  }
  function discover(onlyZen = false) {
    if ($('refreshModels').disabled) return;
    $('refreshModels').disabled = true;
    text('refreshModels', 'Checking models…');
    refreshTimer = setTimeout(() => onModels([], 'Catalog refresh timed out. You can still use saved models.'), 45000);
    send(onlyZen ? { type: 'models', provider: 'zen' } : { type: 'models' });
  }
  function setupModels() {
    catalogs = new Map();
    statusByID = new Map((data.providers || []).map(p => [p.id,p.status]));
    savedKits = [...(data.kits || [])];
    if (!data.native) {
      try { savedKits = JSON.parse(localStorage.getItem('crimson.kits.v1') || '[]'); } catch { savedKits = []; }
    }
    if (!Array.isArray(savedKits)) savedKits = [];
    kitMessage = '';
    populateKits();
    $('kit').onchange = event => applyKit(event.target.value);
    $('defaults').checked = false;
    show('defaultsBox', data.native && !data.home);
    click('allZen', allZen);
    click('refreshModels', () => discover());
    click('saveKit', () => { show('nameKit', true); $('kitName').value = ''; $('kitName').focus(); });
    click('cancelKit', () => { show('nameKit', false); refreshHints(); });
    click('storeKit', () => {
      const name = $('kitName').value.trim();
      if (!name || savedKits.length >= 32 || /^(?:sk[-_]|oc_|AIza)/i.test(name) ||
          [...savedKits,...kits].some(k => k.name.toLowerCase() === name.toLowerCase())) {
        text('error', 'Use a unique kit name. You can save up to 32 kits.'); return;
      }
      if ($('apply').disabled) return;
      savedKits = [...savedKits, { name, provider: { ...provider } }];
      populateKits('saved-' + (savedKits.length - 1));
      show('nameKit', false);
      kitMessage = 'Click Save to keep this kit on this device.';
      refreshHints();
    });
    click('removeKit', () => {
      if (!$('kit').value.startsWith('saved-')) return;
      const index = Number($('kit').value.split('-')[1]);
      savedKits = savedKits.filter((_,i) => index !== i);
      populateKits();
      kitMessage = 'Click Save to remove this kit, or Cancel to keep it.';
      refreshHints();
    });
    $('kitName').onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); $('storeKit').click(); } };
    renderModels();
    // Opening model choices refreshes only the linked Zen catalog.
    if (data.native && linked('zen')) discover(true);
  }
  function reviewTime(ms) {
    const two = n => String(n).padStart(2, '0');
    return two(Math.floor(ms / 60000)) + ':' + two(Math.floor(ms / 1000) % 60) + '.' + String(ms % 1000).padStart(3, '0');
  }

  function showReviews(reviews) {
    const list = $('reviewFiles');
    list.replaceChildren();
    const reports = Array.isArray(reviews) ? reviews : [];
    show('review', reports.length > 0);
    if (!reports.length) return;
    const count = reports.reduce((n, r) => n + r.notes.length, 0);
    const status = count ? count + (count === 1 ? ' moment to check' : ' moments to check')
      : reports.some(r => r.error || r.truncated) ? 'Checks incomplete' : 'No issues spotted';
    text('reviewTitle', 'Last export · ' + status);
    $('review').open = count > 0 || reports.some(r => r.error || r.truncated);
    for (const report of reports) {
      const heading = document.createElement('h3');
      heading.textContent = report.name;
      const info = document.createElement('p');
      info.textContent = report.error || report.summary + (report.has_audio ? '' : ' No audio track.');
      list.append(heading, info);
      for (const note of report.notes) {
        const row = document.createElement('button');
        row.className = 'review-note bare';
        const range = document.createElement('span');
        range.textContent = reviewTime(note.at_ms) + ' – ' + reviewTime(note.end_ms);
        const label = document.createElement('span');
        label.textContent = note.text;
        row.title = data.native ? 'Go to this time on the timeline' : 'Go to this time in the last export';
        row.append(range, label);
        row.onclick = () => send({ type: 'reviewAt', project_id: data.project.id, report: report.name, at_ms: note.at_ms });
        list.append(row);
      }
    }
  }

  function open(payload) {
    data = payload;
    format = { width: 1920, height: 1080, fps: 30, ...data.project.format };
    output = data.kind === 'output';
    canvas = data.kind === 'canvas';
    const models = data.kind === 'providers';
    provider = { ...data.project.provider };
    presets = (data.project.presets || []).map(p => ({ ...defaults, ...p }));
    queue = [];
    $('layout').className = data.kind;
    text('title', models ? (data.home ? 'Default models' : 'Models') : canvas ? 'Canvas' : 'Export');
    text('project', data.home ? 'For new projects' : data.project.name);
    text('apply', models ? 'Save' : canvas ? 'Apply' : 'Export');
    text('info', '');
    show('models', models);
    show('sizes', !models);
    show('summary', !models);
    for (const id of ['presetRow', 'encode', 'codecBox', 'batch', 'save', 'draft']) show(id, output);
    show('resolve', output && data.native);
    show('subtitles', output && data.native);
    showReviews(output && data.project.exports?.reviews);
    if (output && data.native) {
      const last = data.project.exports || {};
      const video = last.master_mp4 || '';
      const hasVideo = /\.(mp4|mov|m4v)$/i.test(video);
      $('subtitles').open = false;
      $('captionLayers').checked = false;
      $('transcribe').disabled = data.busy || !hasVideo;
      $('exportSRT').disabled = data.busy || !data.captionCount;
      show('showSRT', !!last.subtitles);
      show('showXML', !!last.fcpxml_path);
      const model = data.project.provider?.zen_caption_model || 'whisper-large-v3-turbo';
      text('audioNotice', hasVideo ?
        'Transcribe the audio from ' + video.split('/').pop() + ' with ' + displayName(model) + '. Only audio goes to OpenCode Zen. Provider charges apply.' :
        'Export an MP4 or MOV with audio to enable paid transcription through Zen.');
      click('transcribe', () => send({ type: 'transcribe', layers: $('captionLayers').checked }));
      click('showXML', () => send({ type: 'xml' }));
      click('showSRT', () => send({ type: 'subtitles' }));
      click('exportSRT', () => send({ type: 'srt' }));
    }
    show('lastRow', output && data.native && !!data.project.exports?.master_mp4);
    $('copyExports').disabled = !!data.busy;
    $('copyExports').title = 'Copy the last batch, captions and timeline files to a new folder';
    click('copyExports', () => { $('copyExports').disabled = true; send({ type: 'copyExports' }); });
    show('sheet', !!data.project.exports?.contact_sheet && data.project.exports.contact_sheet !== data.project.exports.master_mp4);
    if (models) {
      setupModels();
    } else {
      setupSizing();
      show('presetRow', output);
      $('queue').replaceChildren();
    }
  }
  function finish(type) {
    if (canvas) {
      const d = current();
      send({ type: 'canvas', width: d.width, height: d.height, fps: +d.rate || format.fps });
    } else if (output) {
      const delivery = current();
      const draft = { ...defaults, codec: 'h264', quality: 'draft', rate: String(Math.min(format.fps, 30)) };
      [draft.width, draft.height] = pair(format.width / format.height, Math.min(720, format.width, format.height));
      if (draft.width > 4096 || draft.height > 4096) {
        const scale = 4096 / Math.max(draft.width, draft.height);
        draft.width = Math.max(64,even(draft.width * scale));
        draft.height = Math.max(64,even(draft.height * scale));
      }
      const deliveries = type === 'draft' ? [draft] : queue.length ? queue : [delivery];
      send({ type, delivery, presets, deliveries });
    } else {
      validateMix();
      if ($('apply').disabled) return;
      if (!data.native) {
        try { localStorage.setItem('crimson.kits.v1', JSON.stringify(savedKits)); }
        catch { if (savedKits.length) { text('error', 'Browser storage could not save this kit.'); return; } }
      }
      send({ type: 'providers', provider, defaults: $('defaults').checked, kits: savedKits });
    }
  }
  for (const id of ['cancel','last','reveal','sheet','resolve']) click(id, () => send({ type: id }));
  for (const id of ['save','draft','apply']) click(id, () => finish(id === 'apply' ? 'export' : id));
  $('draft').title = 'Review copy at up to 720p and 30 fps, H.264 SDR';
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      event.preventDefault();
      if (!$('naming').hidden) naming(false);
      else $('cancel').click();
    }
    if (event.key === 'Enter' && event.target === $('presetName')) $('store').click();
  });
  if (!navigator.platform.startsWith('Mac')) $('reveal').textContent = navigator.platform.startsWith('Win') ? 'Show in Explorer' : 'Show in folder';
  window.addEventListener('resize', () => { if (canvas || output) update(); });
  window.CrimsonOutput = { open, onModels, onCopy: (message, error) => {
    $('copyExports').disabled = false;
    text('error', error || '');
    if (message) text('info', message);
  } };
  send({ type: 'ready' });
})();
