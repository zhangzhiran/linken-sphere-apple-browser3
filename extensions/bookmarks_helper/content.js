// Receives window messages from the page and forwards to background
window.addEventListener('message', (event) => {
  try {
    const data = event && event.data;
    if (!data || typeof data !== 'object') return;
    if (data.__lsbm !== true) return; // namespace flag
    // data: { token, type: 'ADD_BOOKMARKS', urls: [], folderName: '...' }
    chrome.runtime.sendMessage(data, (resp) => {
      try {
        window.postMessage({ __lsbmAck: true, token: data.token, resp }, '*');
      } catch (e) {}
    });
  } catch (e) {
    // noop
  }
}, false);
