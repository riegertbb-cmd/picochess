/*
  The pages /login (signing in on another device) and /users (users, passwords, administrators).
  Copyright (C) 2026 Andreas Rieger and Claude (AI by Anthropic)
  This file is part of PicoChess and is licensed under the GNU General Public
  License, version 3 or (at your option) any later version. See LICENSE.

  The server decides what may be done, see accounts/service.py and docs/accounts.md. Names are put
  into the page with textContent, never as HTML.
*/
(function () {
    'use strict';

    var WORDS = {
        de: {
            back: 'Zur Partie', trainer: 'Trainer', sign_in: 'Anmelden', sign_out: 'Abmelden', users: 'Benutzer', name: 'Name',
            password: 'Passwort', new_password: 'Neues Passwort', old_password: 'Bisheriges Passwort', own_password: 'Dein eigenes Passwort', show: 'Passwort zeigen',
            starting: 'PicoChess startet noch…', no_link: 'Keine Verbindung zu PicoChess.',
            sign_in_text: 'Melde dich mit deinem Namen aus dem Schachtrainer an.', forgotten: 'Passwort vergessen?',
            forgotten_text: 'Ein Verwalter setzt dir auf der Seite „Benutzer“ ein neues. Am Display des Schachcomputers geht das ohne Anmeldung: Menü > System > Benutzer.',
            forgotten_ssh: 'Hat kein Verwalter mehr ein Passwort und gibt es kein Display, zeigt dieser Befehl auf dem Schachcomputer (per SSH) einen neuen Einrichtungscode. Er gilt eine Stunde:',
            have_code: 'Einrichtungscode eingeben', back_to_sign_in: 'Zurück zur Anmeldung',
            first: 'Ersten Verwalter anlegen',
            first_text: 'Noch kann sich hier niemand anmelden. Dafür gibt es einmalig einen Einrichtungscode. Der Schachcomputer zeigt ihn am Display: Menü > System > Benutzer. Ohne Display zeigt ihn dieser Befehl auf dem Schachcomputer (per SSH):',
            again: 'Verwalter mit Einrichtungscode',
            again_text: 'Gibt es den Namen schon, bekommt dieser Benutzer das neue Passwort und wird Verwalter.',
            code: 'Einrichtungscode', set_up: 'Anlegen und anmelden',
            set_up_note: 'Nimm ein Passwort mit mindestens 8 Zeichen, das du sonst nirgends benutzt: Es geht unverschlüsselt durch dein Heimnetz.',
            needs_admin: 'Das darf nur ein Verwalter. Du bist als „{name}“ angemeldet.', needs_admin_short: 'Das darf nur ein Verwalter.',
            users_text: 'Die Benutzer sind die Spieler des Schachtrainers. Mit Passwort können sie sich auf Handy, Tablet und PC anmelden. Verwalter dürfen auch Einstellungen, WLAN, Updates und Ausschalten, alle anderen nur den Trainer.',
            here_text: 'Am Schachcomputer selbst braucht niemand ein Passwort.',
            setup_title: 'Auf einem anderen Gerät einrichten',
            setup_text: 'Öffne im Browser von Handy oder PC diese Adresse und gib dort den Code ein:',
            no_password: 'ohne Passwort, nur am Gerät', has_password: 'kann sich anmelden', is_admin: 'Verwalter',
            devices: 'angemeldete Geräte: {n}', device: 'angemeldete Geräte: 1', me: '(du)',
            give_password: 'Passwort geben', change_password: 'Passwort ändern', change: 'Mehr…', add: 'Neuer Benutzer',
            make_admin: 'Zum Verwalter machen', no_admin: 'Nicht mehr Verwalter', remove: 'Passwort wegnehmen',
            sign_out_all: 'Alle Geräte abmelden', cancel: 'Abbrechen', save: 'Speichern', close: 'Schließen', saved: 'Gespeichert.',
            password_note: 'Mindestens {n} Zeichen. Angemeldete Geräte müssen sich danach neu anmelden.',
            lichess_note: 'Ist ein Lichess-Konto verbunden, wird es dabei getrennt.',
            admin_title: '„{name}“ zum Verwalter machen?',
            admin_text: 'Verwalter dürfen alles ändern: Einstellungen, WLAN, Updates, Ausschalten und die Passwörter der anderen.',
            admin_short: 'Ein Verwalter braucht ein Passwort mit mindestens 8 Zeichen. Gib „{name}“ zuerst ein solches.',
            no_admin_title: '„{name}“ soll kein Verwalter mehr sein?', remove_title: 'Passwort von „{name}“ wegnehmen?',
            remove_text: 'Der Spieler und sein Lernstand bleiben. Anmelden geht dann nicht mehr.', yes: 'Ja',
            add_text: 'Ohne Passwort kann der Spieler nur am Schachcomputer üben.', optional: 'Passwort (kann leer bleiben)',
            delete_note: 'Spieler ändern oder löschen: im Trainer.', age: 'Stufe', kinder: 'Kinder', jugendliche: 'Jugendliche', erwachsene: 'Erwachsene',
            nobody: 'Es gibt noch keine Benutzer.',
            here_admin_text: 'Am Schachcomputer selbst meldet sich niemand an. Nur für Rechte und, je nach Einstellung, für neue Benutzer fragt er nach einem Passwort.',
            first_here_text: 'Es gibt noch keinen Verwalter. Leg ihn gleich hier an oder mit dem Code auf einem anderen Gerät. Ein Verwalter bestimmt, wer neue Benutzer anlegen darf.',
            who_adds: 'Wer darf neue Benutzer anlegen?', everyone: 'Jeder Benutzer', chosen_ones: 'Nur Verwalter und Berechtigte',
            everyone_text: 'Am Schachcomputer selbst geht es dann ohne Passwort.',
            chosen_text: 'Am Schachcomputer selbst ist dann das Passwort eines Verwalters oder Berechtigten nötig. Berechtigen: beim Benutzer unter „Mehr…“.',
            allow_adding: 'Darf Benutzer anlegen', forbid_adding: 'Darf keine Benutzer mehr anlegen', may_add: 'darf Benutzer anlegen',
            who_allows: 'Wer erlaubt das?', password_of: 'Passwort von „{name}“', added: '„{name}“ ist angelegt.',
            you_may_add: 'Du darfst neue Benutzer anlegen.'
        },
        en: {
            back: 'To the game', trainer: 'Trainer', sign_in: 'Sign in', sign_out: 'Sign out', users: 'Users', name: 'Name',
            password: 'Password', new_password: 'New password', old_password: 'Present password', own_password: 'Your own password', show: 'Show password',
            starting: 'PicoChess is still starting…', no_link: 'No connection to PicoChess.',
            sign_in_text: 'Sign in with your name in the chess trainer.', forgotten: 'Forgotten the password?',
            forgotten_text: 'An administrator gives you a new one on the page “Users”. On the display of the chess computer it works without signing in: Menu > System > Users.',
            forgotten_ssh: 'If no administrator has a password any more and there is no display, this command on the chess computer (by SSH) shows a new setup code. It counts for an hour:',
            have_code: 'Enter a setup code', back_to_sign_in: 'Back to signing in',
            first: 'Add the first administrator',
            first_text: 'Nobody can sign in here yet. A setup code opens the way once. The chess computer shows it on its display: Menu > System > Users. Without a display this command on the chess computer (by SSH) shows it:',
            again: 'Administrator with a setup code',
            again_text: 'If there is a user of this name, they get the new password and become an administrator.',
            code: 'Setup code', set_up: 'Add and sign in',
            set_up_note: 'Take a password of at least 8 characters that you use nowhere else: it goes through your home network unencrypted.',
            needs_admin: 'Only an administrator may do that. You are signed in as “{name}”.', needs_admin_short: 'Only an administrator may do that.',
            users_text: 'The users are the players of the chess trainer. With a password they can sign in on a phone, tablet or computer. Administrators may also change settings, Wi-Fi, updates and switch off, all others only use the trainer.',
            here_text: 'At the chess computer itself nobody needs a password.',
            setup_title: 'Set up on another device',
            setup_text: 'Open this address in the browser of a phone or computer and enter the code there:',
            no_password: 'no password, only at the device', has_password: 'can sign in', is_admin: 'administrator',
            devices: 'devices signed in: {n}', device: 'devices signed in: 1', me: '(you)',
            give_password: 'Give a password', change_password: 'Change password', change: 'More…', add: 'New user',
            make_admin: 'Make administrator', no_admin: 'No longer administrator', remove: 'Take password away',
            sign_out_all: 'Sign out all devices', cancel: 'Cancel', save: 'Save', close: 'Close', saved: 'Saved.',
            password_note: 'At least {n} characters. Devices that are signed in have to sign in again.',
            lichess_note: 'If a Lichess account is connected, this disconnects it.',
            admin_title: 'Make “{name}” an administrator?',
            admin_text: 'Administrators may change everything: settings, Wi-Fi, updates, switching off and the passwords of the others.',
            admin_short: 'An administrator needs a password of at least 8 characters. Give “{name}” one first.',
            no_admin_title: '“{name}” shall be no administrator any more?', remove_title: 'Take the password of “{name}” away?',
            remove_text: 'The player and the progress stay. Signing in does not work any more.', yes: 'Yes',
            add_text: 'Without a password the player can only practise at the chess computer.', optional: 'Password (may stay empty)',
            delete_note: 'Change or delete a player: in the trainer.', age: 'Level', kinder: 'Children', jugendliche: 'Teenagers', erwachsene: 'Adults',
            nobody: 'There are no users yet.',
            here_admin_text: 'At the chess computer itself nobody signs in. It asks for a password only for rights and, depending on the setting, for new users.',
            first_here_text: 'There is no administrator yet. Add one right here, or with the code on another device. An administrator decides who may add new users.',
            who_adds: 'Who may add new users?', everyone: 'Every user', chosen_ones: 'Only administrators and users they allow',
            everyone_text: 'At the chess computer itself it then works without a password.',
            chosen_text: 'At the chess computer itself the password of an administrator or of an allowed user is then needed. To allow a user, tap “More…” beside the name.',
            allow_adding: 'May add users', forbid_adding: 'May add no more users', may_add: 'may add users',
            who_allows: 'Who allows this?', password_of: 'Password of “{name}”', added: '“{name}” has been added.',
            you_may_add: 'You may add new users.'
        }
    };
    var COMMAND = 'cd /opt/picochess && venv/bin/python3 -m accounts code';
    var AGES = ['kinder', 'jugendliche', 'erwachsene'];

    var data = document.body.dataset;
    var text = WORDS[data.language] || (window.picoWords ? window.picoWords.dict(WORDS.en) : WORDS.en);  // fork: web/words
    var strip = document.getElementById('strip');
    var page = document.getElementById('page');
    var toastLine = document.getElementById('toast');
    var toastTimer = null;
    var closeDialog = null;
    var busy = false;

    function t(key, values) {
        var out = text[key] || key;
        Object.keys(values || {}).forEach(function (name) { out = out.split('{' + name + '}').join(values[name]); });
        return out;
    }

    function el(tag, className, content, parent) {
        var node = document.createElement(tag);
        if (className) { node.className = className; }
        if (content !== undefined && content !== null) { node.textContent = content; }
        if (parent) { parent.appendChild(node); }
        return node;
    }

    function button(parent, className, label, action) {
        var node = el('button', className, label, parent);
        node.type = 'button';
        node.addEventListener('click', action);
        return node;
    }

    function empty(node) { while (node.firstChild) { node.removeChild(node.firstChild); } }

    function toast(message) {
        if (!message) { return; }
        toastLine.textContent = message;
        toastLine.hidden = false;
        clearTimeout(toastTimer);
        toastTimer = setTimeout(function () { toastLine.hidden = true; }, 6000);
    }

    /** Asks the server. The answer has ok, status and data; without a connection the promise fails. */
    function api(address, body) {
        var options = { cache: 'no-store', headers: {} };
        if (body) {
            options.method = 'POST';
            options.body = JSON.stringify(body);
            options.headers['Content-Type'] = 'application/json';
        }
        return fetch(address, options).then(function (answer) {
            return answer.json().then(function (json) { return { ok: answer.ok, status: answer.status, data: json }; });
        });
    }

    /** Sends a command once, however often it is tapped, and says what went wrong. */
    function send(address, body, done) {
        if (busy) { return; }
        busy = true;
        api(address, body).then(function (answer) {
            busy = false;
            if (answer.ok) { done(answer.data); } else { toast(answer.data.text || t('no_link')); }
        }).catch(function () { busy = false; toast(t('no_link')); });
    }

    function renderStrip(title, keys) {
        empty(strip);
        var back = el('a', 'strip-key strip-back', '‹ ' + t('back'), strip);
        back.href = '/';
        (keys || []).forEach(function (key) {
            if (key.href) { el('a', 'strip-key', key.label, strip).href = key.href; } else { button(strip, 'strip-key', key.label, key.action); }
        });
        el('h1', '', title, strip);
    }

    function field(parent, label, type, name, autocomplete) {
        var node = el('label', 'field', label, parent);
        var input = el('input', '', null, node);
        input.type = type;
        input.name = name;
        input.autocomplete = autocomplete;
        input.setAttribute('autocapitalize', 'none');
        input.spellcheck = false;
        return input;
    }

    /** A box that shows what is typed into password fields: easier on a phone than typing everything twice. */
    function showBox(parent, inputs) {
        var label = el('label', 'show', null, parent);
        var box = el('input', '', null, label);
        box.type = 'checkbox';
        el('span', '', t('show'), label);
        box.addEventListener('change', function () {
            inputs.forEach(function (input) { input.type = box.checked ? 'text' : 'password'; });
        });
    }

    function form(parent, label, action) {
        var node = el('form', '', null, parent);
        node.addEventListener('submit', function (event) { event.preventDefault(); action(); });
        node.finish = function () { el('button', 'key primary', label, node).type = 'submit'; };
        return node;
    }

    /* -- signing in ----------------------------------------------------------- */

    function goOn() { window.location.replace(data.wanted || '/users'); }

    function startLogin() {
        renderStrip(t('sign_in'));
        api('/login/status').then(function (answer) {
            if (!answer.ok) {
                empty(page);
                el('p', 'wait', answer.data.text || t('starting'), page);
                setTimeout(startLogin, 2000);
                return;
            }
            var state = answer.data;
            if (state.signed_in && (state.admin || data.admin !== '1')) { goOn(); return; }
            if (state.has_admin) { signInForm(state); } else { setupForm(true); }
        }).catch(function () {
            empty(page);
            el('p', 'wait', t('no_link'), page);
            setTimeout(startLogin, 3000);
        });
    }

    function signInForm(state) {
        empty(page);
        renderStrip(t('sign_in'));
        var box = el('section', 'narrow', null, page);
        el('h2', '', t('sign_in'), box);
        if (data.admin === '1') { el('p', 'note', state.name ? t('needs_admin', { name: state.name }) : t('needs_admin_short'), box); }
        el('p', 'soft', t('sign_in_text'), box);
        var name, password;
        var node = form(box, t('sign_in'), function () {
            send('/login/action', { action: 'in', name: name.value, password: password.value }, goOn);
        });
        name = field(node, t('name'), 'text', 'username', 'username');
        password = field(node, t('password'), 'password', 'password', 'current-password');
        showBox(node, [password]);
        node.finish();
        var more = button(box, 'plain-key', t('forgotten'), function () {
            more.remove();
            el('p', '', t('forgotten_text'), box);
            el('p', '', t('forgotten_ssh'), box);
            el('code', 'command', COMMAND, box);
            button(box, 'key', t('have_code'), function () { setupForm(false, state); }).style.marginTop = '12px';
        });
        name.focus();
    }

    function setupForm(first, state) {
        empty(page);
        renderStrip(t('sign_in'));
        var box = el('section', 'narrow', null, page);
        el('h2', '', t(first ? 'first' : 'again'), box);
        el('p', '', t(first ? 'first_text' : 'again_text'), box);
        if (first) { el('code', 'command', COMMAND, box); }
        var code, name, password;
        var node = form(box, t('set_up'), function () {
            send('/login/action', { action: 'setup', code: code.value, name: name.value, password: password.value }, goOn);
        });
        code = field(node, t('code'), 'text', 'code', 'off');
        code.setAttribute('autocapitalize', 'characters');
        code.placeholder = 'XXXX-XXXX';
        name = field(node, t('name'), 'text', 'username', 'username');
        name.maxLength = 20;
        password = field(node, t('new_password'), 'password', 'password', 'new-password');
        showBox(node, [password]);
        el('p', 'soft', t('set_up_note'), node);
        node.finish();
        if (!first) { button(box, 'plain-key', t('back_to_sign_in'), function () { signInForm(state); }); }
        code.focus();
    }

    /* -- the users --------------------------------------------------------------- */

    function dialog(title, build) {
        if (closeDialog) { closeDialog(); }
        var back = el('div', 'dialog-back', null, document.body);
        var box = el('div', 'dialog', null, back);
        box.setAttribute('role', 'dialog');
        box.setAttribute('aria-modal', 'true');
        box.setAttribute('aria-label', title);
        el('h2', '', title, box);
        var born = Date.now();
        function close() {
            document.removeEventListener('keydown', key);
            back.remove();
            if (closeDialog === close) { closeDialog = null; }
        }
        function key(event) { if (event.key === 'Escape') { close(); } }
        document.addEventListener('keydown', key);
        // A second tap of a double tap must not answer the question.
        back.addEventListener('click', function (event) {
            if (Date.now() - born < 400) { event.stopPropagation(); event.preventDefault(); }
        }, true);
        closeDialog = close;
        build(box, close);
        var first = box.querySelector('[data-safe], input');
        if (first) { first.focus(); }
    }

    function choices(box, close, label, danger, action) {
        var row = el('div', 'choices', null, box);
        button(row, '', t('cancel'), close).setAttribute('data-safe', '');
        if (action) { button(row, danger ? 'danger' : 'primary', label, action); } else { el('button', danger ? 'danger' : 'primary', label, row).type = 'submit'; }
    }

    /** The users who can allow something at the display, where nobody is signed in. */
    function administrators(state) { return state.users.filter(function (user) { return user.admin; }); }
    function adders(state) { return state.users.filter(function (user) { return state.confirm.indexOf(user.kennung) >= 0; }); }

    /** Whose password the server wants before rights change: true for the own one, a list at the display, else nothing. */
    function askFor(state) { return state.here ? administrators(state) : Boolean(state.me); }

    /** Asks at the display who allows something, see Accounts._confirm(). Returns what puts the answer into a command. */
    function approval(node, people) {
        var by = people[0], label = null;
        if (people.length > 1) {
            el('h3', '', t('who_allows'), node);
            var row = el('div', 'row ages', null, node);
            var draw = function () {
                empty(row);
                people.forEach(function (one) {
                    button(row, 'key' + (one === by ? ' chosen' : ''), one.name, function () { by = one; draw(); }).setAttribute('aria-pressed', String(one === by));
                });
                if (label) { label.textContent = t('password_of', { name: by.name }); }
            };
            draw();
        }
        var place = el('label', 'field', null, node);
        label = el('span', '', t('password_of', { name: by.name }), place);
        var own = el('input', '', null, place);
        own.type = 'password';
        own.name = 'old';
        own.autocomplete = 'off';
        return { input: own, fill: function (body) { body.by = by.kennung; body.old = own.value; } };
    }

    /** With `ask` the answer needs a password, see askFor(). */
    function question(title, message, label, danger, body, ask) {
        dialog(title, function (box, close) {
            if (message) { el('p', '', message, box); }
            if (!ask || ask.length === 0) {
                choices(box, close, label, danger, function () { change(body, close); });
                return;
            }
            var own = null, allowed = null;
            var node = form(box, '', function () {
                if (allowed) { allowed.fill(body); } else { body.old = own.value; }
                change(body, close);
            });
            if (ask !== true) {
                allowed = approval(node, ask);
                showBox(node, [allowed.input]);
                choices(node, close, label, danger);
                return;
            }
            own = field(node, t('own_password'), 'password', 'old', 'current-password');
            showBox(node, [own]);
            choices(node, close, label, danger);
        });
    }

    function change(body, close, message) {
        send('/users/action', body, function (answer) {
            if (close) { close(); }
            toast(message || t('saved'));
            if (answer.again) { startUsers(); } else { renderUsers(answer); }
        });
    }

    function startUsers() {
        api('/users/status').then(function (answer) {
            if (answer.ok) { renderUsers(answer.data); return; }
            if (answer.status === 401) { window.location.replace('/login?next=%2Fusers'); return; }
            empty(page);
            renderStrip(t('users'));
            el('p', 'wait', answer.data.text || t('starting'), page);
            setTimeout(startUsers, 2000);
        }).catch(function () {
            toast(t('no_link'));
            setTimeout(startUsers, 3000);
        });
    }

    function renderUsers(state) {
        empty(page);
        var keys = [{ label: t('trainer'), href: '/trainer' }];
        if (state.me) {
            keys.push({ label: t('sign_out'), action: function () {
                send('/login/action', { action: 'out' }, function () { window.location.replace('/'); });
            } });
        }
        renderStrip(t('users'), keys);
        var box = el('section', 'users', null, page);
        el('h2', 'phone-title', t('users'), box);
        if (state.code) {
            var setup = el('div', 'note setup', null, box);
            el('h2', '', t('first'), setup);
            el('div', '', t('first_here_text'), setup);
            button(el('div', 'row', null, setup), 'key primary', t('first'), firstAdmin);
            el('h2', '', t('setup_title'), setup);
            el('div', '', t('setup_text'), setup);
            el('div', 'address', state.address ? 'http://' + state.address + '/users' : '', setup);
            el('div', 'code', state.code, setup);
        }
        if (state.admin) { el('p', 'soft', t('users_text') + (state.here ? ' ' + t(state.has_admin ? 'here_admin_text' : 'here_text') : ''), box); }
        if (!state.users.length) { el('p', '', t('nobody'), box); }
        var list = el('ul', '', null, box);
        state.users.forEach(function (user) { userRow(list, user, state); });
        if (state.may_add) {
            if (!state.admin) { el('p', 'soft', t('you_may_add'), box); }
            var row = el('div', 'row', null, box);
            button(row, 'key primary', t('add'), function () { addUser(state); });
        }
        if (state.admin) { el('p', 'soft', t('delete_note'), box); }
        if (state.admin && state.has_admin) { whoAdds(box, state); }
    }

    /** The setting of the administrators: every user may add users, or only some. */
    function whoAdds(box, state) {
        el('h2', '', t('who_adds'), box);
        var row = el('div', 'row ages', null, box);
        [true, false].forEach(function (everyone) {
            var on = everyone === state.everyone_adds;
            button(row, 'key' + (on ? ' chosen' : ''), t(everyone ? 'everyone' : 'chosen_ones'), function () {
                var body = { action: 'adding', everyone: everyone };
                if (on) { return; }
                if (state.here) {
                    question(t('who_adds') + ' ' + t(everyone ? 'everyone' : 'chosen_ones'), '', t('save'), false, body, askFor(state));
                } else {
                    change(body);
                }
            }).setAttribute('aria-pressed', String(on));
        });
        el('p', 'soft', t(state.everyone_adds ? 'everyone_text' : 'chosen_text'), box);
    }

    /** The first administrator, at the display itself. */
    function firstAdmin() {
        dialog(t('first'), function (box, close) {
            var name = null, password = null;
            var node = form(box, '', function () {
                change({ action: 'first', name: name.value, password: password.value }, close);
            });
            name = field(node, t('name'), 'text', 'name', 'off');
            name.maxLength = 20;
            password = field(node, t('new_password'), 'password', 'password', 'new-password');
            showBox(node, [password]);
            el('p', 'soft', t('set_up_note') + ' ' + t('again_text'), node);
            choices(node, close, t('save'));
        });
    }

    function userRow(list, user, state) {
        var item = el('li', '', null, list);
        var words = el('div', '', null, item);
        var mine = user.kennung === state.me;
        el('b', '', user.name + (mine ? ' ' + t('me') : ''), words);
        var about = t(user.admin ? 'is_admin' : user.password ? 'has_password' : 'no_password');
        if (user.may_add && !user.admin && !state.everyone_adds) { about += ', ' + t('may_add'); }
        if (user.devices) { about += ', ' + (user.devices === 1 ? t('device') : t('devices', { n: user.devices })); }
        el('small', '', about, words);
        button(item, 'key', t(user.password ? 'change_password' : 'give_password'), function () { passwordForm(user, mine, state); });
        if (user.password) { button(item, 'key', t('change'), function () { more(user, mine, state); }); }
    }

    function passwordForm(user, mine, state) {
        dialog(t(user.password ? 'change_password' : 'give_password') + ': ' + user.name, function (box, close) {
            var old = null, password = null;
            var node = form(box, '', function () {
                var body = { action: 'password', kennung: user.kennung, password: password.value };
                if (old) { body.old = old.value; }
                change(body, close);
            });
            if (state.me && (mine || user.admin)) { old = field(node, t(mine ? 'old_password' : 'own_password'), 'password', 'old', 'current-password'); }
            password = field(node, t('new_password'), 'password', 'password', 'new-password');
            showBox(node, old ? [old, password] : [password]);
            el('p', 'soft', t('password_note', { n: user.admin ? 8 : 4 }), node);
            if (user.password && !mine) { el('p', 'soft', t('lichess_note'), node); }    // see Accounts._drop_link()
            choices(node, close, t('save'));
        });
    }

    function more(user, mine, state) {
        dialog(user.name, function (box, close) {
            var row = el('div', 'choices', null, box);
            if (state.admin && !user.admin) {
                button(row, '', t('make_admin'), function () {
                    if (user.strong) {
                        question(t('admin_title', { name: user.name }), t('admin_text'), t('make_admin'), false, { action: 'admin', kennung: user.kennung, on: true }, askFor(state));
                    } else {
                        close();
                        toast(t('admin_short', { name: user.name }));
                    }
                });
            }
            if (state.admin && user.admin) {
                button(row, '', t('no_admin'), function () {
                    question(t('no_admin_title', { name: user.name }), '', t('yes'), true, { action: 'admin', kennung: user.kennung, on: false }, askFor(state));
                });
            }
            if (state.admin && state.has_admin && !user.admin && !state.everyone_adds) {
                button(row, '', t(user.may_add ? 'forbid_adding' : 'allow_adding'), function () {
                    var body = { action: 'may_add', kennung: user.kennung, on: !user.may_add };
                    if (state.here) {
                        question(user.name + ': ' + t(user.may_add ? 'forbid_adding' : 'allow_adding'), '', t('yes'), false, body, askFor(state));
                    } else {
                        change(body, close);
                    }
                });
            }
            button(row, '', t('sign_out_all'), function () { change({ action: 'sign_out_all', kennung: user.kennung }, close); });
            if (state.admin) {
                button(row, 'danger', t('remove'), function () {
                    question(t('remove_title', { name: user.name }), t('remove_text') + (mine ? '' : ' ' + t('lichess_note')), t('remove'), true, { action: 'remove', kennung: user.kennung }, user.admin && askFor(state));
                });
            }
            button(row, '', t('close'), close).setAttribute('data-safe', '');
        });
    }

    function addUser(state) {
        dialog(t('add'), function (box, close) {
            var age = 'erwachsene', name = null, password = null, allowed = null;
            var people = adders(state);
            var node = form(box, '', function () {
                var body = { action: 'add', name: name.value, age: age, password: password.value };
                if (allowed) { allowed.fill(body); }
                change(body, close, t('added', { name: name.value.trim() }));
            });
            name = field(node, t('name'), 'text', 'name', 'off');
            name.maxLength = 20;
            el('h3', '', t('age'), node);
            var row = el('div', 'row ages', null, node);
            function draw() {
                empty(row);
                AGES.forEach(function (one) {
                    button(row, 'key' + (one === age ? ' chosen' : ''), t(one), function () { age = one; draw(); }).setAttribute('aria-pressed', String(one === age));
                });
            }
            draw();
            password = field(node, t('optional'), 'password', 'password', 'new-password');
            el('p', 'soft', t('add_text'), node);
            if (people.length) { allowed = approval(node, people); }
            showBox(node, allowed ? [password, allowed.input] : [password]);
            choices(node, close, t('save'));
        });
    }

    if (data.page === 'login') { startLogin(); } else { startUsers(); }
}());
