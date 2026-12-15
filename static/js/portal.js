const workspace = document.querySelector('[data-default-view]');
const views = new Map(
    [...document.querySelectorAll('[data-view]')].map(view => [view.dataset.view, view])
);

if (workspace) {
    const title = document.querySelector('[data-view-title]');
    const titleBar = document.querySelector('[data-view-topbar]');
    const links = document.querySelectorAll('[data-view-link]');

    function showView() {
        const hash = window.location.hash.slice(1);
        const key = views.has(hash) ? hash : workspace.dataset.defaultView;
        const view = views.get(key);

        views.forEach((panel, id) => { panel.hidden = id !== key; });
        links.forEach(link => {
            if (link.dataset.viewLink === key) link.setAttribute('aria-current', 'page');
            else link.removeAttribute('aria-current');
        });
        if (title) title.textContent = view.dataset.title;
        titleBar?.toggleAttribute('hidden', view.hasAttribute('data-title-in-view'));
        document.title = `${view.dataset.title} · NETHELP`;
    }

    showView();
    window.addEventListener('hashchange', () => {
        if (window.location.hash === '#portal-main') return;
        showView();
        workspace.focus({preventScroll: true});
        window.scrollTo(0, 0);
    });
}

function setupRequestFilters(list) {
    const search = list.querySelector('input[type="search"]');
    const status = list.querySelector('[data-status-filter]');
    const statusOptions = [...list.querySelectorAll('[data-status-option]')];
    const rows = [...list.querySelectorAll('[data-filter-row]')];
    const visibleCount = list.querySelector('[data-visible-count]');
    const noMatches = list.querySelector('[data-no-matches]');
    const sort = list.querySelector('[data-sort-order]');
    const sortRows = list.querySelector('[data-sort-rows]');

    function filterList() {
        const query = search.value.trim().toLowerCase();
        const selectedStatus = status?.value || statusOptions.find(option => option.checked)?.value;
        let count = 0;
        rows.forEach(row => {
            const matchesStatus = !selectedStatus || row.dataset.status === selectedStatus;
            const searchText = row.dataset.search || row.textContent;
            row.hidden = !matchesStatus || !searchText.toLowerCase().includes(query);
            if (!row.hidden) count += 1;
        });
        if (visibleCount) visibleCount.textContent = count;
        noMatches.hidden = !rows.length || count > 0;
    }

    search.addEventListener('input', filterList);
    status?.addEventListener('change', filterList);
    statusOptions.forEach(option => option.addEventListener('change', filterList));
    if (sort && sortRows) {
        const datedRows = rows.filter(row => !row.hasAttribute('data-unknown-date'));
        const unknownRows = rows.filter(row => row.hasAttribute('data-unknown-date'));
        function applySort() {
            const sorted = sort.value === 'newest' ? [...datedRows].reverse() : datedRows;
            sortRows.append(...sorted, ...unknownRows);
        }
        sort.addEventListener('change', applySort);
        if (sort.value === 'newest') applySort();
    }
    filterList();
}

document.querySelectorAll('[data-filter-list]').forEach(setupRequestFilters);

const mobileAccountMenu = document.querySelector('.mobile-account-menu');
if (mobileAccountMenu) {
    document.addEventListener('click', event => {
        if (mobileAccountMenu.open && !mobileAccountMenu.contains(event.target)) mobileAccountMenu.open = false;
    });
    mobileAccountMenu.addEventListener('keydown', event => {
        if (event.key !== 'Escape' || !mobileAccountMenu.open) return;
        mobileAccountMenu.open = false;
        mobileAccountMenu.querySelector('summary').focus();
    });
}

