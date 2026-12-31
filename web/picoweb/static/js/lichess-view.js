/*
  The main page while Lichess is switched on: only what belongs to Lichess, in both looks.
  Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
  Copyright (C) 2026 Andreas Rieger and Claude (AI by Anthropic)
  This file is part of PicoChess and is licensed under the GNU General Public
  License, version 3 or (at your option) any later version. See LICENSE.

  How things stand comes with the system information (`lichess`, see lichess/host.py and
  lichess/screen.py). This page decides nothing: it asks the player, sends the answer to
  /lichess/action, and goes by what comes back. So several pages always agree, and a
  question goes away on all of them when it is answered on one.

  The class lv-on at the body hides what does not work now (lichess-view.css). The panel
  stands beside the moves, the strip above the keys: it waits for an answer, but leaves
  the board free. Words come from lichess/view_texts.py.
*/
(function () {
    'use strict';

    var PRESETS = ['10+0', '10+5', '15+10', '30+0', '30+20'];  // SEEK_PRESETS in lichess/session.py, a test compares
    var CONFIRM = 'picoLichessConfirm';
    var START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR';
    var TICK_MS = 500;
    var LEARN_MS = 4000;
    var TAKEN_MS = 3000;   // a move that was sent is taken long before

    var section = document.getElementById('xboardsection');
    var words = {};
    var mine = null;       // whether Lichess is on for who uses this page; null: not known yet
    var learnAt = 0;
    var wasOn = false;
    var wasBoard = 'false,false,false,false';
    var asked = '';        // what the open question of this file is about
    var answered = '';     // what was put aside on this page: a challenge that is looked at later
    var rated = false;     // for the next search
    var move = null;       // {at, name, answer}: a move on the screen that is not confirmed yet
    var marks = null;
    var panel = null;
    var strip = null;
    var said = '';         // the last answer of the server that something does not work
    var saidUntil = 0;

    function byId(id) { return document.getElementById(id); }

    function t(key, values) {
        var text = words['lv.' + key] || words[key] || '';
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

    function key(parent, className, text, press) {
        var button = make('button', className, parent, text);
        button.type = 'button';
        button.addEventListener('click', press);
        return button;
    }

    /* -- how things stand -------------------------------------------------- */

    function info() { return window._picoSystemInfo || {}; }
    function status() { return info().lichess || {}; }
    function isOn() { return Boolean(status().enabled); }
    function running() { return status().game && !status().game.finished ? status().game : null; }
    function seeks() { return status().state === 'seeking'; }

    /** No game of Lichess has been on the board since it was switched on: the game before it is not shown. */
    function isBlank() { return isOn() && !status().game; }

    /** Lichess counts no game before both have moved. */
    function aborts() { return Boolean(running()) && running().moves < 2; }

    /** A refusal in the language of the page. "for 29 minutes" stands there as "for {n} minutes". */
    function reason(message) {
        if (!message) { return ''; }
        var number = (/\d+/.exec(message) || ['{n}'])[0];
        var own = words['lv.reason.' + message] || words['lv.reason.' + message.replace(number, '{n}')];
        return own ? own.replace('{n}', number) : message;
    }

    function result() {
        var game = status().game;
        if (!game || !game.finished) { return ''; }
        var outcome = game.winner ? t(game.winner === game.color ? 'won' : 'lost')
            : t(game.status === 'aborted' || game.status === 'noStart' ? 'nogame' : 'drawn');
        return outcome + ' (' + (t('st_' + game.status) || game.status) + ')';
    }

    function gameWords() {
        var game = status().game;
        return t('game', { clock: game.clock, rated: t(game.rated ? 'is_rated' : 'is_casual') });
    }

    function opponent() {
        var game = status().game;
        return game ? game.opponent + (game.opponent_rating ? ' (' + game.opponent_rating + ')' : '') : '';
    }

    /** The rest of the player's time, as the clock of the page shows it. */
    function timeLeft() {
        var game = running();
        var shown = game && byId('DGTClockText').querySelector('.ctime-' + game.color);
        var found = shown && /^\s*(\d+):(\d\d)\.(\d\d)\s*$/.exec(shown.textContent);
        if (!found) { return ''; }
        return (Number(found[1]) ? found[1] + ':' + found[2] : String(Number(found[2]))) + ':' + found[3];
    }

    /* -- commands ---------------------------------------------------------- */

    function send(action, values) {
        var body = new URLSearchParams(Object.assign({ action: action }, values || {}));
        return fetch('/lichess/action', { method: 'POST', body: body }).then(function (response) {
            if (response.ok) { return; }
            if (response.status === 401) { mine = null; learn(); return; }
            return response.json().catch(function () { return {}; }).then(function (data) {
                say(data.text || reason(data.error || ''));
            });
        }).catch(function () {});
    }

    function say(text) {
        said = text;
        saidUntil = performance.now() + 8000;
        refresh();
    }

    function seek(preset) {
        var time = preset.split('+');
        said = '';
        send('seek', { minutes: time[0], increment: time[1], rated: rated ? 'true' : 'false' });
    }

    /** Asks the server whether this page may play here. On the display everybody may. */
    function learn() {
        learnAt = performance.now() + LEARN_MS;
        fetch('/lichess/status', { cache: 'no-store' }).then(function (response) {
            if (response.status === 401) { return { state: 'busy' }; }
            return response.ok ? response.json() : null;
        }).then(function (data) {
            if (!data) { return; }
            mine = data.state !== 'busy';
            refresh();
        }).catch(function () {});
    }

    /* -- what can be done, in the panel and in the question ------------------ */

    /** The keys for a search and what the player should know before it. pressed() closes a question. */
    function searchKeys(parent, pressed) {
        make('p', '', parent, t('people'));
        if (status().pieces_ready === false) { make('p', 'lv-note', parent, t('set_up')); }
        var row = make('div', 'lv-presets', parent);
        PRESETS.forEach(function (preset) {
            key(row, 'lv-key', preset, function () {
                if (pressed) { pressed(); }
                seek(preset);
            }).disabled = status().state !== 'idle';
        });
        var label = make('label', 'lv-check', parent);
        var box = make('input', '', label);
        box.type = 'checkbox';
        box.checked = rated;
        box.addEventListener('change', function () { rated = box.checked; });
        make('span', '', label, t('rated'));
        make('p', 'lv-small', parent, t('computer'));
    }

    function search() {
        if (!isOn() || !mine) { return; }
        if (seeks()) { send('cancel_seek'); return; }
        if (running()) { return; }
        var body = make('div', 'lv-search');
        searchKeys(body, function () { window.PicoAsk.end(); });
        window.PicoAsk({
            title: t('search'), body: body, choices: [{ word: t('play.cancel') }],
            still: function () { return status().state === 'idle'; }
        });
    }

    function ending() { return aborts() ? 'abort' : 'resign'; }

    /** Switches Lichess off. A running game is only given up when the player says so here. */
    function off() {
        if (!isOn()) { return; }
        if (!running()) { send('off'); return; }
        var how = ending();
        var choices = [{ word: t('play.go_on') }];
        if (how === 'resign' && !running().own_draw_offer) {
            choices.push({ word: t('play.offer_draw'), value: 'draw', kind: 'main' });
        }
        choices.push({ word: t(how + '_off'), value: how, kind: 'danger' });
        window.PicoAsk({
            title: t('off_question'), text: t(how === 'abort' ? 'off_start' : 'off_running'), choices: choices,
            still: function () { return Boolean(running()) && ending() === how; }  // the game over, or it counts now
        }).then(function (value) {
            if (value === 'draw') { send('draw'); }
            if (value === 'resign' || value === 'abort') { send('off', { how: value }); }
        });
    }

    /* -- questions that come by themselves ----------------------------------- */

    /** What the player has to be asked now: a name that changes when it is another question. */
    function question() {
        var now = status();
        if (!isOn() || !mine) { return ''; }
        if (now.question === 'lost') { return 'lost' + (running() ? running().id : '') + Boolean(now.anew_failed); }
        if (now.question === 'back') { return 'back' + (running() ? running().id : ''); }
        if (now.challenge && answered !== now.challenge.id) { return 'challenge' + now.challenge.id; }
        return '';
    }

    function askLost(still) {
        var now = status();
        var game = running();
        var body = make('div', 'lv-time');
        var choices = [{ word: t('wait') }];
        if (now.anew) { choices.push({ word: t('anew'), value: 'board_anew', kind: 'main' }); }
        choices.push({ word: t(game ? 'go_on_screen' : 'play_screen'), value: 'play_screen', kind: 'main' });
        if (game && !aborts() && !game.own_draw_offer) { choices.push({ word: t('play.offer_draw'), value: 'draw', kind: 'plain' }); }
        choices.push(game ? { word: t(aborts() ? 'play.abort' : 'game.resign'), value: 'end', kind: 'danger' }
            : { word: t('off'), value: 'off', kind: 'danger' });
        function update() {
            var left = timeLeft();
            body.textContent = left ? t('time_left', { time: left }) : '';
        }
        update();
        window.PicoAsk({
            title: t(game ? 'lost_title' : 'none_title'),
            text: (now.anew_failed ? t('anew_failed') + ' ' : '') + t(game ? 'lost_text' : 'lost_idle'),
            body: body, choices: choices, still: still, update: update
        }).then(function (value) {
            if (status().question !== 'lost') { return; }  // answered elsewhere, or the board is there again
            if (value === 'end') {
                // asks once more; "no" leads back here
                Promise.resolve(window.PicoGame.resign()).then(function () { asked = ''; });
            } else {
                send(value || 'board_wait');
            }
        });
    }

    function askBack(still) {
        window.PicoAsk({
            title: t('back_title'), text: t(running() ? 'back_text' : 'back_idle'), still: still,
            choices: [
                { word: t(running() ? 'go_on_screen' : 'stay') },
                { word: t('to_board'), value: 'play_board', kind: 'main' }
            ]
        }).then(function (value) {
            if (status().question === 'back') { send(value || 'stay_screen'); }
        });
    }

    function askChallenge(still) {
        var challenge = status().challenge;
        window.PicoAsk({
            title: t('challenge', { name: challenge.from + (challenge.rating ? ' (' + challenge.rating + ')' : '') }),
            text: challenge.clock + ', ' + t(challenge.rated ? 'is_rated' : 'is_casual') +
                (status().pieces_ready === false ? '. ' + t('set_up') : ''),
            still: still,
            choices: [
                { word: t('later') },
                { word: t('accept'), value: 'challenge_yes', kind: 'main' },
                { word: t('decline'), value: 'challenge_no', kind: 'danger' }
            ]
        }).then(function (value) {
            if (!status().challenge || status().challenge.id !== challenge.id) { return; }
            answered = challenge.id;  // it stays in the panel
            if (value) { send(value); }
        });
    }

    function askIfNeeded() {
        var now = question();
        if (!now) { asked = ''; return; }
        if (now === asked || window.PicoAsk.isOpen()) { return; }  // the player answers something else first
        asked = now;
        function still() { return question() === now; }
        if (now.indexOf('lost') === 0) { askLost(still); } else if (now.indexOf('back') === 0) { askBack(still); } else { askChallenge(still); }
    }

    /* -- the strip above the keys -------------------------------------------- */

    /** [text, [word, press, kind], ...] or null. Only one thing at a time, the most urgent first. */
    function stripContent() {
        var now = status();
        if (!isOn() || !mine) { return null; }
        if (move) {
            return [t('move_question', { move: move.name }), [t('common.back'), function () { decide(false); }],
                [t('move_yes'), function () { decide(true); }, 'main']];
        }
        if (running() && running().opponent_proposes_takeback) {
            return [t('takeback'), [t('decline'), function () { send('takeback_no'); }],
                [t('allow'), function () { send('takeback_yes'); }, 'main']];
        }
        if (now.question === 'waiting') {
            return [t('waiting') + (timeLeft() ? ' ' + timeLeft() : ''), [t('other_way'), function () { send('board_ask'); }]];
        }
        if (now.question === 'moving') {
            return [squareWords(), [t('stay'), function () { send('stay_screen'); }]];
        }
        return null;
    }

    function squareWords() {
        var squares = status().squares || [];
        if (!squares.length) { return t('moving_done'); }
        return squares.length === 1 ? t('moving_one', { square: squares[0][0] }) : t('moving', { n: squares.length });
    }

    function showStrip() {
        var content = stripContent();
        document.body.classList.toggle('lv-asks', Boolean(content));
        if (!content) {
            if (strip) { strip.hidden = true; strip.dataset.shows = ''; }
            return;
        }
        if (!strip) {
            strip = make('div', 'lv-strip');
            strip.setAttribute('role', 'status');
            var ivory = document.querySelector('#ivory .iv-keys');
            if (ivory) { ivory.insertBefore(strip, ivory.firstChild); } else { byId('row-game-keys').before(strip); }
        }
        strip.hidden = false;
        var shows = content.slice(1).map(function (one) { return one[0]; }).join('|') + (move ? move.name : '');
        if (strip.dataset.shows !== shows) {  // the keys stay the same while the text counts: a tap must not get lost
            strip.dataset.shows = shows;
            strip.textContent = '';
            make('span', 'lv-text', strip);
            content.slice(1).forEach(function (one) { key(strip, 'lv-key' + (one[2] ? ' lv-' + one[2] : ''), one[0], one[1]); });
        }
        if (strip.firstChild.textContent !== content[0]) { strip.firstChild.textContent = content[0]; }
    }

    /* -- the panel beside the moves ------------------------------------------- */

    function showPanel() {
        if (!panel) {
            panel = make('section', 'lv-panel');
            panel.id = 'lv-panel';
            byId('row-tabs').before(panel);
        }
        panel.hidden = !isOn();
        var now = status();
        var shows = JSON.stringify([now, mine, said, t('off')]);
        if (panel.hidden || panel.dataset.shows === shows) { return; }
        panel.dataset.shows = shows;
        panel.textContent = '';
        make('h3', '', panel, 'Lichess' + (now.account ? ' · ' + now.account : ''));
        if (!mine) {
            make('p', '', panel, mine === false ? t('busy') : '');
            return;
        }
        var problem = said || reason(now.message || now.error || now.seek_error);
        if (problem) { make('p', 'lv-note', panel, problem); }
        if (!now.game && !problem) { make('p', 'lv-strong', panel, line()); }
        if (now.game) {
            make('p', 'lv-strong', panel, result() || gameWords());
            make('p', '', panel, t('opponent', { name: opponent() }));
            if (now.game.opponent_gone) { make('p', 'lv-note', panel, t('gone')); }
        }
        make('p', '', panel, t(now.screen ? 'board_screen' : now.there ? 'board_there' : 'board_away'));
        if (now.challenge) {
            make('p', 'lv-strong', panel, t('challenge', { name: now.challenge.from }) + ' (' + now.challenge.clock + ')');
            var row = make('div', 'lv-presets', panel);
            key(row, 'lv-key', t('accept'), function () { send('challenge_yes'); });
            key(row, 'lv-key', t('decline'), function () { send('challenge_no'); });
        }
        if (now.state === 'idle') {
            make('h3', '', panel, t(now.game ? 'new_opponent' : 'search'));
            searchKeys(panel);
        }
        if (now.screen) {
            var label = make('label', 'lv-check', panel);
            var box = make('input', '', label);
            box.type = 'checkbox';
            box.checked = confirmsMoves();
            box.addEventListener('change', function () { localStorage.setItem(CONFIRM, box.checked ? 'on' : 'off'); });
            make('span', '', label, t('confirm'));
        }
    }

    /* -- moves on the screen --------------------------------------------------- */

    function confirmsMoves() { return localStorage.getItem(CONFIRM) !== 'off'; }

    /** Only the player, only at their turn, and only when the screen is played on. */
    function blocksMove(colour) {
        return isOn() && !(status().screen && mine && running() && running().color === colour);
    }

    /** Asks before a move goes to Lichess, which takes nothing back. */
    function confirmMove(made) {
        if (!isOn() || !confirmsMoves()) { return Promise.resolve(true); }
        decide(false);
        return new Promise(function (answer) {
            var san = window.localizeSanPieceLetters ? window.localizeSanPieceLetters(made.san, window.analysisClockLanguage()) : made.san;
            move = { at: window.currentPosition, name: san || made.from + '–' + made.to, answer: answer };
            refresh();
        });
    }

    function decide(yes) {
        if (!move) { return; }
        var made = move;
        move = null;
        made.answer(yes);
        refresh();
    }

    /** While a move waits for its answer the board goes on showing it, unless the game has gone on without it. */
    function keepsMove() {
        if (move && (window.currentPosition !== move.at || blocksMove(running() ? running().color : ''))) { decide(false); }
        return Boolean(move);
    }

    /**
     * After a move was sent. The page shows it at once, but PicoChess may have dropped it: the game was just being set
     * up, or the network was away. The time of the player would run while the page shows the move as made.
     */
    function checkMove() {
        if (!isOn()) { return; }
        var at = window.currentPosition;
        function shows() { return isOn() && window.currentPosition === at; }
        setTimeout(function () {
            if (!shows()) { return; }
            fetch('/dgt?action=get_last_move', { cache: 'no-store' }).then(function (response) { return response.json(); }).then(function (data) {
                if (shows() && data && data.fen && position(data.fen) !== position(at.fen)) { window.goToDGTFen(); }
            }).catch(checkMove);
        }, TAKEN_MS);
    }

    /** The pieces and who is to move. */
    function position(fen) { return fen.split(' ').slice(0, 2).join(' '); }

    /* -- the board --------------------------------------------------------------- */

    /** After updateChessGround() of the page: before the first game the starting position, that nothing may be moved in. */
    function drawBlank() {
        if (!isBlank() || !window.chessground1) { return; }
        window.chessground1.set({ lastMove: undefined, check: false, movable: { color: 'none', dests: {} } });
        if (window.chessground1.getFen() !== START) { window.chessground1.set({ fen: START }); }
        window.chessground1.setAutoShapes([]);
        window.chessground1.setShapes([]);
    }

    /** The squares that differ while the pieces are set up for the change to the board. */
    function showMarks() {
        var squares = isOn() && status().question === 'moving' ? status().squares || [] : [];
        if (!marks && !squares.length) { return; }
        if (!marks) {
            marks = make('div', 'pico-board-hints lv-marks', document.querySelector('.iv-board') || section.querySelector('.board-container'));
        }
        var black = window.chessground1 && window.chessground1.state.orientation === 'black';
        var shows = JSON.stringify([squares, black]);
        if (marks.dataset.shows === shows) { return; }
        marks.dataset.shows = shows;
        marks.textContent = '';
        squares.forEach(function (one) {
            var file = 'abcdefgh'.indexOf(one[0][0]);
            var rank = Number(one[0][1]) - 1;
            var mark = make('i', 'lv-mark lv-' + one[1], marks);
            mark.style.left = (black ? 7 - file : file) * 12.5 + '%';
            mark.style.top = (black ? rank : 7 - rank) * 12.5 + '%';
        });
    }

    /* -- the rest of the page ------------------------------------------------------ */

    /** What the page says in its line for messages, or '' to let it say what it always does. */
    function line() {
        var now = status();
        if (!isOn()) { return ''; }
        if (now.offline) { return t('offline'); }
        if (said && performance.now() < saidUntil) { return said; }
        if (running()) { return ''; }
        if (now.game) { return result(); }
        if (seeks()) { return t('seeking', { clock: now.seeking }) + (now.pieces_ready === false ? ' ' + t('set_up') : ''); }
        if (now.state === 'connecting') { return t('connecting'); }
        return reason(now.message || now.error || now.seek_error) || t('idle');
    }

    /** Which keys the page shows: search, draw, resign, off. */
    function has(what) {
        if (!isOn()) { return what !== 'off'; }
        if (what === 'off') { return mine !== false; }
        return Boolean(mine) && (what === 'search' ? !running() : Boolean(running()));
    }

    function searchWord() { return !isOn() ? 'game.new' : seeks() ? 'lv.stop_search' : status().game ? 'lv.new_opponent' : 'lv.search'; }

    function showKeys() {
        [['newGameBtn', 'search'], ['drawBtn', 'draw'], ['resignBtn', 'resign'], ['lichessOffBtn', 'off']].forEach(function (one) {
            byId(one[0]).hidden = !has(one[1]);
        });
        var word = byId('newGameBtn').querySelector('span');
        word.dataset.gk = searchWord();
        word.textContent = t(searchWord());
        byId('newGameBtn').disabled = isOn() && ['idle', 'seeking'].indexOf(status().state) < 0;
    }

    var refreshing = false;

    function refresh() {
        if (refreshing) { return; }
        refreshing = true;
        setTimeout(draw, 0);
    }

    function draw() {
        refreshing = false;
        if (isOn() !== wasOn) {
            wasOn = isOn();
            mine = null;
            asked = answered = said = '';
            if (wasOn) {
                learn();
                if (window.picoOverlay) { window.picoOverlay.close(); }
            }
            window.dispatchEvent(new Event('resize'));  // the board has more room or less
        }
        document.body.classList.toggle('lv-on', isOn());
        document.body.classList.toggle('lv-blank', isBlank());
        keepsMove();
        // Whose moves the board takes, and whether it shows a game at all
        var board = [isBlank(), isOn(), isOn() && !blocksMove('white'), isOn() && !blocksMove('black')].join();
        if (board !== wasBoard && window.chessground1) {
            wasBoard = board;
            // With an electronic board, moves on the page are only tried out there. On the screen they count.
            window.setWebExploreMode(info().has_board !== false && !isBlank());
            window.PicoBoardHints.refresh();
        }
        showKeys();
        showPanel();
        showStrip();
        showMarks();
        askIfNeeded();
        document.dispatchEvent(new Event('picolichess'));  // ivory.js draws its own part
    }

    var updateChessGround = null;

    window.PicoLichess = {
        search: search, off: off, line: line, has: has, searchWord: searchWord, isOn: isOn, isBlank: isBlank,
        nobody: function () { return t('nobody'); },
        account: function () { return isBlank() ? status().account : ''; },
        blocksMove: blocksMove, confirmMove: confirmMove, checkMove: checkMove, runs: function () { return Boolean(running()); },
        refresh: refresh,
        setWords: function (catalog) { words = catalog || {}; refresh(); }
    };

    byId('lichessOffBtn').addEventListener('click', off);
    document.addEventListener('picoinfo', refresh);
    document.addEventListener('DOMContentLoaded', function () {
        updateChessGround = window.updateChessGround;
        window.updateChessGround = function () {
            if (keepsMove()) { return; }
            updateChessGround.apply(this, arguments);
            drawBlank();
        };
        byId('flipOrientationBtn').addEventListener('click', refresh);
        // The time in a question, and a question that had to wait for another one
        setInterval(function () {
            if (!isOn()) { return; }
            window.PicoAsk.update();
            refresh();
            if (mine !== true && performance.now() > learnAt) { learn(); }  // somebody may sign in
        }, TICK_MS);
        refresh();
    });
}());
