// Проверяем только счётчики. Карточку редактирования и текст поиска не заменяем.
async function refresh() {
    const offline = document.querySelector('#offline');
    try {
        if (document.hidden) return;
        const response = await fetch('/activity/');
        if (response.redirected) {
            if (document.querySelector('.editor')) {
                document.querySelector('#pending').textContent = '· Войдите заново';
                return;
            }
            return location.reload();
        }
        if (!response.ok) throw new Error();
        const {orders, pending, catalog} = await response.json();
        const badge = document.querySelector('#pending');
        const text = pending ? String(pending) : '';
        if (badge.textContent !== text) badge.textContent = text;

        const current = document.querySelector('#orders, .listing');
        const version = current?.id === 'orders' ? orders + ':' + pending : String(catalog);
        if (current && current.dataset.revision !== version) {
            const url = new URL(location.href);
            if (current.dataset.selection) url.searchParams.set('order', current.dataset.selection);
            const update = await fetch(url);
            if (!update.ok || update.redirected) throw new Error();
            const page = new DOMParser().parseFromString(await update.text(), 'text/html');
            if (current.id === 'orders') {
                const offset = current.querySelector('.queue')?.scrollTop || 0;
                current.replaceWith(page.querySelector('#orders'));
                const queue = document.querySelector('.queue');
                if (queue) queue.scrollTop = offset;
            } else {
                document.querySelector('.tabs').replaceWith(page.querySelector('.tabs'));
                current.replaceWith(page.querySelector('.listing'));
            }
        }
        if (offline) offline.hidden = true;
    } catch {
        if (offline) offline.hidden = false;
    } finally {
        setTimeout(refresh, 3000);
    }
}
refresh();
