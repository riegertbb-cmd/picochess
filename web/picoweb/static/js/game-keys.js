/*
  Keys to start and end a game on the main page: new game with the choice of the
  colour, resign, offer a draw. Everything that ends a game asks first.
  Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
  This file is part of PicoChess and is licensed under the GNU General Public
  License, version 3 or (at your option) any later version. See LICENSE.

  Both looks use it. PicoAsk() is the dialog, PicoGame holds the commands. The
  keys newGameBtn, drawBtn and resignBtn are in clock.html; the look "Ivory and
  Black" presses them. Words come from web/game_texts.py.
*/
(function () {
    'use strict';

    // A tap that opened a dialog must not answer it, and a double tap does not count as an answer either.
    var GUARD_MS = 500;
    var TOAST_MS = 5000;
    var WITH_ENGINE = ['normal', 'brain', 'training'];
    var WITHOUT_RESULT = ['ponder', 'pgnreplay'];  // analysis and replay, nobody plays there
    var BOTH_HERE = ['analysis', 'kibitz', 'observe', 'remote'];  // both sides are moved at this board

    var catalog = {};
    var open = null;       // the dialog on the screen
    var toastTimer = null;

    function byId(id) { return document.getElementById(id); }

    function t(key) { return catalog[key] || key; }

    function make(tag, className, parent, text) {
        var element = document.createElement(tag);
        if (className) { element.className = className; }
        if (text) { element.textContent = text; }
        if (parent) { parent.appendChild(element); }
        return element;
    }

    function button(parent, className, text, press) {
        var element = make('button', className, parent, text);
        element.type = 'button';
        element.addEventListener('click', press);
        return element;
    }

    /* -- the dialog -------------------------------------------------------- */

    /**
     * Asks a question. choices are {word, value, kind}; the kind "danger" is red, "main" is blue. The first
     * choice without a kind is the safe one: it has the focus, and Escape or a tap beside the dialog mean it.
     * Answers with the value of the choice, or '' for the safe one.
     */
    function ask(options) {
        if (open) { open.end(''); }
        return new Promise(function (answer) {
            var before = document.activeElement;
            var since = performance.now();
            var root = make('div', 'gk-ask', document.body);
            root.setAttribute('role', 'dialog');
            root.setAttribute('aria-modal', 'true');
            var box = make('div', 'gk-box', root);
            var title = make('h2', '', box, options.title);
            title.id = 'gk-title';
            root.setAttribute('aria-labelledby', title.id);
            if (options.text) { make('p', '', box, options.text); }
            if (options.body) { box.appendChild(options.body); }
            var keys = make('div', 'gk-choices', box);
            var mine = { purpose: options.purpose || '', end: end };
            open = mine;

            function end(value) {
                if (open !== mine) { return; }
                open = null;
                root.remove();
                if (before && before.focus && document.contains(before)) { before.focus({ preventScroll: true }); }
                answer(value);
            }
            function choose(value) {
                if (performance.now() - since >= GUARD_MS) { end(value); }
            }
            options.choices.forEach(function (choice) {
                var key = button(keys, 'gk-choice' + (choice.kind ? ' gk-' + choice.kind : ''), choice.word,
                    function () { choose(choice.kind ? choice.value : ''); });
                if (!choice.kind) { key.focus({ preventScroll: true }); }
            });
            // The page behind it takes keys for a move that is typed, and every click for a reason to go on with that
            root.addEventListener('keydown', function (event) {
                event.stopPropagation();
                if (event.key === 'Escape') { end(''); }
                if (event.key === 'Tab') {
                    var all = Array.from(root.querySelectorAll('button:not(:disabled)'));
                    var next = all.indexOf(document.activeElement) + (event.shiftKey ? -1 : 1);
                    all[(next + all.length) % all.length].focus();
                    event.preventDefault();
                }
            });
            root.addEventListener('click', function (event) {
                event.stopPropagation();
                if (event.target === root) { choose(''); }
            });
        });
    }

    /** Shows a line for a moment. */
    function toast(text) {
        var line = byId('gk-toast') || make('div', 'gk-toast', document.body);
        line.id = 'gk-toast';
        line.setAttribute('role', 'status');
        line.textContent = text;
        clearTimeout(toastTimer);
        toastTimer = setTimeout(function () { line.remove(); }, TOAST_MS);
    }

    /* -- how things stand -------------------------------------------------- */

    function info() { return window._picoSystemInfo || {}; }
    function mode() { return String(info().interaction_mode || 'normal').toLowerCase(); }
    function lichess() { return info().lichess || {}; }
    function lichessGame() { return lichess().game && !lichess().game.finished ? lichess().game : null; }
    function appHasBoard() { return Boolean((info().appboard || {}).enabled); }

    function canEnd() {
        if (appHasBoard()) { return false; }
        if (lichess().enabled) { return Boolean(lichessGame()); }
        return Boolean(info().game_started) && WITHOUT_RESULT.indexOf(mode()) < 0;
    }

    function canOfferDraw() {
        return canEnd() && !(lichess().enabled && lichessGame().own_draw_offer);
    }

    /** Lichess counts no game before both have moved. */
    function onlyAborts() { return Boolean(lichess().enabled && lichessGame() && lichessGame().moves < 2); }

    function send(address, body) {
        return fetch(address, {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
            body: body
        }).catch(function () {});
    }

    function closeMenu() {
        if (window.picoOverlay) { window.picoOverlay.close(); }
    }

    /** Asks before something ends the game. The question goes away when there is nothing to end any more. */
    function askToEnd(options, then) {
        options.purpose = 'end';
        options.choices.unshift({ word: t('play.go_on') });
        return ask(options).then(function (value) {
            if (value && canEnd()) {
                closeMenu();
                then(value);
            }
        });
    }

    /* -- the commands ------------------------------------------------------ */

    function goElsewhere(text, word, address) {
        return ask({
            title: t('game.new'), text: t(text),
            choices: [{ word: t('play.cancel') }, { word: t(word), value: 'go', kind: 'main' }]
        }).then(function (value) { if (value) { window.location.href = address; } });
    }

    function row(parent, label, value, page) {
        var line = make('div', 'gk-row', parent);
        make('span', 'gk-label', line, label);
        make('strong', '', line, value);
        button(line, 'gk-change', t('play.change'), function () {
            open.end('');
            window.picoOverlay.openAt(page);
        });
    }

    function newGame() {
        if (appHasBoard()) { return goElsewhere('play.app_on', 'play.to_app', '/appboard'); }
        if (lichess().enabled) { return goElsewhere('play.lichess_on', 'play.to_lichess', '/lichess'); }
        var side = '';
        var body = make('div', 'gk-new');
        if (WITH_ENGINE.indexOf(mode()) >= 0) {
            side = 'white';
            make('span', 'gk-label', body, t('play.your_colour'));
            var sides = make('div', 'gk-sides', body);
            [['white', 'common.white'], ['black', 'common.black'], ['random', 'play.random']].forEach(function (one) {
                var key = button(sides, 'gk-side gk-side-' + one[0], '', function () {
                    side = one[0];
                    sides.childNodes.forEach(function (other) { other.setAttribute('aria-pressed', String(other === key)); });
                });
                make('i', '', key).setAttribute('aria-hidden', 'true');
                make('span', '', key, t(one[1]));
                key.setAttribute('aria-pressed', String(one[0] === side));
            });
            if (info().engine_name) { row(body, t('play.opponent'), info().engine_name, 'ovl-engine'); }
        }
        if (info().time_label) { row(body, t('tile.time'), info().time_label, 'ovl-time'); }
        return ask({
            title: t('game.new'), text: canEnd() ? t('play.ends_running') : '', body: body,
            choices: [{ word: t('play.cancel') }, { word: t('play.start'), value: 'go', kind: 'main' }]
        }).then(function (value) {
            if (!value) { return; }
            if (side === 'random') { side = Math.random() < 0.5 ? 'white' : 'black'; }
            closeMenu();
            if (side && window.chessground1 && window.chessground1.state.orientation !== side) {
                byId('flipOrientationBtn').click();  // the own pieces stand below
            }
            return send('/channel', 'action=new_game' + (side ? '&side=' + side : ''));
        });
    }

    function resign() {
        if (!canEnd()) { return; }
        if (onlyAborts()) {
            return askToEnd({
                title: t('play.abort_question'), text: t('play.abort_text'),
                choices: [{ word: t('play.abort'), value: 'abort', kind: 'danger' }]
            }, function () { send('/lichess/action', 'action=abort'); });
        }
        if (!lichess().enabled && BOTH_HERE.indexOf(mode()) >= 0) {
            return askToEnd({
                title: t('play.who_resigns'),
                choices: [
                    { word: t('play.white_resigns'), value: 'black', kind: 'danger' },
                    { word: t('play.black_resigns'), value: 'white', kind: 'danger' }
                ]
            }, function (winner) { send('/channel', 'action=game_end&result=' + winner); });
        }
        return askToEnd({
            title: t('game.resign_confirm'), text: t('play.resign_text'),
            choices: [{ word: t('game.resign'), value: 'resign', kind: 'danger' }]
        }, function () {
            if (lichess().enabled) {
                send('/lichess/action', 'action=resign');
            } else {
                send('/channel', 'action=resign_game');
            }
        });
    }

    function offerDraw() {
        if (!canOfferDraw()) { return; }
        var together = !lichess().enabled && BOTH_HERE.indexOf(mode()) >= 0;
        return askToEnd({
            title: together ? t('game.draw') + '?' : t('play.draw_question'),
            text: t(together ? 'play.draw_agreed' : lichess().enabled ? 'play.draw_player' : 'play.draw_engine'),
            choices: [{ word: together ? t('game.draw') : t('play.offer_draw'), value: 'draw', kind: 'main' }]
        }, function () { send('/channel', 'action=offer_draw'); });
    }

    /** Sets a result by hand, without anybody deciding on it. */
    function setResult(result, word) {
        return ask({
            title: word + '?', text: t('play.result_text'),
            choices: [{ word: t('play.cancel') }, { word: word, value: 'end', kind: 'danger' }]
        }).then(function (value) {
            if (!value) { return; }
            closeMenu();
            send('/channel', 'action=game_end&result=' + result);
        });
    }

    /** What the engine says to the offer. The clock says so, too, unless a move waits there to be made. */
    function drawRefused() { toast(t('play.draw_refused')); }

    /* -- the page ---------------------------------------------------------- */

    function refresh() {
        byId('drawBtn').disabled = !canOfferDraw();
        byId('resignBtn').disabled = !canEnd();
        if (open && open.purpose === 'end' && !canEnd()) { open.end(''); }
    }

    function setWords(words) {
        catalog = words || {};
        document.querySelectorAll('[data-gk]').forEach(function (element) { element.textContent = t(element.dataset.gk); });
    }

    byId('newGameBtn').addEventListener('click', newGame);
    byId('drawBtn').addEventListener('click', offerDraw);
    byId('resignBtn').addEventListener('click', resign);
    window.PicoAsk = ask;
    window.PicoGame = {
        newGame: newGame, resign: resign, offerDraw: offerDraw, setResult: setResult, drawRefused: drawRefused,
        canEnd: canEnd, canOfferDraw: canOfferDraw, refresh: refresh, setWords: setWords
    };
    refresh();
}());
