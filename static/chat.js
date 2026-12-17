'use strict';

const $ = selector => document.querySelector(selector);
const clone = id => $(id).content.firstElementChild.cloneNode(true);
const mobile = matchMedia('(max-width: 960px)');
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
const workspace = $('#scroll');
const welcome = $('#welcome');
const messages = $('#messageFormeight');
const form = $('#messageArea');
const input = $('#text');
let pending = null;

// The drawer takes focus only on narrow screens.
function setDrawer(open) {
  document.body.classList.toggle('drawer', open);
  $('#sidebar').inert = mobile.matches && !open;
  $('main').inert = open;
  $('#menu').setAttribute('aria-expanded', String(open));
  if (open) $('#close-menu').focus();
}

function closeDrawer() {
  if (!document.body.classList.contains('drawer')) return;
  setDrawer(false);
  $('#menu').focus();
}

setDrawer(false);
mobile.addEventListener('change', () => setDrawer(false));
$('#menu').onclick = () => setDrawer(true);
$('#close-menu').onclick = $('#shade').onclick = closeDrawer;
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !$('dialog').open) closeDrawer();
});
$('#collapse').onclick = event => {
  const compact = document.body.classList.toggle('compact');
  const button = event.currentTarget;
  button.setAttribute('aria-expanded', String(!compact));
  button.title = compact ? 'Expand sidebar' : 'Collapse sidebar';
  button.setAttribute('aria-label', button.title);
};

const dialog = $('dialog');
for (const button of document.querySelectorAll('[data-dialog]')) {
  button.onclick = () => {
    $('#dialog-title').textContent = button.getAttribute('aria-label');
    for (const panel of dialog.querySelectorAll('div')) {
      panel.hidden = panel.id !== button.dataset.dialog;
    }
    dialog.showModal();
  };
}

const root = document.documentElement;
const theme = $('#theme');
theme.setAttribute('aria-checked', String(root.dataset.theme === 'dark'));
theme.onclick = () => {
  const dark = root.dataset.theme !== 'dark';
  root.dataset.theme = dark ? 'dark' : 'light';
  theme.setAttribute('aria-checked', String(dark));
  try { localStorage.setItem('medora-theme', root.dataset.theme); } catch {}
};

function distanceToEnd() {
  return workspace.scrollHeight - workspace.scrollTop - workspace.clientHeight;
}

function updateLatest() {
  $('#latest').hidden = messages.hidden || distanceToEnd() < 80;
}

function scrollToEnd() {
  workspace.scrollTo({ top: workspace.scrollHeight, behavior: reducedMotion.matches ? 'instant' : 'smooth' });
}

workspace.addEventListener('scroll', updateLatest, { passive: true });
new ResizeObserver(updateLatest).observe(workspace);
new ResizeObserver(updateLatest).observe(messages);
$('#latest').onclick = scrollToEnd;
$('#current-chat').onclick = () => {
  closeDrawer();
  if (messages.hidden) workspace.scrollTop = 0;
  else scrollToEnd();
  input.focus({ preventScroll: true });
};

function updateComposer() {
  input.style.height = 'auto';
  input.style.height = input.scrollHeight + 'px';
  $('#send').disabled = !!pending || !input.value.trim();
}

window.addEventListener('resize', updateComposer);
// iOS may shrink only the visual viewport while the keyboard is open.
if (window.visualViewport) {
  const view = window.visualViewport;
  function fitKeyboard() {
    if (view.scale !== 1) return;
    document.body.style.height = view.height + 'px';
    window.scrollTo(0, 0);
  }
  view.addEventListener('resize', fitKeyboard);
  fitKeyboard();
}

input.addEventListener('input', updateComposer);
input.addEventListener('keydown', event => {
  if (event.key !== 'Enter' || event.shiftKey || event.isComposing || event.keyCode === 229) return;
  event.preventDefault();
  if (!event.repeat && !pending && input.value.trim()) form.requestSubmit();
});
for (const card of document.querySelectorAll('.suggestion')) {
  card.onclick = () => {
    input.value = card.querySelector('.question').textContent;
    updateComposer();
    input.focus();
  };
}

$('#new-chat').onclick = () => {
  closeDrawer();
  pending?.abort();
  pending = null;
  messages.replaceChildren();
  messages.hidden = true;
  welcome.hidden = false;
  workspace.scrollTop = 0;
  input.value = '';
  updateComposer();
  input.focus({ preventScroll: true });
};

