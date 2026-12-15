const alertTray = document.querySelector('[data-request-alerts]');
const desktopButtons = document.querySelectorAll('[data-desktop-alerts]');
const canNotify = window.isSecureContext && 'Notification' in window;
const isSupport = alertTray.dataset.role === 'ojt';
const historyAlerts = document.querySelector('[data-history-alerts]');
let previousRequests;
let checkingRequests = false;
let markedConversation;
let markingConversation = false;
let checkingUnreadCount = false;

function setRequestUnreadCount(count) {
    for (const badge of document.querySelectorAll('[data-unread-badge]')) {
        badge.textContent = count;
        badge.hidden = Number(count) === 0;
    }
}

async function refreshUnreadCount() {
    if (checkingUnreadCount) return;
    checkingUnreadCount = true;
    try {
        const response = await fetch(alertTray.dataset.unreadCountUrl, {cache: 'no-store', redirect: 'error'});
        if (response.ok) setRequestUnreadCount((await response.json()).unread);
    } catch {
        // Keep the current badge until the next successful check.
    } finally {
        checkingUnreadCount = false;
    }
}

if (historyAlerts) {
    const summary = historyAlerts.querySelector('summary');
    historyAlerts.addEventListener('keydown', event => {
        if (event.key === 'Escape' && historyAlerts.open) {
            historyAlerts.open = false;
            summary.focus();
        }
    });
    document.addEventListener('click', event => {
        if (historyAlerts.open && !historyAlerts.contains(event.target)) historyAlerts.open = false;
    });
}

if (canNotify && Notification.permission === 'default') {
    const requestDesktopAlerts = async () => {
        try {
            await Notification.requestPermission();
        } catch {
            // The browser may restrict permission prompts on this device.
        }
        for (const button of desktopButtons) button.hidden = Notification.permission !== 'default';
    };
    for (const button of desktopButtons) {
        button.hidden = false;
        button.addEventListener('click', requestDesktopAlerts);
    }
}

function createAlertLink(item, title, url = item.url) {
    const link = document.createElement('a');
    link.href = url;
    const heading = document.createElement('strong');
    heading.textContent = title;
    const description = document.createElement('span');
    description.textContent = `Request #${item.request_id} · ${item.assistance_type}`;
    link.append(heading, description);
    return link;
}

function addHistoryAlert(item, title, url, messageId, unread = true) {
    if (!historyAlerts) return;
    const list = historyAlerts.querySelector('[data-history-alert-list]');
    const existing = list.querySelector(`[data-request-id="${item.request_id}"]`);
    const label = `${title}, request ${item.request_id}, ${unread ? 'unread' : 'read'}`;
    if (existing && existing.dataset.messageId === messageId) {
        if (existing.dataset.unread !== String(unread)) {
            existing.dataset.unread = unread;
            existing.querySelector('a').setAttribute('aria-label', label);
        }
        return;
    }
    const entry = document.createElement('li');
    entry.dataset.requestId = item.request_id;
    if (messageId !== undefined) entry.dataset.messageId = messageId;
    entry.dataset.unread = unread;
    const link = createAlertLink(item, title, url);
    link.setAttribute('aria-label', label);
    entry.append(link);
    existing?.remove();
    list.prepend(entry);
}

function syncHistoryAlerts(requests) {
    if (!isSupport) return;
    setRequestUnreadCount(requests.filter(item => item.unread_requester_message).length);
    if (!historyAlerts) return;
    const list = historyAlerts.querySelector('[data-history-alert-list]');
    const messages = requests.filter(item => item.requester_message_read != null)
        .sort((a, b) => a.message_id - b.message_id);
    const messageRequests = new Set(messages.map(item => String(item.request_id)));
    for (const entry of list.querySelectorAll('[data-message-id]')) {
        if (!messageRequests.has(entry.dataset.requestId)) entry.remove();
    }
    for (const item of messages) {
        addHistoryAlert(item, `Message from ${item.requester_name}`, `${item.url}#request-detail-thread`,
            String(item.message_id), item.unread_requester_message);
    }
    const unread = Boolean(list.querySelector('[data-unread="true"]'));
    const dot = historyAlerts.querySelector('[data-history-alert-dot]');
    dot.hidden = !list.children.length;
    dot.dataset.unread = unread;
    historyAlerts.querySelector('[data-history-alert-empty]').hidden = Boolean(list.children.length);
    historyAlerts.querySelector('summary').setAttribute('aria-label', unread ? 'Request alerts, unread updates' : 'Request alerts');
}

