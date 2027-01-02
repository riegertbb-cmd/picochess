/*
  Who controls the game against the engine, and how another device asks for it.
  Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
  Copyright (C) 2026 Andreas Rieger and Claude (AI by Anthropic)
  This file is part of PicoChess and is licensed under the GNU General Public
  License, version 3 or (at your option) any later version. See LICENSE.

  Only who plays may move, take back, resign and so on; all others watch. gamecontrol.py decides that and tells every
  page what holds for it: PicoControl.news(). This script draws a strip above the keys. Who watches reads there who
  plays, with a key to ask; who plays reads who asks, and answers. A strip and no dialog, because time goes on.
  Words come from web/control_texts.py.
*/
(function () {
    'use strict';

    var TICK_MS = 500;

    var words = {};
    var status = {};
    var until = 0;         // when the time of the request is up, on the clock of this page
    var strip = null;      // keeps its place above the keys, and the box in it grows upwards
    var box = null;
    var shown = '';        // what the strip was drawn for
    var hereSent = false;  // who plays has tapped beside the question

    function byId(id) { return document.getElementById(id); }

    function t(key, values) {
        var text = words[key.indexOf('.') < 0 ? 'control.' + key : key] || key;
        Object.keys(values || {}).forEach(function (name) { text = text.split('{' + name + '}').join(values[name]); });
        return text;
    }

    function make(tag, className, parent, text) {
        var element = document.createElement(tag);
        if (className) { element.className = className; }
        if (text) { element.textContent = text; }
        if (parent) { parent.appendChild(element); }
        return element;
    }

    /* -- how things stand -------------------------------------------------- */

    /** Somebody else plays, or is just beginning. Nothing on this page touches the game then. */
    function watches() { return Boolean(status.watches); }

    /** This device plays, so it may set the voice, its speed and the volume, see PLAYER_SETS in server.py. */
    function setsVoice() { return Boolean(status.voice); }

    /** PicoChess tells how things stand for this page. */
    function news(now) {
        var watched = watches();
        status = now || {};
        var request = status.asked || status.asking;
        until = request ? performance.now() + request.left * 1000 : 0;
        if (!status.asked) { hereSent = false; }
        window.PicoSound.playedHere(Boolean(status.speaks));
        draw();
        if (watched !== watches() && window.chessground1) {
            window.updateChessGround();  // the pieces can be moved now, or no longer
            window.PicoGame.refresh();
        }
        document.dispatchEvent(new CustomEvent('picoinfo', { detail: {} }));  // the menu, and the other scripts
    }

    function load() {
        return fetch('/control/status', { cache: 'no-store' }).then(function (answer) { return answer.ok ? answer.json() : null; })
            .then(function (now) { if (now) { news(now); } }).catch(function () {});
    }

    /* -- commands ---------------------------------------------------------- */

    /** Sends a command; resolves to true when it was done. quiet: why not is shown by who asks. */
    function send(what, values, quiet) {
        return fetch('/control/action', { method: 'POST', body: new URLSearchParams(Object.assign({ do: what }, values)) })
            .then(function (answer) { return answer.json(); })
            .then(function (data) {
                if (data.status) { news(data.status); }
                if (data.text && !quiet) { window.PicoGame.say(data.text); }
                return data.success ? true : data.error === 'password_wrong' ? null : false;
            }).catch(function () { return false; });
    }

    /** Asks for the password at the display, where nobody has signed in, and sends it with the command. */
    function withPassword(name, word, what, values) {
        var body = make('form');
        var label = make('label', 'ct-password', body);
        make('span', 'gk-label', label, t('password'));
        var field = make('input', '', label);
        field.type = 'password';
        field.autocomplete = 'off';
        return window.PicoAsk({
            title: t('password_title', { name: name }), body: body, field: field,
            choices: [{ word: t('play.cancel') }, { word: word, value: 'go', kind: 'main' }]
        }).then(function (value) {
            if (!value) { return false; }
            return send(what, Object.assign({ password: field.value }, values)).then(function (done) {
                return done === null ? withPassword(name, word, what, values) : done;  // a wrong password: once more
            });
        });
    }

    /** What the key of who watches does. Also for "New game" there. */
    function ask() {
        if (status.offer === 'here') { return send('ask'); }
        if (status.why_not) { window.PicoGame.say(t(status.why_not)); return Promise.resolve(false); }
        if (status.asking) { window.PicoGame.say(t('asking')); return Promise.resolve(false); }
        if (status.offer === 'take') { return send('ask'); }
        if (status.offer !== 'own') { window.PicoGame.say(t('not_now')); return Promise.resolve(false); }
        return window.PicoAsk({
            title: t('own_title'),
            text: t('own_text', { name: status.player || t('the_player'),  // as ANSWER_AT_BOARD and ANSWER_ON_SCREEN in gamecontrol.py
                time: status.board ? t('five_minutes') : t('one_minute') }),
            still: function () { return status.offer === 'own' && !status.asking; },
            choices: [{ word: t('play.cancel') }, { word: t('ask'), value: 'ask', kind: 'main' }]
        }).then(function (value) { return value ? send('ask') : false; });
    }

    function isDisplay() { return ['localhost', '127.0.0.1', '[::1]'].indexOf(window.location.hostname) >= 0; }

    function resume(one) {
        return isDisplay() ? withPassword(one.name, t('resume'), 'resume', { kennung: one.kennung }) : send('resume');
    }

    function drop(one) {
        if (isDisplay()) { return withPassword(one.name, t('drop'), 'drop', { kennung: one.kennung }); }
        return window.PicoAsk({
            title: t('drop_title'), choices: [{ word: t('play.cancel') }, { word: t('drop'), value: 'drop', kind: 'danger' }]
        }).then(function (value) { return value ? send('drop') : false; });
    }

    /** The rows in the question for a new game that lead back to an interrupted one. */
    function addRows(body, row) {
        (status.parked || []).forEach(function (one) {
            row(body, t('parked_row'), function () { resume(one); }, t('resume')).textContent = one.name;
        });
    }

    /* -- the strip above the keys ------------------------------------------------ */

    function whoPlays() {
        if (!status.runs) { return t('held'); }
        if (status.offer === 'here') { return t('elsewhere'); }
        return status.player ? t('watch_user', { name: status.player }) : t('watch_' + (status.where || 'device'));
    }

    /** {text, keys: [[word, what it does, main]], time} or null */
    function content() {
        var asked = status.asked;
        if (window.PicoLichess.isOn()) { return null; }
        if (asked) {
            var kind = asked.kind === 'own' ? 'asked_own' : status.board ? 'asked_board' : 'asked_take';
            return { text: t(kind, { name: asked.name || t('somebody') }), time: true, keys: [
                [t('yes'), function () { send('yes'); }], [t('no'), function () { send('no'); }, true],
                [t('never'), function () { send('never'); }]] };
        }
        if (watches()) {
            if (status.asking) { return { text: t('asking'), time: true, keys: [[t('play.cancel'), function () { send('cancel'); }]] }; }
            var keys = [];
            if (status.offer) { keys.push([t(status.offer === 'take' && status.board ? 'take_board' : status.offer), ask, true]); }
            if (status.offer === 'own' && isDisplay()) {
                keys.push([t('mine'), function () { withPassword(status.player, t('here'), 'mine'); }]);
            }
            return { text: whoPlays(), keys: keys };
        }
        var parked = (status.parked || [])[0];
        if (parked && !isDisplay() && !status.runs) {
            return { text: t('parked'), keys: [
                [t('resume'), function () { resume(parked); }, true], [t('drop'), function () { drop(parked); }]] };
        }
        return null;
    }

    function timeLeft() {
        var left = Math.max(0, Math.ceil((until - performance.now()) / 1000));
        return t(status.asked ? 'happens' : 'left', { time: Math.floor(left / 60) + ':' + ('0' + left % 60).slice(-2) });
    }

    function draw() {
        var now = content();
        document.body.classList.toggle('ct-strip-on', Boolean(now));
        document.body.classList.toggle('ct-watches', watches() && !window.PicoLichess.isOn());
        if (!now) {
            if (strip) { strip.hidden = true; }
            shown = '';
            return;
        }
        if (!strip) {
            strip = make('div', 'ct-strip');
            box = make('div', 'lv-strip', strip);  // looks like that of lichess-view.js
            strip.setAttribute('role', 'status');
            strip.dataset.plain = '1';  // names are not translated, and the words are already
            var ivory = document.querySelector('#ivory .iv-keys');
            if (ivory) { ivory.insertBefore(strip, ivory.firstChild); } else { byId('row-game-keys').before(strip); }
        }
        strip.hidden = false;
        var drawnFor = JSON.stringify([now.text, now.keys.map(function (key) { return key[0]; })]);
        if (drawnFor !== shown) {
            shown = drawnFor;
            box.textContent = '';
            box.classList.toggle('ct-many', now.keys.length > 2);
            var text = make('span', 'lv-text', box, now.text);
            if (now.time) { make('span', 'ct-time', text); }
            now.keys.forEach(function (one) {
                var key = make('button', 'lv-key' + (one[2] ? ' lv-main' : ''), box, one[0]);
                key.type = 'button';
                // A key must not do what the one before it in the same place would have done
                var since = performance.now();
                key.addEventListener('click', function () { if (performance.now() - since > 500) { one[1](); } });
            });
        }
        var time = box.querySelector('.ct-time');
        if (time && time.textContent !== timeLeft()) { time.textContent = timeLeft(); }
    }

    /* -- what PicoChess says --------------------------------------------------------- */

    /** PicoChess answers a request. */
    function say(key) {
        window.PicoGame.say(t(key));
        if (key === 'begin') { window.PicoGame.newGame(); }
    }

    /** A command was refused because somebody else plays: the page shows again how things really stand. */
    function refused(answer) {
        var header = answer && (answer.getResponseHeader ? answer.getResponseHeader('X-PicoChess-Control')
            : answer.headers && answer.headers.get('X-PicoChess-Control'));
        if (!header) { return false; }
        window.PicoGame.say(t(header === 'over' ? 'refused_over' : 'refused_here'));
        load().then(function () { if (!window.webExploreMode) { window.goToDGTFen(); } });
        return true;
    }

    // Who plays and touches the page while somebody asks is still there.
    document.addEventListener('pointerdown', function (event) {
        if (!status.asked || hereSent || event.target.closest('.ct-strip, .gk-ask')) { return; }
        hereSent = true;
        send('here', {}, true);
    }, true);

    window.PicoControl = {
        watches: watches, setsVoice: setsVoice, news: news, say: say, ask: ask, refused: refused, addRows: addRows,
        words: function (key) { return t(key); },
        setWords: function (catalog) { words = catalog || {}; shown = ''; draw(); }
    };

    document.addEventListener('DOMContentLoaded', function () {
        window.jQuery(document).ajaxError(function (_event, answer) { refused(answer); });
        setInterval(draw, TICK_MS);
        load();
    });
}());