let refreshingViews = false;
let viewsNeedRefresh = false;
let liveViewRetry;
async function refreshLiveViews() {
    const liveViews = document.querySelectorAll('[data-live-view]');
    if (!liveViews.length) return;
    if (refreshingViews) {
        viewsNeedRefresh = true;
        return;
    }
    clearTimeout(liveViewRetry);
    refreshingViews = true;
    try {
        const response = await fetch(window.location.pathname, {
            cache: 'no-store', redirect: 'error', headers: {'X-NETHELP-Live': '1'}
        });
        if (response.status >= 500) throw new Error('Request update unavailable');
        if (!response.ok) return;
        const nextPage = new DOMParser().parseFromString(await response.text(), 'text/html');
        for (const view of liveViews) {
            const next = nextPage.getElementById(view.id);
            if (!next || !next.matches('[data-live-view]')) continue;
            const fields = ['input[type="search"]', '[data-status-filter]', '[data-sort-order]'];
            const focused = document.activeElement;
            const focusedField = fields.find(selector => view.querySelector(selector) === focused);
            const fieldValues = fields.map(selector => view.querySelector(selector)?.value);
            const checkedStatus = view.querySelector('[data-status-option]:checked')?.value;
            const focusedStatus = view.contains(focused) && focused.matches('[data-status-option]') ? focused.value : undefined;
            const historyAlerts = view.querySelector('[data-history-alerts]');
            const focusInAlerts = historyAlerts?.contains(focused);
            if (historyAlerts) next.querySelector('[data-history-alerts]')?.replaceWith(historyAlerts);
            let focusInCancel = false;
            for (const form of view.querySelectorAll('.cancel-request-control[open]')) {
                const replacement = next.querySelector(`[id="${form.id}"]`);
                if (replacement) {
                    focusInCancel ||= form.contains(focused);
                    replacement.replaceWith(form);
                }
            }
            view.replaceChildren(...next.childNodes);
            view.toggleAttribute('data-filter-list', next.hasAttribute('data-filter-list'));
            fields.forEach((selector, index) => {
                const field = view.querySelector(selector);
                if (field && fieldValues[index] !== undefined) field.value = fieldValues[index];
            });
            for (const option of view.querySelectorAll('[data-status-option]')) {
                if (option.value === checkedStatus) option.checked = true;
                if (option.value === focusedStatus) option.focus({preventScroll: true});
            }
            if (view.hasAttribute('data-filter-list')) setupRequestFilters(view);
            if (focusedField) view.querySelector(focusedField)?.focus({preventScroll: true});
            if (focusInAlerts || focusInCancel) focused.focus({preventScroll: true});
        }
        positionCancelDropdown();
        for (const key of ['pending', 'assigned']) {
            const selector = `[data-view-link="${key}"] b`;
            const nextBadge = nextPage.querySelector(selector);
            if (nextBadge) {
                for (const badge of document.querySelectorAll(selector)) badge.textContent = nextBadge.textContent;
            }
        }
    } catch {
        liveViewRetry = setTimeout(refreshLiveViews, 5000);
    } finally {
        refreshingViews = false;
        if (viewsNeedRefresh) {
            viewsNeedRefresh = false;
            refreshLiveViews();
        }
    }
}
window.addEventListener('request-updates', refreshLiveViews);

function positionCancelDropdown() {
    const dropdown = document.querySelector('.cancel-request-dropdown[open]');
    if (!dropdown) return;
    const anchor = dropdown.querySelector('summary').getBoundingClientRect();
    if (!anchor.width || anchor.bottom < 0 || anchor.top > window.innerHeight) {
        dropdown.open = false;
        return;
    }
    const form = dropdown.querySelector('form');
    const margin = 12;
    const gap = 6;
    const below = anchor.bottom + gap;
    const above = anchor.top - form.offsetHeight - gap;
    const maxTop = Math.max(margin, window.innerHeight - form.offsetHeight - margin);
    const top = below <= maxTop ? below : Math.max(margin, Math.min(above, maxTop));
    const left = Math.max(margin, Math.min(anchor.right - form.offsetWidth, window.innerWidth - form.offsetWidth - margin));
    form.style.inset = `${top}px auto auto ${left}px`;
}

document.addEventListener('toggle', event => {
    if (event.target.matches('.cancel-request-dropdown[open]')) positionCancelDropdown();
}, true);
document.addEventListener('click', event => {
    const open = document.querySelector('.cancel-request-dropdown[open]');
    if (open && !open.contains(event.target)) open.open = false;
});
window.addEventListener('resize', positionCancelDropdown);
window.addEventListener('scroll', positionCancelDropdown, {capture: true, passive: true});

document.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
        const dropdown = event.target.closest('.cancel-request-dropdown[open]');
        if (dropdown) {
            dropdown.open = false;
            dropdown.querySelector('summary').focus();
        }
    }
    if (!['Enter', 'ArrowDown'].includes(event.key) || event.shiftKey || event.ctrlKey || event.altKey ||
        event.metaKey || event.isComposing || event.keyCode === 229) return;
    const input = event.target.closest('.conversation-form textarea[name="comment_text"]');
    if (!input) return;

    event.preventDefault();
    if (event.repeat || input.readOnly || input.disabled) return;
    if (event.key === 'ArrowDown') {
        input.setRangeText('\n', input.selectionStart, input.selectionEnd, 'end');
        return;
    }

    const send = input.form.querySelector('button[type="submit"]');
    if (!send.disabled && input.value.trim()) {
        input.form.requestSubmit(send);
    }
});

const requestForm = document.querySelector('[data-request-form]');
if (requestForm) {
    const building = requestForm.elements.building;
    const floor = requestForm.elements.floor;
    const room = requestForm.elements.room;
    const description = requestForm.elements.description;
    const count = requestForm.querySelector('[data-character-count]');

    function updateFloors() {
        const isLaboratory = building.value === 'Laboratory';
        [...floor.options].slice(1).forEach(option => { option.disabled = isLaboratory; });
        if (floor.selectedOptions[0]?.disabled) floor.selectedIndex = 0;
    }

    function updateCount() {
        count.textContent = description.value.length;
    }

    building.addEventListener('change', updateFloors);
    room.addEventListener('input', () => {
        const digits = room.value.replace(/[^0-9]/g, '');
        if (digits === room.value) return;
        const caret = room.value.slice(0, room.selectionEnd).replace(/[^0-9]/g, '').length;
        room.value = digits;
        room.setSelectionRange(caret, caret);
    });
    description.addEventListener('input', updateCount);
    updateFloors();
    updateCount();
}
