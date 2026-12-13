const alertTray = document.querySelector('[data-request-alerts]');
const desktopButton = document.querySelector('[data-desktop-alerts]');
const canNotify = window.isSecureContext && 'Notification' in window;
const isSupport = alertTray.dataset.role === 'ojt';
let previousRequests;
let checkingRequests = false;

if (canNotify && Notification.permission === 'default') {
    desktopButton.hidden = false;
    desktopButton.addEventListener('click', async () => {
        try {
            await Notification.requestPermission();
        } catch {
            // The browser may restrict permission prompts on this device.
        }
        desktopButton.hidden = Notification.permission !== 'default';
    });
}

function showRequestAlert(item, title) {
    const summary = `Request #${item.request_id} · ${item.assistance_type}`;
    const toast = document.createElement('a');
    toast.className = 'request-alert';
    toast.href = item.url;
    const heading = document.createElement('strong');
    heading.textContent = title;
    const description = document.createElement('span');
    description.textContent = summary;
    toast.append(heading, description);
    alertTray.prepend(toast);
    if (alertTray.children.length > 3) alertTray.lastElementChild.remove();
    setTimeout(() => {
        if (document.activeElement === toast) toast.addEventListener('blur', () => toast.remove(), {once: true});
        else toast.remove();
    }, 10000);

    if ((!document.hasFocus() || document.hidden) && canNotify && Notification.permission === 'granted') {
        try {
            const notice = new Notification(`NETHELP · ${title}`, {
                body: `Request #${item.request_id}`,
                tag: `nethelp-request-${item.request_id}`
            });
            notice.onclick = () => {
                window.focus();
                window.location.assign(item.url);
                notice.close();
            };
        } catch {
            // A platform may support only service-worker notifications.
        }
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
        if (previousRequests) {
            let changed = current.size !== previousRequests.size ||
                [...previousRequests.keys()].some(id => !current.has(id));
            for (const item of requests) {
                const previous = previousRequests.get(item.request_id);
                const statusChanged = previous?.status !== item.status ||
                    previous?.assigned_to !== item.assigned_to;
                const newMessage = item.message_id && Number(item.message_id) > Number(previous?.message_id || 0);
                if (statusChanged || newMessage) changed = true;

                if (isSupport && !previous && item.status === 'Pending') {
                    showRequestAlert(item, 'New support request');
                } else if (newMessage && previous) {
                    showRequestAlert(item, isSupport ? 'New requester message' : 'New OJT message');
                } else if (!isSupport && previous && statusChanged) {
                    showRequestAlert(item, `Request ${item.status.toLowerCase()}`);
                }
            }
            if (changed) window.dispatchEvent(new Event('request-updates'));
        }
        previousRequests = current;
    } catch {
        // Retry on the next check if the server is temporarily unavailable.
    } finally {
        checkingRequests = false;
    }
}

checkRequests();
setInterval(checkRequests, 2000);
document.addEventListener('visibilitychange', () => {
    if (!document.hidden) checkRequests();
});
