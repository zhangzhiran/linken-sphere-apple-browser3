const i18nBarNames = new Set([
  'Bookmarks bar', // en
  '书签栏',        // zh-CN
  'ブックマーク バー', // ja
  'Barra de favoritos', // es/pt
  'Barre de favoris' // fr
]);

async function getBarNode() {
  const tree = await chrome.bookmarks.getTree();
  if (!Array.isArray(tree) || !tree.length) return null;
  const root = tree[0];
  const children = root.children || [];
  // Prefer localized "Bookmarks bar"
  for (const n of children) {
    if (i18nBarNames.has(n.title)) return n;
  }
  // Fallback: first child
  return children[0] || null;
}

function normalizeUrl(u) {
  if (!u || typeof u !== 'string') return '';
  u = u.trim();
  if (!u) return '';
  if (/^https?:\/\//i.test(u)) return u;
  return 'https://' + u;
}

async function collectExistingUrls(node, acc) {
  if (!node) return;
  if (node.url) acc.add(node.url);
  const ch = node.children || [];
  for (const c of ch) await collectExistingUrls(c, acc);
}

async function addBookmarks(urls, folderName) {
  const bar = await getBarNode();
  if (!bar) throw new Error('Cannot find bookmarks bar root');

  // Ensure folder
  let targetFolder = null;
  for (const ch of bar.children || []) {
    if (!ch) continue;
    if (!ch.url && ch.title === folderName) { targetFolder = ch; break; }
  }
  if (!targetFolder) {
    targetFolder = await chrome.bookmarks.create({ parentId: bar.id, title: folderName });
  }

  // Dedup using existing URLs
  const existing = new Set();
  await collectExistingUrls(targetFolder, existing);

  let added = 0;
  for (const raw of urls) {
    const u = normalizeUrl(raw);
    if (!u || existing.has(u)) continue;
    await chrome.bookmarks.create({ parentId: targetFolder.id, title: u, url: u });
    existing.add(u);
    added++;
  }
  return added;
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  (async () => {
    try {
      if (!msg || msg.type !== 'ADD_BOOKMARKS') return;
      const urls = Array.isArray(msg.urls) ? msg.urls : [];
      const folderName = String(msg.folderName || 'Auto Bookmarks');
      const added = await addBookmarks(urls, folderName);
      sendResponse({ ok: true, added });
    } catch (e) {
      sendResponse({ ok: false, error: String(e) });
    }
  })();
  return true; // async
});

