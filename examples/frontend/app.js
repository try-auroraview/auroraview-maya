async function refresh() {
  const status = document.querySelector('#status');
  try {
    const selection = await window.auroraview.call('api.selection');
    const summary = await window.auroraview.call('tools.summarize', {count: selection.length});
    document.querySelector('#summary').textContent = summary;
    const list = document.querySelector('#selection');
    list.replaceChildren(...selection.map(name => {
      const item = document.createElement('li');
      item.textContent = name;
      return item;
    }));
    status.textContent = 'Connected · Maya UI thread · Local assets';
    document.body.dataset.ready = 'true';
  } catch (error) {
    status.textContent = String(error);
  }
}

function start() {
  document.querySelector('#refresh').addEventListener('click', refresh);
  refresh();
}

if (window.auroraview) start();
else window.addEventListener('auroraviewready', start, {once: true});