function dismissRequestToastLater(toast) {
    setTimeout(() => {
        if (document.activeElement === toast) toast.addEventListener('blur', () => toast.remove(), {once: true});
        else toast.remove();
    }, 10000);
}

function addRequestToast(toast) {
    toast.className = 'request-alert';
    alertTray.prepend(toast);
    if (alertTray.children.length > 3) alertTray.lastElementChild.remove();
    dismissRequestToastLater(toast);
}

function showPortalToast(message) {
    const toast = document.createElement('div');
    toast.textContent = message;
    addRequestToast(toast);
}

alertTray.querySelectorAll('.request-alert').forEach(dismissRequestToastLater);

function showRequestAlert(item, title, url = item.url) {
    if (!item.unread_requester_message) addHistoryAlert(item, title, url);
    addRequestToast(createAlertLink(item, title, url));

    if ((!document.hasFocus() || document.hidden) && canNotify && Notification.permission === 'granted') {
        try {
            const notice = new Notification(`NETHELP · ${title}`, {
                body: `Request #${item.request_id}`,
                tag: `nethelp-request-${item.request_id}`
            });
            notice.onclick = () => {
                window.focus();
                window.location.assign(url);
                notice.close();
            };
        } catch {
            // A platform may support only service-worker notifications.
        }
    }
}

async function markVisibleOjtConversation() {
    if (!isSupport || document.hidden || !document.hasFocus() || markingConversation) return;
    const marker = document.querySelector('[data-ojt-read-url]');
    if (!marker) return;

    const {ojtReadUrl, requestStatus, lastCommentId} = marker.dataset;
    const version = `${requestStatus}:${lastCommentId}`;
    if (markedConversation === version) return;
    markingConversation = true;
    try {
        const response = await fetch(ojtReadUrl, {
            method: 'POST',
            body: new URLSearchParams({status: requestStatus, last_comment_id: lastCommentId})
        });
        if (response.ok) markedConversation = version;
    } catch {
        // Retry when checking for the next update.
    } finally {
        markingConversation = false;
    }
}

async function checkRequests() {
    if (checkingRequests) return;
    checkingRequests = true;
    try {
        const response = await fetch(alertTray.dataset.requestAlerts, {cache: 'no-store'});
        if (!response.ok) return;
        const requests = await response.json();
        const current = new Map(requests.map(item => [item.request_id, item]));
        let changed = !previousRequests || current.size !== previousRequests.size ||
            [...previousRequests.keys()].some(id => !current.has(id));
        if (previousRequests) {
            for (const item of requests) {
                const previous = previousRequests.get(item.request_id);
                const statusChanged = previous?.status !== item.status ||
                    previous?.assigned_to !== item.assigned_to;
                const newMessage = item.message_id && Number(item.message_id) > Number(previous?.message_id || 0);
                if (statusChanged || newMessage) changed = true;

                if (isSupport && !previous && item.status === 'Pending') {
                    showRequestAlert(item, 'New support request');
                } else if (!isSupport && statusChanged) {
                    const title = !previous && item.status === 'Pending' ? 'Request submitted' : `Request ${item.status.toLowerCase()}`;
                    showRequestAlert(item, title);
                } else if (newMessage && (previous || item.unread_requester_message)) {
                    if (isSupport && item.unread_requester_message) {
                        showRequestAlert(item, `Message from ${item.requester_name}`, `${item.url}#request-detail-thread`);
                    } else if (!isSupport) {
                        showRequestAlert(item, 'New OJT message');
                    }
                }
            }
        }
        syncHistoryAlerts(requests);
        previousRequests = current;
        if (changed) window.dispatchEvent(new Event('request-updates'));
        markVisibleOjtConversation();
    } catch {
        // Retry on the next check if the server is temporarily unavailable.
    } finally {
        checkingRequests = false;
    }
}

if (alertTray.dataset.unreadCountUrl) {
    refreshUnreadCount();
    window.addEventListener('request-updates', refreshUnreadCount);
    window.addEventListener('focus', refreshUnreadCount);
    window.setInterval(refreshUnreadCount, 10000);
}

checkRequests();
setInterval(checkRequests, 2000);
window.addEventListener('focus', checkRequests);
document.addEventListener('visibilitychange', () => {
    if (!document.hidden) checkRequests();
});
