/**
 * Bookora admin panel: theatres, their admins, screens and seat layouts.
 *
 * Pages are hash routes: #/  #/theatre/<id>  #/theatre/<id>/new-screen  #/screen/<id>
 * The server decides what an account may see or change (admin_api.py); hiding a
 * control here is only for convenience.
 */
(function () {
    'use strict';

    const main = document.getElementById('adminMain');
    const MAX_ROWS = 26, MAX_CELLS = 40, MAX_TYPES = 6;
    // Seat colours, taken from the Bookora palette: [background, text].
    const SEAT_COLOURS = [
        ['#e8cfc8', '#2a2520'], ['#d4c4b0', '#2a2520'], ['#a8826d', '#ffffff'],
        ['#b8463f', '#ffffff'], ['#f5e8e5', '#2a2520'], ['#6b6560', '#ffffff'],
    ];
    let me = null;
    let unsaved = false;
    let currentHash = location.hash;
    let renderId = 0;

    // ---- helpers -----------------------------------------------------------

    /** Create an element. Children are added as text or nodes, never as HTML. */
    function el(tag, props, ...children) {
        const node = document.createElement(tag);
        for (const [key, value] of Object.entries(props || {})) {
            if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
            else if (key === 'style') for (const [k, v] of Object.entries(value)) node.style.setProperty(k, v);
            else if (key in node && key !== 'list') node[key] = value;
            else node.setAttribute(key, value);
        }
        node.append(...children.flat().filter(child => child !== null && child !== undefined));
        return node;
    }
    const icon = name => el('i', { className: `fas ${name}`, 'aria-hidden': 'true' });
    const field = (label, input, narrow) =>
        el('label', { className: `admin-field${narrow ? ' narrow' : ''}` }, el('span', {}, label), input);
    const plural = (count, word) => `${count} ${word}${count === 1 ? '' : 's'}`;

    let toastTimer;
    function toast(message, isError) {
        const box = document.getElementById('adminToast');
        box.textContent = message;
        box.className = `admin-toast show${isError ? ' error' : ''}`;
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => box.classList.remove('show'), 4000);
    }

    async function api(path, method = 'GET', body) {
        let response, data;
        try {
            response = await BookoraAPI.fetch(`/api/admin${path}`, { method, body });
            data = await response.json();
        } catch (error) {
            throw Object.assign(new Error('Could not reach Bookora. Check your connection and try again.'), { status: 0 });
        }
        if (!response.ok) throw Object.assign(new Error(data.message || 'Something went wrong.'), { status: response.status });
        return data;
    }

    /** Run a save with its button disabled, showing any error. */
    async function submit(button, action) {
        button.disabled = true;
        try {
            await action();
        } catch (error) {
            if (error.status === 401) showSignIn();
            else toast(error.message, true);
        } finally {
            button.disabled = false;
        }
    }

    function head(title, subtitle, action) {
        return el('div', { className: 'admin-head' },
            el('div', {}, el('h1', {}, title), subtitle ? el('p', {}, subtitle) : null), action || null);
    }
    const back = (href, label) => el('a', { className: 'admin-back', href }, '← ', label);

    function showMessage(title, text, button) {
        main.replaceChildren(el('div', { className: 'admin-card', style: { 'text-align': 'center' } },
            el('h2', {}, title), el('p', { className: 'admin-hint' }, text), button || null));
    }
    function showSignIn() {
        me = null;
        document.getElementById('adminRole').hidden = true;
        showMessage('Bookora admin', 'Sign in with the email that has admin access.',
            el('button', { className: 'admin-btn primary', onclick: () => openSignInModal() }, 'Sign in'));
    }

    // ---- theatres ----------------------------------------------------------

    function theatreForm(theatre, buttonText, onSave) {
        const name = el('input', { value: theatre.name || '', required: true, maxLength: 200 });
        const city = el('input', { value: theatre.city || '', required: true, maxLength: 100 });
        const address = el('input', { value: theatre.address || '', maxLength: 500 });
        const save = el('button', { className: 'admin-btn primary', type: 'submit' }, buttonText);
        return el('form', {
            className: 'admin-form',
            onsubmit: event => {
                event.preventDefault();
                submit(save, () => onSave({ name: name.value, city: city.value, address: address.value }));
            },
        }, field('Theatre name', name), field('City', city), field('Address', address), save);
    }

    async function theatresPage() {
        const { theatres } = await api('/theatres');
        const tiles = theatres.map(t => el('a', { className: 'theatre-tile', href: `#/theatre/${t.id}` },
            el('h2', {}, t.name), el('p', {}, t.city),
            el('strong', {}, t.screen_count ? `${plural(t.screen_count, 'screen')} · ${plural(t.seat_count, 'seat')}` : 'No screens yet')));
        return [
            head(me.is_super_admin ? 'Theatres' : 'Your theatres',
                me.is_super_admin ? 'Every theatre on Bookora' : 'Choose a theatre to manage its screens'),
            tiles.length ? el('div', { className: 'theatre-grid' }, tiles)
                : el('p', { className: 'admin-empty' }, 'No theatres yet. Add the first one below.'),
            me.is_super_admin ? el('section', { className: 'admin-card', style: { 'margin-top': '1.5rem' } },
                el('h2', {}, 'Add a theatre'),
                el('p', { className: 'admin-hint' }, 'You can choose who manages it on the next page.'),
                theatreForm({}, 'Add theatre', async values => {
                    const { id } = await api('/theatres', 'POST', values);
                    toast('Theatre added');
                    location.hash = `#/theatre/${id}`;
                })) : null,
        ];
    }

    async function theatrePage(id) {
        const { theatre } = await api(`/theatres/${id}`);
        const parts = [
            back('#/', 'All theatres'),
            head(theatre.name, theatre.address && theatre.address.includes(theatre.city) ? theatre.address : [theatre.address, theatre.city].filter(Boolean).join(', '),
                el('a', { className: 'admin-btn primary', href: `#/theatre/${id}/new-screen`, style: { 'text-decoration': 'none' } }, 'Add screen')),
            el('section', { className: 'admin-card' },
                el('h2', {}, 'Screens'),
                theatre.screens.length
                    ? el('ul', { className: 'admin-list', style: { margin: '0' } }, theatre.screens.map(s => el('li', {},
                        el('div', {}, s.name, el('small', {}, plural(s.capacity, 'seat'))),
                        el('a', { className: 'admin-btn small', href: `#/screen/${s.id}`, style: { 'text-decoration': 'none' } }, 'Edit layout'))))
                    : el('p', { className: 'admin-empty' }, 'No screens yet. Add one to design its seat layout.')),
        ];
        if (me.is_super_admin) parts.push(adminsCard(theatre), el('section', { className: 'admin-card' },
            el('h2', {}, 'Theatre details'),
            theatreForm(theatre, 'Save details', async values => {
                await api(`/theatres/${id}`, 'PUT', values);
                toast('Details saved');
                render();
            })));
        return parts;
    }

    function adminsCard(theatre) {
        const email = el('input', { type: 'email', required: true, maxLength: 100, placeholder: 'manager@example.com' });
        const add = el('button', { className: 'admin-btn primary', type: 'submit' }, 'Add admin');
        return el('section', { className: 'admin-card' },
            el('h2', {}, 'Theatre admins'),
            el('p', { className: 'admin-hint' }, 'They can manage only this theatre, by signing in to this page with their email. No invitation is sent, so let them know.'),
            theatre.admins.length ? el('ul', { className: 'admin-list' }, theatre.admins.map(a => el('li', {}, el('span', {}, a.email),
                el('button', {
                    className: 'admin-btn small danger',
                    onclick: event => {
                        if (!confirm(`Remove ${a.email}? They will no longer be able to manage ${theatre.name}.`)) return;
                        submit(event.currentTarget, async () => {
                            await api(`/theatres/${theatre.id}/admins/${a.id}`, 'DELETE');
                            toast('Admin removed');
                            render();
                        });
                    },
                }, 'Remove')))) : null,
            el('form', {
                className: 'admin-form',
                onsubmit: event => {
                    event.preventDefault();
                    submit(add, async () => {
                        await api(`/theatres/${theatre.id}/admins`, 'POST', { email: email.value });
                        toast('Admin added');
                        render();
                    });
                },
            }, field('Email', email), add));
    }

    // ---- seat layout editor ------------------------------------------------

    function starterLayout() {
        const row = category => ({ category, cells: Array(12).fill(1), space_after: false });
        return {
            categories: [{ id: 'regular', name: 'Regular', price: 150 }, { id: 'premium', name: 'Premium', price: 250 }],
            rows: [...Array(6).fill('regular'), ...Array(2).fill('premium')].map(row),
        };
    }

    async function screenPage(theatreId, screenId) {
        let screen;
        if (screenId) {
            screen = (await api(`/screens/${screenId}`)).screen;
            theatreId = screen.theatre_id;
        } else {
            await api(`/theatres/${theatreId}`);  // stop early if this theatre is not theirs
            screen = { name: '', layout: starterLayout() };
        }
        const { categories, rows } = screen.layout;
        const changed = () => { unsaved = true; };

        const name = el('input', { value: screen.name, maxLength: 50, required: true, placeholder: 'Screen 1', oninput: changed });
        const stage = el('div', { className: 'seat-stage-inner' });
        const total = el('strong', {});
        const typeList = el('div', {});
        const addType = el('button', { type: 'button', className: 'admin-btn small', onclick: () => {
            let n = 1;
            while (categories.some(c => c.id === `type-${n}`)) n++;
            categories.push({ id: `type-${n}`, name: '', price: '' });
            changed(); drawTypes(); drawSeats();
            typeList.lastElementChild.querySelector('input').focus();
        } }, 'Add seat type');
        const addRow = el('button', { type: 'button', className: 'admin-btn small', onclick: () => {
            const last = rows[rows.length - 1];
            rows.push({ category: last.category, cells: [...last.cells], space_after: false });
            changed(); drawSeats();
        } }, 'Add row');

        function colour(categoryId) {
            const [background, ink] = SEAT_COLOURS[Math.max(0, categories.findIndex(c => c.id === categoryId))];
            return { '--seat': background, '--seat-ink': ink };
        }

        function drawTypes() {
            typeList.replaceChildren(...categories.map((c, index) => {
                const inUse = rows.some(r => r.category === c.id);
                return el('div', { className: 'type-row' },
                    el('span', { className: 'type-swatch', style: colour(c.id) }),
                    el('input', { value: c.name, maxLength: 30, placeholder: 'Name', 'aria-label': 'Seat type name',
                        oninput: e => { c.name = e.target.value; changed(); drawSeats(); } }),
                    el('input', { value: c.price, type: 'number', min: 1, max: 10000, step: 'any', placeholder: '₹', 'aria-label': 'Price in rupees',
                        oninput: e => { c.price = e.target.value; changed(); } }),
                    el('button', { type: 'button', className: 'icon-btn', disabled: inUse, 'aria-label': `Remove ${c.name || 'seat type'}`,
                        title: inUse ? 'A row is using this type' : 'Remove',
                        onclick: () => { categories.splice(index, 1); changed(); drawTypes(); drawSeats(); } }, icon('fa-times')));
            }));
            addType.disabled = categories.length >= MAX_TYPES;
        }

        function drawSeats() {
            stage.replaceChildren(el('div', { className: 'screen-bar' }, 'SCREEN'), ...rows.map((r, rowIndex) => {
                const label = String.fromCharCode(65 + rowIndex);
                let number = 0;
                return el('div', { className: `seat-row${r.space_after ? ' space-after' : ''}`, style: colour(r.category) },
                    el('span', { className: 'seat-row-label' }, label),
                    el('div', { className: 'seat-cells' }, r.cells.map((cell, cellIndex) => {
                        const seat = cell ? ++number : 0;
                        return el('button', { type: 'button', className: `seat-cell${cell ? '' : ' gap'}`,
                            'aria-label': cell ? `Seat ${label}${seat}, make it a gap` : `Gap in row ${label}, make it a seat`,
                            onclick: () => {
                                r.cells[cellIndex] = cell ? 0 : 1;
                                changed(); drawSeats();
                                stage.querySelectorAll('.seat-row')[rowIndex].querySelectorAll('.seat-cell')[cellIndex].focus({ preventScroll: true });
                            } }, cell ? String(seat) : '');
                    })),
                    el('div', { className: 'row-tools' },
                        el('select', { 'aria-label': `Seat type for row ${label}`,
                            onchange: e => { r.category = e.target.value; changed(); drawTypes(); drawSeats(); } },
                            categories.map(c => el('option', { value: c.id, selected: c.id === r.category }, c.name || 'Unnamed'))),
                        el('button', { type: 'button', className: 'icon-btn', title: 'Walkway after this row', 'aria-label': `Walkway after row ${label}`,
                            'aria-pressed': String(r.space_after),
                            onclick: () => { r.space_after = !r.space_after; changed(); drawSeats(); } }, icon('fa-arrows-alt-v')),
                        el('button', { type: 'button', className: 'icon-btn', title: 'Remove row', 'aria-label': `Remove row ${label}`,
                            disabled: rows.length === 1,
                            onclick: () => { rows.splice(rowIndex, 1); changed(); drawTypes(); drawSeats(); } }, icon('fa-trash'))));
            }));
            total.textContent = `${plural(rows.reduce((sum, r) => sum + r.cells.filter(Boolean).length, 0), 'seat')} in ${plural(rows.length, 'row')}`;
            addRow.disabled = rows.length >= MAX_ROWS;
        }

        const rowCount = el('input', { type: 'number', min: 1, max: MAX_ROWS, value: rows.length, required: true });
        const seatCount = el('input', { type: 'number', min: 1, max: MAX_CELLS - 1, value: Math.max(...rows.map(r => r.cells.filter(Boolean).length)), required: true });
        const aisle = el('input', { type: 'number', min: 0, max: MAX_CELLS - 1, placeholder: 'None' });
        const builder = el('form', { className: 'admin-form', onsubmit: event => {
            event.preventDefault();
            if (unsaved && !confirm('Replace the current seats with a new grid?')) return;
            const seats = Number(seatCount.value), after = Number(aisle.value);
            const cells = Array(seats).fill(1);
            if (after > 0 && after < seats) cells.splice(after, 0, 0);
            const next = Array.from({ length: Number(rowCount.value) }, (_, i) => ({
                category: rows[Math.min(i, rows.length - 1)].category, cells: [...cells], space_after: false,
            }));
            rows.splice(0, rows.length, ...next);
            changed(); drawTypes(); drawSeats();
        } }, field('Rows', rowCount, true), field('Seats per row', seatCount, true), field('Aisle after seat', aisle, true),
            el('button', { className: 'admin-btn', type: 'submit' }, 'Build grid'));

        const save = el('button', { type: 'button', className: 'admin-btn primary', onclick: () => {
            if (!name.reportValidity()) return;
            submit(save, async () => {
                const body = { name: name.value, layout: { categories, rows } };
                await api(screenId ? `/screens/${screenId}` : `/theatres/${theatreId}/screens`, screenId ? 'PUT' : 'POST', body);
                unsaved = false;
                toast('Screen saved');
                location.hash = `#/theatre/${theatreId}`;
            });
        } }, 'Save screen');
        const remove = screenId ? el('button', { type: 'button', className: 'admin-btn danger', onclick: () => {
            if (!confirm(`Delete ${screen.name} and its seat layout? This cannot be undone.`)) return;
            submit(remove, async () => {
                await api(`/screens/${screenId}`, 'DELETE');
                unsaved = false;
                toast('Screen deleted');
                location.hash = `#/theatre/${theatreId}`;
            });
        } }, 'Delete screen') : null;

        drawTypes(); drawSeats();
        return [
            back(`#/theatre/${theatreId}`, 'Back to theatre'),
            head(screenId ? screen.name : 'New screen', 'Set the seat types and prices, then shape the rows', remove),
            el('div', { className: 'editor-grid' },
                el('div', {},
                    el('section', { className: 'admin-card' }, field('Screen name', name)),
                    el('section', { className: 'admin-card' }, el('h2', {}, 'Seat types'),
                        el('p', { className: 'admin-hint' }, 'Name and price per seat, in ₹'), typeList, addType),
                    el('section', { className: 'admin-card' }, el('h2', {}, 'Start from a grid'),
                        el('p', { className: 'admin-hint' }, 'Replaces the current seats'), builder)),
                el('section', { className: 'admin-card' }, el('h2', {}, 'Seat layout'),
                    el('p', { className: 'admin-hint' }, 'Click a seat to turn it into a gap, and click again to bring it back.'),
                    el('div', { className: 'seat-stage' }, stage), addRow,
                    el('div', { className: 'editor-save' }, total, save))),
        ];
    }

    // ---- routing -----------------------------------------------------------

    async function render() {
        const id = ++renderId;
        unsaved = false;
        try {
            if (!me) {
                me = await api('/me');
                const role = document.getElementById('adminRole');
                role.textContent = me.is_super_admin ? 'Super admin' : 'Theatre admin';
                role.hidden = false;
            }
            const path = location.hash.replace(/^#\/?/, '');
            let match, parts;
            if ((match = path.match(/^theatre\/(\d+)$/))) parts = await theatrePage(match[1]);
            else if ((match = path.match(/^theatre\/(\d+)\/new-screen$/))) parts = await screenPage(Number(match[1]));
            else if ((match = path.match(/^screen\/(\d+)$/))) parts = await screenPage(null, Number(match[1]));
            else parts = await theatresPage();
            if (id !== renderId) return;  // a newer page was opened meanwhile
            main.replaceChildren(...parts.filter(Boolean));
        } catch (error) {
            if (id !== renderId) return;
            if (error.status === 401) showSignIn();
            else if (error.status === 403) showMessage('No admin access', 'This account cannot manage any theatre. Ask Bookora to add your email.',
                el('a', { className: 'admin-btn', href: '/', style: { 'text-decoration': 'none' } }, 'Go to Bookora'));
            else if (error.status === 404) showMessage('Not found', error.message, el('a', { className: 'admin-back', href: '#/' }, 'All theatres'));
            else showMessage('Something went wrong', error.message, el('button', { className: 'admin-btn', onclick: render }, 'Try again'));
        }
    }

    window.addEventListener('hashchange', () => {
        if (location.hash === currentHash) return;
        if (unsaved && !confirm('Leave without saving this screen?')) {
            history.replaceState(null, '', currentHash || '#/');
            return;
        }
        currentHash = location.hash;
        window.scrollTo(0, 0);
        render();
    });
    window.addEventListener('beforeunload', event => { if (unsaved) event.preventDefault(); });

    // signin-modal.js calls the global loginUser() once sign-in finishes.
    const originalLoginUser = window.loginUser;
    window.loginUser = function (user) {
        originalLoginUser(user);
        me = null;
        render();
    };

    main.replaceChildren(el('p', { className: 'admin-hint' }, 'Loading…'));
    render();
})();
