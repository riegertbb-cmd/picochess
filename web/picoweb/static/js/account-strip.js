/*
  Who has signed in, and what happens when PicoChess refuses a choice made in the menu.
  Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
  This file is part of PicoChess and is licensed under the GNU General Public
  License, version 3 or (at your option) any later version. See LICENSE.

  A strip below the head of the menu says who has signed in, with the keys to sign in and out. When PicoChess
  refuses a choice, the menu stays open and the strip says so. After signing in the choice is made again: until
  then it waits in this tab of the browser, for a few minutes only. The same keys open at the player's own name in
  the clock of the look "Ivory and Black". Words come from web/account_texts.py.
*/
(function () {
    'use strict';

    var STORE = 'pico-choice';
    var KEPT_MS = 10 * 60 * 1000;
    // Settings only. Nothing that ends a game, moves a piece or switches the computer off may happen by itself later.
    var AGAIN = ['new_engine', 'new_engine_book', 'new_time', 'picotutor', 'set_mode', 'lang', 'beep', 'set_voice', 'set_player',
        'voice_speed', 'voice_volume', 'rspeed', 'rsound', 'rdisplay', 'rwindow', 'phone_speaker', 'audio_backend',
        'announcements', 'clock_hands', 'set_engine_favorite'];

    // Who plays may choose these without an administrator, see PLAYER_SETS in server.py
    var VOICE = ['set_voice', 'voice_speed', 'voice_volume'];

    var catalog = {};
    var me = null;         // what /login/status says
    var refused = '';      // 'user' or 'admin' while the menu shows a refusal, 'other' when signing in would not help
    var choices = [];      // the settings that were refused since the menu was opened
    var voice = false;     // a setting of the voice was refused ...
    var more = false;      // ... and something else
    var drawnVoice = null; // what the strip was drawn for
    var field = null;      // the field at the own name

    function t(key) { return catalog[key] || key; }

    function make(tag, className, parent, text) {
        var element = document.createElement(tag);
        element.className = className;
        if (text) { element.textContent = text; }
        parent.appendChild(element);
        return element;
    }

    function key(parent, word, press, blue) {
        var button = make('button', 'pa-key' + (blue ? ' pa-blue' : ''), parent, t(word));
        button.type = 'button';
        button.addEventListener('click', function (event) { event.stopPropagation(); press(); });
    }

    function overlay() { return document.getElementById('pico-menu-overlay'); }
    function menuIsOpen() { return Boolean(overlay() && overlay().classList.contains('open')); }
    function info() { return window._picoSystemInfo || {}; }

    /** Who has the board instead of PicoChess, so that engine, mode and time have to wait. */
    function guest() {
        if ((info().appboard || {}).enabled) { return 'account.app_on'; }
        if ((info().trainer || {}).enabled) { return 'account.trainer_on'; }
        if ((info().lichess || {}).enabled) { return 'account.lichess_on'; }
        return window.PicoControl.watches() ? 'control.menu' : '';
    }

    /* -- signing in and out ------------------------------------------------- */

    function signIn() {
        try {
            if (choices.length) {
                window.sessionStorage.setItem(STORE, JSON.stringify({
                    at: Date.now(), choices: choices, side: window.picoOverlay.waitingFor()
                }));
            }
        } catch (error) { /* the browser keeps nothing: the choice has to be made again */ }
        // Without an administrator the same page is where the first one is set up
        window.location.href = '/login?admin=1&next=' + encodeURIComponent(window.location.pathname + window.location.search);
    }

    function signOut() {
        closeField();
        return fetch('/login/action', {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: 'out' })
        }).then(function (answer) {
            window.PicoGame.say(t(answer.ok ? 'account.signed_out' : 'account.no_answer'));
        }, function () {
            window.PicoGame.say(t('account.no_answer'));
        }).then(load);
    }

    function users() { window.location.href = '/users'; }

    function load() {
        return fetch('/login/status').then(function (answer) { return answer.ok ? answer.json() : null; })
            .catch(function () { return null; })
            .then(function (status) {
                me = status;
                show();
                return me;
            });
    }

    /* -- the strip in the menu ---------------------------------------------- */

    function strip() {
        var line = document.getElementById('pico-account');
        if (!line && overlay()) {
            line = document.createElement('div');
            line.id = 'pico-account';
            line.dataset.plain = '1';  // names are not translated, and the words are already
            line.setAttribute('role', 'status');
            var head = overlay().querySelector('.pico-overlay-header');
            head.parentNode.insertBefore(line, head.nextSibling);
        }
        return line;
    }

    function show() {
        var line = strip();
        if (!line) { return; }
        var mayVoice = drawnVoice = window.PicoControl.setsVoice();
        line.textContent = '';
        line.className = refused ? 'pa-refused' : '';
        line.hidden = false;
        if (refused) {
            var words = t(voice && !more && refused !== 'other' ? 'account.refused_voice' : { user: 'account.refused_user', admin: 'account.refused_admin', other: window.PicoControl.watches() ? 'control.menu' : 'account.refused' }[refused]);
            make('span', 'pa-text', line, words + (choices.length && refused !== 'other' ? ' ' + t('account.later') : ''));
            if (refused !== 'other') { key(line, 'account.sign_in', signIn, true); }
            key(line, refused === 'other' ? 'account.ok' : 'play.cancel', forget);
        } else if (guest()) {
            make('span', 'pa-text', line, t(guest()));
        } else if (!me || me.here) {
            line.hidden = true;  // at the chess computer itself nobody has to sign in
        } else if (!me.signed_in) {
            make('span', 'pa-text', line, t(mayVoice ? 'account.voice_guest' : 'account.sign_in_first'));
            key(line, 'account.sign_in', signIn, true);
        } else {
            make('strong', 'pa-name', line, me.name || t('account.signed_in'));
            make('span', 'pa-text', line, me.admin ? '' : t(mayVoice ? 'account.voice_user' : 'account.not_admin'));
            if (me.name) { key(line, 'account.sign_out', signOut); }
        }
    }

    function forget() {
        refused = '';
        choices = [];
        voice = more = false;
        show();
    }

    /** PicoChess has refused something that was chosen in the menu. body is what was sent. */
    function refuse(body, who) {
        var values = new URLSearchParams(body || '');
        var action = values.get('action');
        if (VOICE.indexOf(action) >= 0) { voice = true; } else if (action) { more = true; }
        refused = who || 'other';
        if (refused !== 'other' && AGAIN.indexOf(action) >= 0) {
            var kind = action + ' ' + (values.get('tutor') || values.get('type') || values.get('profile_id') || '');
            choices = choices.filter(function (one) { return one.kind !== kind; });
            choices.push({ kind: kind, body: body });
        }
        show();
    }

    // login.js asks here first. While the menu is open the strip says it, and not a second bar below as well.
    document.addEventListener('picologin', function (event) {
        if (!menuIsOpen()) { return; }
        event.preventDefault();
        refuse('', event.detail);
    });

    // A game has begun or ended while the menu is open. Drawn only when that changes: a key must not vanish below the finger.
    document.addEventListener('picoinfo', function () {
        if (menuIsOpen() && !refused && drawnVoice !== window.PicoControl.setsVoice()) { show(); }
    });

    /** The page is back from signing in: makes the refused choices now, one after the other. */
    function makeUp() {
        var kept = null;
        try {
            kept = JSON.parse(window.sessionStorage.getItem(STORE));
            window.sessionStorage.removeItem(STORE);
        } catch (error) { /* nothing was kept */ }
        if (!kept || !Array.isArray(kept.choices) || !(Math.abs(Date.now() - kept.at) < KEPT_MS)) { return Promise.resolve(); }
        return load().then(function () {
            if (!me || !me.admin) { return; }
            var all = kept.choices.filter(function (one) {
                return AGAIN.indexOf(new URLSearchParams(one.body).get('action')) >= 0;
            });
            var loading = all.some(function (one) { return one.kind.indexOf('new_engine ') === 0; });
            if (loading) { window.PicoGame.engineChosen(); }
            return all.reduce(function (before, one) {
                return before.then(function (fine) {
                    return fetch('/channel', {
                        method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: one.body
                    }).then(function (answer) { return fine && answer.ok; }, function () { return false; });
                });
            }, Promise.resolve(true)).then(function (fine) {
                document.dispatchEvent(new CustomEvent('picosettings'));
                if (kept.side) { window.PicoGame.newGame(kept.side); }
                if (!fine || !kept.side) { window.PicoGame.say(t(fine ? 'account.done' : 'account.refused')); }  // the question shows it
            });
        });
    }

    /* -- the field at the own name ------------------------------------------ */

    function closeField() {
        if (!field) { return; }
        field.remove();
        field = null;
        document.removeEventListener('pointerdown', beside, true);
        document.removeEventListener('keydown', escape, true);
    }

    function beside(event) {
        if (!field.contains(event.target) && !event.target.closest('.iv-account')) { closeField(); }
    }

    function escape(event) {
        if (event.key === 'Escape') { event.stopPropagation(); closeField(); }
    }

    /** Opens the field below an element of the page, or closes it again. */
    function openAt(anchor) {
        if (field) { closeField(); return; }
        field = make('div', '', document.body);
        field.id = 'pa-field';
        field.setAttribute('role', 'dialog');
        field.setAttribute('aria-label', t('account.title'));
        document.addEventListener('pointerdown', beside, true);
        document.addEventListener('keydown', escape, true);
        var mine = field;
        load().then(function () {
            if (field !== mine) { return; }
            var here = !me || me.here;
            make('strong', 'pa-name', field, here ? t('account.title') : me.name || t(me.signed_in ? 'account.signed_in' : 'account.nobody'));
            if (here) { make('span', 'pa-text', field, t(me ? 'account.at_computer' : 'account.no_answer')); }
            var keys = make('div', 'pa-keys', field);
            if (!here && !me.signed_in) { key(keys, 'account.sign_in', signIn, true); }
            if (!here && me.signed_in && me.name) { key(keys, 'account.sign_out', signOut); }
            if (me && me.signed_in) { key(keys, 'account.users', users); }
            var at = anchor.getBoundingClientRect();
            field.style.left = Math.max(8, Math.min(at.left, window.innerWidth - field.offsetWidth - 8)) + 'px';
            field.style.top = Math.max(8, Math.min(at.bottom, window.innerHeight - field.offsetHeight - 8)) + 'px';
            field.querySelector('button, strong').focus();
        });
    }

    /** The words come after the page. What waited for signing in starts with them, because it says something. */
    var started = false;
    function setWords(words) {
        catalog = words || {};
        show();
        if (!started) { started = true; makeUp(); }
    }

    window.PicoAccount = { opened: function () { forget(); load(); }, refuse: refuse, guest: guest, openAt: openAt, setWords: setWords };
}());
