const workspace = document.querySelector('[data-default-view]');
const views = new Map(
    [...document.querySelectorAll('[data-view]')].map(view => [view.dataset.view, view])
);

if (workspace) {
    const title = document.querySelector('[data-view-title]');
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
        title.textContent = view.dataset.title;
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

document.querySelectorAll('[data-current-date]').forEach(element => {
    element.textContent = new Intl.DateTimeFormat('en-US', {
        timeZone: 'Asia/Singapore', weekday: 'long', month: 'long', day: 'numeric'
    }).format(new Date());
});

document.querySelectorAll('[data-filter-list]').forEach(list => {
    const search = list.querySelector('input[type="search"]');
    const status = list.querySelector('[data-status-filter]');
    const rows = [...list.querySelectorAll('[data-filter-row]')];
    const visibleCount = list.querySelector('[data-visible-count]');
    const noMatches = list.querySelector('[data-no-matches]');

    function filterList() {
        const query = search.value.trim().toLowerCase();
        let count = 0;
        rows.forEach(row => {
            const matchesStatus = !status || !status.value || row.dataset.status === status.value;
            const searchText = row.dataset.search || row.textContent;
            row.hidden = !matchesStatus || !searchText.toLowerCase().includes(query);
            if (!row.hidden) count += 1;
        });
        if (visibleCount) visibleCount.textContent = count;
        noMatches.hidden = !rows.length || count > 0;
    }

    search.addEventListener('input', filterList);
    status?.addEventListener('change', filterList);
    filterList();
});

const requestForm = document.querySelector('[data-request-form]');
if (requestForm) {
    const building = requestForm.elements.building;
    const floor = requestForm.elements.floor;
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
    description.addEventListener('input', updateCount);
    updateFloors();
    updateCount();
}
