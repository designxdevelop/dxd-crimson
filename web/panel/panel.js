'use strict';

// Around the Motion and Export pages on Linux and Windows, where Crimson opens them in a browser window. It carries what
// they say to the app (native/port/panel.c) and back. The pages themselves are the ones the Mac shows.
(async () => {
  const frame = document.querySelector('iframe');
  const post = async (where, message) => (await fetch(where, { method: 'POST', body: JSON.stringify(message) })).json();
  let news = null, editor = null;

  function end() {
    news?.close();
    window.removeEventListener('beforeunload', ask);
    frame.remove();
    document.querySelector('p').hidden = false;
    window.close(); // a tab that people opened stays, and says so
  }
  const ask = e => { if (editor?.changed?.()) e.preventDefault(); };

  const { page, title, payload } = await post('hello', {}).catch(() => ({}));
  if (!page) { end(); return; }
  document.title = title + ' – Crimson';
  const say = message => post('say?' + page, message).then(hear, end); // no answer: Crimson is closed

  function hear(message) {
    if (message.type === 'close') end();
    else if (message.type === 'cancel') editor.cancel();
    else if (message.type === 'copied') editor.onCopy(message.data?.message || '', message.data?.error || message.error || '');
    else if (message.type === 'catalog') editor.onModels(message.data.catalog, message.data.error);
    else if (message.type) editor.receive(message);
  }

  window.addEventListener('message', e => {
    if (e.source !== frame.contentWindow || e.origin !== location.origin || !e.data) return;
    if (e.data.type !== 'ready') { say(e.data); return; }
    editor = frame.contentWindow.CrimsonMotion || frame.contentWindow.CrimsonOutput;
    editor.open(payload);
    // "Keep editing" also calls off a quit that asked.
    frame.contentDocument.getElementById('discard')?.addEventListener('close', () => say({ type: 'stay' }));
    news = new EventSource('hear?' + page);
    news.onmessage = event => hear(JSON.parse(event.data));
    news.onerror = () => say({ type: 'still there' }); // it tries again by itself while the app is there
  });
  window.addEventListener('beforeunload', ask);
  window.addEventListener('pagehide', () => navigator.sendBeacon('say?' + page, '{"type":"bye"}'));
  // As in the app itself: no menu of a browser, except where people write.
  frame.addEventListener('load', () => frame.contentWindow.addEventListener('contextmenu', e => {
    if (!e.target.closest('input,textarea')) e.preventDefault();
  }));

  // Any other size is up to the desktop: one that lays windows out side by side means it.
  if (outerWidth > screen.availWidth || outerHeight > screen.availHeight) {
    window.resizeTo(Math.min(outerWidth, screen.availWidth), Math.min(outerHeight, screen.availHeight));
  }
  frame.title = title;
  frame.src = (payload.kind === 'motion' ? 'motion' : 'output') + '/index.html';
  frame.hidden = false;
})();
