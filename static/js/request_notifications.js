const notificationPanel = document.querySelector('[data-notifications-url]');
const notificationCount = document.querySelector('[data-unread-badge]');
const requestDialog = document.querySelector('[data-request-dialog]');
const conversation = requestDialog.querySelector('[data-dialog-conversation]');
const dialogStatus = requestDialog.querySelector('[data-dialog-status]');
const replyForm = requestDialog.querySelector('[data-dialog-reply]');
const replyInput = replyForm.elements.comment_text;
const sendButton = replyForm.querySelector('button[type="submit"]');
let openRequest;
let opener;
let notificationHtml;

async function fetchFragment(url, options) {
    const response = await fetch(url, {cache: 'no-store', redirect: 'error', ...options});
    if (!response.ok) throw new Error('Unable to load request updates');
    return (await response.text()).trim();
}

function showDialogStatus(message) {
    dialogStatus.textContent = message;
    dialogStatus.hidden = !message;
}

async function markConversationRead(request) {
    if (document.hidden || request.readPending) return;
    const marker = conversation.querySelector('[data-read-url]');
    if (!marker) return;
    const {readUrl, requestStatus, lastCommentId} = marker.dataset;
    const version = `${requestStatus}:${lastCommentId}`;
    if (request.readVersion === version) return;

    request.readPending = true;
    try {
        await fetchFragment(readUrl, {
            method: 'POST',
            body: new URLSearchParams({status: requestStatus, last_comment_id: lastCommentId})
        });
        request.readVersion = version;
        refreshNotificationList();
    } catch {
        // Retry after loading the current conversation if a newer update arrived.
    } finally {
        request.readPending = false;
    }
}

async function refreshConversation(request, body) {
    if (request.busy) return;
    request.busy = true;
    const sending = Boolean(body);

    try {
        request.pending = fetchFragment(request.url, sending ? {method: 'POST', body} : {});
        const html = await request.pending;
        if (openRequest !== request) return;

        if (request.html !== html) {
            const atBottom = conversation.scrollHeight - conversation.scrollTop - conversation.clientHeight < 32;
            conversation.innerHTML = html;
            if (!request.html || sending || atBottom) conversation.scrollTop = conversation.scrollHeight;
            request.html = html;
        }
        if (sending) replyForm.reset();
        replyForm.hidden = false;
        showDialogStatus('');
        markConversationRead(request);
    } catch {
        if (openRequest === request && (sending || !request.html)) {
            showDialogStatus(sending ? 'Could not send the message. Please try again.' : 'Could not load this request. Retrying shortly.');
        }
    } finally {
        request.busy = false;
    }
}

notificationPanel.addEventListener('click', event => {
    const link = event.target.closest('[data-request-notification]');
    if (!link || !requestDialog.showModal || event.button !== 0 ||
        event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
    event.preventDefault();

    const url = new URL(link.href);
    url.searchParams.set('view', 'conversation');
    openRequest = {url, html: '', busy: false};
    opener = link;
    conversation.replaceChildren();
    replyForm.reset();
    replyForm.hidden = true;
    sendButton.disabled = false;
    replyInput.readOnly = false;
    showDialogStatus('Loading request…');
    requestDialog.showModal();
    refreshConversation(openRequest);
});

replyForm.addEventListener('submit', async event => {
    event.preventDefault();
    if (!openRequest || sendButton.disabled || !replyInput.value.trim()) return;

    const request = openRequest;
    const body = new FormData(replyForm);
    sendButton.disabled = true;
    replyInput.readOnly = true;
    if (request.busy) await request.pending.catch(() => {});
    if (openRequest === request) {
        await refreshConversation(request, body);
        if (openRequest === request) {
            sendButton.disabled = false;
            replyInput.readOnly = false;
        }
    }
});

requestDialog.addEventListener('close', () => {
    openRequest = undefined;
    const link = [...notificationPanel.querySelectorAll('[data-request-notification]')]
        .find(item => item.href === opener?.href);
    link?.focus();
    checkRequesterUpdates();
});

async function refreshNotifications() {
    const html = await fetchFragment(notificationPanel.dataset.notificationsUrl);
    const current = notificationPanel.firstElementChild;
    if (notificationHtml === html) return;

    const template = document.createElement('template');
    template.innerHTML = html;
    const next = template.content.firstElementChild;
    const focused = document.activeElement;
    const focusLink = focused?.closest('[data-request-notification]');
    const restoreFocus = notificationPanel.contains(focused) && (
        focusLink
            ? [...next.querySelectorAll('[data-request-notification]')].find(link => link.href === focusLink.href)
            : next.querySelector('button')
    );
    current.replaceWith(next);
    notificationHtml = html;
    if (notificationCount) {
        notificationCount.textContent = next.dataset.unread;
        notificationCount.hidden = Number(next.dataset.unread) === 0;
    }
    if (restoreFocus) restoreFocus.focus({preventScroll: true});
}

let refreshingNotifications = false;
let notificationRefreshQueued = false;
async function refreshNotificationList() {
    if (refreshingNotifications) {
        notificationRefreshQueued = true;
        return;
    }
    refreshingNotifications = true;
    try {
        await refreshNotifications();
    } catch {
        // Keep the current notification list and retry on the next interval.
    } finally {
        refreshingNotifications = false;
        if (notificationRefreshQueued) {
            notificationRefreshQueued = false;
            refreshNotificationList();
        }
    }
}
function checkRequesterUpdates() {
    if (openRequest) refreshConversation(openRequest);
    refreshNotificationList();
}
window.addEventListener('request-updates', checkRequesterUpdates);
window.setInterval(checkRequesterUpdates, 10000);
window.setInterval(() => {
    if (openRequest) refreshConversation(openRequest);
}, 2000);
