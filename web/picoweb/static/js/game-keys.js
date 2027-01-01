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
    // How long a new game waits for an engine that was just chosen. A retro computer takes that long on a Pi.
    var ENGINE_MS = 30000;
    // The board turns to the player's side a moment after it changed, because some changes take themselves back at
    // once. On the way back through moves taken back by hand the side changes with every move.
    var TURN_MS = 500;
    var TURN_AFTER_TAKEBACK_MS = 4000;
    var WITH_ENGINE = ['normal', 'brain', 'training'];
    var WITHOUT_RESULT = ['ponder', 'pgnreplay'];  // analysis and replay, nobody plays there
    var SIDES = ['white', 'black', 'random'];
    var BOTH_HERE = ['analysis', 'kibitz', 'observe', 'remote'];  // both sides are moved at this board

    var catalog = {};
    var open = null;       // the dialog on the screen
    var toastTimer = null;
    var turnTimer = null;
    var below = '';        // the player's side the board was last turned to; turning it by hand does not count
    var plies = 0;         // of the running game
    var takenBack = -Infinity;
    var loadingUntil = 0;  // an engine was chosen and is not ready before then, unless PicoChess says so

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
     * Answers with the value of the choice, or '' for the safe one. field is an input in a form in the body: it has the
     * focus, and Enter there means the main choice.
     */
    function ask(options) {
        if (open) { open.end(''); }
        return new Promise(function (answer) {
            var before = document.activeElement;
            var since = performance.now();
            var root = make('div', 'gk-ask', document.body);
            if (options.field) { root.classList.add('gk-types'); }  // room for the keyboard of the display
            root.setAttribute('role', 'dialog');
            root.setAttribute('aria-modal', 'true');
            var box = make('div', 'gk-box', root);
            var title = make('h2', '', box, options.title);
            title.id = 'gk-title';
            root.setAttribute('aria-labelledby', title.id);
            if (options.text) { make('p', '', box, options.text); }
            if (options.body) { box.appendChild(options.body); }
            var keys = make('div', 'gk-choices', box);
            var mine = { still: options.still, update: options.update, end: end };
            var safe = null;
            var main = null;
            open = mine;

            function end(value) {
                if (open !== mine) { return; }
                open = null;
                document.removeEventListener('keydown', pressed, true);
                root.remove();
                if (before && before.focus && document.contains(before)) { before.focus({ preventScroll: true }); }
                answer(value);
            }
            function choose(value) {
                if (performance.now() - since >= GUARD_MS) { end(value); }
            }
            options.choices.forEach(function (choice) {
                var key = choice.key = button(keys, 'gk-choice' + (choice.kind ? ' gk-' + choice.kind : ''), choice.word,
                    function () { choose(choice.kind ? choice.value : ''); });
                if (!choice.kind) { safe = key; }
                if (choice.kind === 'main') { main = key; }
            });
            if (options.field) {
                options.field.form.addEventListener('submit', function (event) { event.preventDefault(); main.click(); });
            }
            (options.field || safe).focus({ preventScroll: true });
            // The page behind it takes keys for a move that is typed, and every click for a reason to go on with that.
            // All keys belong to the question, even if something took the focus away.
            function pressed(event) {
                event.stopPropagation();
                var all = Array.from(root.querySelectorAll('input, button:not(:disabled)'));
                var at = all.indexOf(document.activeElement);
                if (event.key === 'Escape') {
                    end('');
                } else if (event.key === 'Tab') {
                    event.preventDefault();
                    if (at < 0) { safe.focus(); } else { all[(at + (event.shiftKey ? -1 : 1) + all.length) % all.length].focus(); }
                } else if (options.field && document.activeElement === options.field) {
                    return;  // Enter sends its form, see below
                } else if (at < 0) {
                    event.preventDefault();
                    safe.focus();
                }
            }
            document.addEventListener('keydown', pressed, true);
            // The second press of a double click lands beside the keys and would take the focus out of the question
            root.addEventListener('mousedown', function (event) {
                if (!event.target.closest('button, input')) { event.preventDefault(); }
            });
            root.addEventListener('click', function (event) {
                event.stopPropagation();
                if (event.target === root) { choose(''); }
            });
        });
    }

    /** For who has keys of their own in the body: the question is over, as with the safe answer. */
    ask.end = function () { if (open) { open.end(''); } };
    ask.isOpen = function () { return Boolean(open); };
    ask.update = function () { if (open && open.update) { open.update(); } };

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
    function trainerHasBoard() { return Boolean((info().trainer || {}).enabled); }  // the game rests

    /** Neither help nor a takeback nor another clock while Lichess, a chess app or the trainer has the board. */
    function rests() { return trainerHasBoard() || Boolean(window.lichessFairPlayLock && window.lichessFairPlayLock()); }

    /** Some key of the page or tile of the menu does nothing now. Both ask here, so that they always agree. */
    function isOff(what) {
        if (window.PicoControl.watches()) { return true; }  // somebody else plays
        var last = (window.fenHash && window.fenHash.last) || {};
        switch (what) {
        case 'draw': return !trainerHasBoard() && !canOfferDraw();
        case 'resign': return !trainerHasBoard() && !canEnd();
        case 'takeback': return rests() || !last.move;
        case 'sides': case 'pause': return rests() || isOver();
        default: return rests();
        }
    }

    /** The result is known. The game goes on only when a move is taken back. */
    function isOver() { return Boolean(info().game_over) && WITHOUT_RESULT.indexOf(mode()) < 0; }

    function canEnd() {
        if (appHasBoard() || trainerHasBoard()) { return false; }
        if (lichess().enabled) { return Boolean(lichessGame()); }
        return Boolean(info().game_started) && !isOver() && WITHOUT_RESULT.indexOf(mode()) < 0;
    }

    /** The opponent on Lichess wants a draw. */
    function drawIsOffered() { return Boolean(lichess().enabled && lichessGame() && lichessGame().opponent_offers_draw); }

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
        }).then(function (answer) { window.PicoControl.refused(answer); }).catch(function () {});
    }

    function closeMenu() {
        if (window.picoOverlay) { window.picoOverlay.close(); }
    }

    /**
     * Asks before something ends the game. The question goes away when there is nothing to end any more, or when
     * the same answer would do something else now: condition() is what it was asked for.
     */
    function askToEnd(options, then, condition) {
        var asked = condition && condition();
        options.still = function () { return canEnd() && (!condition || condition() === asked); };
        options.choices.unshift({ word: t('play.go_on') });
        return ask(options).then(function (value) {
            if (value && options.still()) {
                closeMenu();
                then(value);
            }
        });
    }

    /* -- the commands ------------------------------------------------------ */

    function goElsewhere(text, word, address, title) {
        return ask({
            title: t(title || 'game.new'), text: t(text),
            choices: [{ word: t('play.cancel') }, { word: t(word), value: 'go', kind: 'main' }]
        }).then(function (value) { if (value) { window.location.href = address; } });
    }

    /** Returns the element with the value. change() opens a page of the menu that leads back to the question. */
    function row(parent, label, change, word) {
        var line = make('div', 'gk-row', parent);
        make('span', 'gk-label', line, label);
        var value = make('strong', '', line);
        button(line, 'gk-change', word || t('play.change'), function () {
            open.end('');
            change();
        });
        return value;
    }

    /** An engine is chosen on this page, or not after all, because PicoChess has refused it. */
    function engineChosen(refused) {
        loadingUntil = refused ? 0 : performance.now() + ENGINE_MS;
        if (!refused) { setTimeout(refresh, ENGINE_MS + 50); }
    }

    /** PicoChess says that an engine is ready, or that the chosen one did not start and the one before goes on. */
    function engineReady(failed) {
        if (failed && loadingUntil) { toast(t('play.engine_failed')); }  // an engine that crashes later says so elsewhere
        loadingUntil = 0;
        refresh();
    }

    /** Asks for a new game. chosen is the side that was chosen before the menu was opened from this question. */
    function newGame(chosen) {
        if (window.PicoControl.watches() && !appHasBoard() && !trainerHasBoard() && !lichess().enabled) { return window.PicoControl.ask(); }
        if (appHasBoard()) { return goElsewhere('play.app_on', 'play.to_app', '/appboard'); }
        if (trainerHasBoard()) { return toTrainer(); }
        if (lichess().enabled) { return window.PicoLichess.search(); }
        if (!window.PicoScreenPlay.isMissing()) { return askForGame(chosen); }
        return window.PicoScreenPlay.beforeNewGame().then(function (ready) { return ready ? askForGame(chosen) : undefined; });
    }

    function askForGame(chosen) {
        var side = '';
        var engine = null;
        var time = null;
        var body = make('div', 'gk-new');
        if (WITH_ENGINE.indexOf(mode()) >= 0) {
            side = SIDES.indexOf(chosen) >= 0 ? chosen : 'white';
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
            if (info().engine_name) { engine = row(body, t('play.opponent'), function () { change('ovl-engine'); }); }
        }
        if (info().time_label) { time = row(body, t('tile.time'), function () { change('ovl-time'); }); }
        window.PicoScreenPlay.addRow(body, row);
        window.PicoControl.addRows(body, row);
        button(body, 'gk-change gk-people', t('lv.against_people'), function () { window.location.href = '/lichess'; });
        function change(page) {
            window.picoOverlay.openAt(page, function () { newGame(side); }, side || 'white');
        }
        var start = { word: t('play.start'), value: 'go', kind: 'main' };
        // PicoChess handles a new game while an engine is still loading, but a retro computer then begins once more,
        // with White for the player. So the game waits for the engine.
        function update() {
            var loading = Boolean(engine) && performance.now() < loadingUntil;
            if (engine) { engine.textContent = loading ? t('play.loading') : info().engine_name; }
            if (time) { time.textContent = info().time_label; }
            start.key.disabled = loading;
        }
        var answer = ask({
            title: t('game.new'), text: canEnd() ? t('play.ends_running') : '', body: body, update: update,
            choices: [{ word: t('play.cancel') }, start]
        });
        update();
        return answer.then(function (value) {
            if (!value) { return; }
            if (side === 'random') { side = Math.random() < 0.5 ? 'white' : 'black'; }
            closeMenu();
            if (side) { turnBoard(sideBelow(side)); }  // at once, also if it was turned by hand
            return send('/channel', 'action=new_game' + (side ? '&side=' + side : ''));
        });
    }

    /** While the trainer has the board, these keys stay alive and say why nothing else happens. */
    function toTrainer(title) { return goElsewhere('play.trainer_on', 'play.to_trainer', '/trainer', title); }

    function resign() {
        if (trainerHasBoard()) { return toTrainer('game.resign'); }
        if (!canEnd()) { return; }
        if (onlyAborts()) {
            return askToEnd({
                title: t('play.abort_question'), text: t('play.abort_text'),
                choices: [{ word: t('play.abort'), value: 'abort', kind: 'danger' }]
            }, function () { send('/lichess/action', 'action=abort'); }, onlyAborts);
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
        if (trainerHasBoard()) { return toTrainer('game.draw'); }
        if (!canOfferDraw()) { return; }
        if (drawIsOffered()) {
            return askToEnd({
                title: t('play.accept_question'), text: t('play.accept_text'),
                choices: [{ word: t('play.accept_draw'), value: 'draw', kind: 'main' }]
            }, function () { send('/channel', 'action=offer_draw'); }, drawIsOffered);
        }
        var together = !lichess().enabled && BOTH_HERE.indexOf(mode()) >= 0;
        return askToEnd({
            title: together ? t('game.draw') + '?' : t('play.draw_question'),
            text: t(together ? 'play.draw_agreed' : lichess().enabled ? 'play.draw_player' : 'play.draw_engine'),
            choices: [{ word: together ? t('game.draw') : t('play.offer_draw'), value: 'draw', kind: 'main' }]
        }, function () { send('/channel', 'action=offer_draw'); }, drawIsOffered);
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

    /* -- the own pieces stand below ---------------------------------------- */

    function turnBoard(side) {
        if (window.chessground1 && window.chessground1.state.orientation !== side) { byId('flipOrientationBtn').click(); }
    }

    /** The side that belongs below: the player's own, or always White if the player wants that (setting player-below). */
    function sideBelow(side) { return info().player_below === false ? 'white' : side; }

    /** The player's side in a game against an engine or on Lichess, or '' when there is none. */
    function ownSide() {
        if (WITH_ENGINE.indexOf(mode()) < 0 || !info().play_mode) { return ''; }
        return info().black_comes || info().play_mode === 'user_black' ? 'black' : 'white';
    }

    /** Notes when moves are taken back. */
    function countPlies() {
        var fields = String((window.fenHash && window.fenHash.last && window.fenHash.last.fen) || '').split(' ');
        var now = fields.length > 5 ? 2 * Number(fields[5]) - (fields[1] === 'b' ? 1 : 2) : 0;
        if (now && now < plies) { takenBack = performance.now(); }
        plies = now;
    }

    /** Turns the board on every page when the player's side changes, and once when the page was opened. */
    function followSide(waited) {
        countPlies();
        clearTimeout(turnTimer);
        var side = ownSide() && sideBelow(ownSide());
        if (!window.chessground1 || !side || side === below) { return; }
        var wait = Math.max(waited ? 0 : TURN_MS, takenBack + TURN_AFTER_TAKEBACK_MS - performance.now());
        if (below && wait > 0) {
            // the moves may tell only a moment later that something was taken back
            turnTimer = setTimeout(function () { followSide(true); }, wait);
            return;
        }
        below = side;
        turnBoard(below);
    }

    /* -- the page ---------------------------------------------------------- */

    /** In the classic look the link has a row of its own above "New game", so that it covers no other key. */
    function placeTrainerLink(link) {
        var row = byId('newGameBtn').parentNode;
        if (byId('ivory') || !row || !row.parentNode) { return; }
        row.parentNode.insertBefore(link, row);
        link.classList.toggle('gk-inline', true);
    }

    /** While the trainer has the board, this page leads there: a lesson cannot be seen or ended here. */
    function showTrainer() {
        var link = byId('gk-trainer');
        if (!link && !trainerHasBoard()) { return; }
        if (!link) {
            link = make('a', 'gk-trainer', document.body);
            link.id = 'gk-trainer';
            link.href = '/trainer';
            placeTrainerLink(link);
        }
        link.textContent = t('play.to_trainer') + ' ›';
        link.hidden = !trainerHasBoard();
    }

    function refresh() {
        showTrainer();
        window.PicoLichess.refresh();
        byId('drawBtn').disabled = isOff('draw');
        byId('drawBtn').classList.toggle('gk-attention', drawIsOffered());
        byId('resignBtn').disabled = isOff('resign');
        byId('clockPauseResumeBtn').disabled = isOff('pause');
        // The other three work the menu of the clock as well, and that opens on Lichess, too
        var inMenu = Boolean(document.querySelector('.dgt-clock-menu-active'));
        if (window.PicoControl.watches()) { inMenu = false; }
        byId('clockSwitchSidesBtn').disabled = !inMenu && isOff('sides');
        byId('clockHintBtn').disabled = byId('clockEvalBtn').disabled = !inMenu && isOff('help');
        if (open && open.still && !open.still()) { open.end(''); }
        if (open && open.update) { open.update(); }
        followSide();
    }

    function setWords(words) {
        catalog = words || {};
        document.querySelectorAll('[data-gk]').forEach(function (element) { element.textContent = t(element.dataset.gk); });
        showTrainer();
    }

    byId('newGameBtn').addEventListener('click', function () { newGame(); });
    byId('drawBtn').addEventListener('click', offerDraw);
    byId('resignBtn').addEventListener('click', resign);
    window.PicoAsk = ask;
    window.PicoGame = {
        newGame: newGame, resign: resign, offerDraw: offerDraw, setResult: setResult, drawRefused: drawRefused,
        engineChosen: engineChosen, engineReady: engineReady, say: toast, ownSide: ownSide,
        canEnd: canEnd, isOver: isOver, isOff: isOff, drawIsOffered: drawIsOffered,
        canOfferDraw: canOfferDraw, refresh: refresh, setWords: setWords
    };
    refresh();
}());