// Flask returns escaped text inside a small HTML vocabulary. Parse in an
// inert template, then rebuild the allowed elements without any attributes.
const allowed = new Set('p h1 h2 h3 h4 h5 h6 ul ol li strong b em i a br table thead tbody tfoot tr th td'.split(' '));
function appendSafe(parent, source) {
  for (const node of source.childNodes) {
    if (node.nodeType === Node.TEXT_NODE) {
      parent.append(node.data);
      continue;
    }
    const tag = node.localName;
    if (!allowed.has(tag)) continue;
    const element = document.createElement(tag);
    if (tag === 'a') {
      try {
        const url = new URL(node.getAttribute('href'));
        if (url.protocol === 'https:' && !url.username && !url.password) {
          element.href = url.href;
          element.target = '_blank';
          element.rel = 'noopener noreferrer';
        }
      } catch { /* Keep the link label as text. */ }
    }
    appendSafe(element, node);
    parent.append(element);
  }
}

function readAnswer(html) {
  const inert = document.createElement('template');
  inert.innerHTML = html;
  const source = inert.content.querySelector('div.answer-content');
  if (!source) throw new Error('Unexpected response');
  const content = document.createElement('div');
  content.className = 'answer-content';
  appendSafe(content, source);
  if (!content.textContent.trim()) throw new Error('Empty response');
  return content;
}

function addSources(article, content) {
  const list = content.lastElementChild;
  const heading = list?.previousElementSibling;
  if (!list?.matches('ul') || !list.children.length ||
      !heading?.matches('h6') || heading.textContent.trim() !== 'Sources') return;

  const details = clone('#sources');
  heading.remove();
  details.append(list);
  for (const link of list.querySelectorAll('a[href]')) {
    const domain = document.createElement('small');
    domain.textContent = link.hostname;
    link.append(clone('#external'), domain);
  }
  article.append(details);
}

function createCopyButton(content) {
  // Capture the entire answer before collapsing references, including URLs.
  const text = Array.from(content.children, block => {
    if (!block.matches('ul, ol')) return block.innerText;
    return Array.from(block.children, (row, index) => {
      const link = row.querySelector('a[href]');
      const prefix = block.matches('ol') ? (index + 1) + '. ' : '• ';
      return prefix + row.innerText + (link ? ' ' + link.href : '');
    }).join('\n');
  }).join('\n\n');
  const button = clone('#copy');
  const label = button.querySelector('span');
  let reset;
  button.onclick = async () => {
    clearTimeout(reset);
    try {
      await navigator.clipboard.writeText(text);
      button.classList.add('copied');
      label.textContent = 'Copied';
    } catch {
      label.textContent = 'Copy unavailable. Select the text to copy.';
    }
    reset = setTimeout(() => {
      button.classList.remove('copied');
      label.textContent = 'Copy response';
    }, 2000);
  };
  return button;
}

async function requestAnswer(question, signal) {
  // Match $.ajax({ data: { msg: rawText }, type: 'POST', url: '/get' }).
  const response = await fetch(form.action, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
      'X-Requested-With': 'XMLHttpRequest'
    },
    body: 'msg=' + encodeURIComponent(question).replace(/%20/g, '+'),
    signal
  });
  if (response.status === 400) return { error: await response.text() };
  if (!response.ok) throw new Error('Request failed');
  return { content: readAnswer(await response.text()) };
}

form.addEventListener('submit', async event => {
  event.preventDefault();
  const question = input.value;
  if (pending || !question.trim()) return;

  const request = new AbortController();
  pending = request;
  const user = document.createElement('p');
  user.className = 'user';
  user.textContent = question;
  const loading = clone('#assistant');
  loading.append(clone('#loading'));
  welcome.hidden = true;
  messages.hidden = false;
  messages.append(user, loading);
  input.value = '';
  updateComposer();
  input.focus({ preventScroll: true });
  scrollToEnd();

  let result;
  try {
    result = await requestAnswer(question, request.signal);
  } catch {
    result = { error: 'The service is unavailable. Please try again.' };
  }
  // A reset can happen while either the request or its body is in flight.
  if (request !== pending) return;
  pending = null;
  updateComposer();
  const follow = distanceToEnd() < 80;
  const article = clone('#assistant');
  if (result.content) {
    article.append(result.content);
    const copy = createCopyButton(result.content);
    addSources(article, result.content);
    article.append(copy);
  } else {
    const error = document.createElement('p');
    error.className = 'error';
    error.setAttribute('role', 'alert');
    error.textContent = result.error;
    article.append(error);
  }
  loading.replaceWith(article);
  if (follow) article.scrollIntoView({ block: 'nearest', behavior: reducedMotion.matches ? 'instant' : 'smooth' });
});
