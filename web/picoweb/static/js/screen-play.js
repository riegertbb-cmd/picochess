/*
  Playing against the engine on the screen although an electronic board is set, in both looks.
  Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
  Copyright (C) 2026 Andreas Rieger and Claude (AI by Anthropic)
  This file is part of PicoChess and is licensed under the GNU General Public
  License, version 3 or (at your option) any later version. See LICENSE.

  How things stand comes with the system information (`screen_play`, see screenplay.py). This page
  decides nothing: it asks the player, sends the answer to /channel and goes by what comes back. So
  several pages always agree, and a question goes away on all of them when it is answered on one.

  Without its board PicoChess would leave a move of this page without an answer. So whoever makes one,
  or begins a game, is asked first (settleMove(), beforeNewGame()). While Lichess is on, this file
  rests: lichess-view.js has questions of its own. Words come from web/screen_texts.py, and from
  lichess/view_texts.py where Lichess asks the same.
*/
(function () {
    'use strict';

    var TICK_MS = 1000;
    var TAKEN_MS = 3000;   // a move that was sent is taken long before

    var words = {};
    var asked = '';        // the question of the server that was opened last
    var hadBoard = null;   // has_board, when this page was last set up for it
    var strip = null;

    function byId(id) { return document.getElementById(id); }

    function t(key, values) {
        var text = words[key] || key;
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

    function info() { return window._picoSystemInfo || {}; }
    function status() { return window.PicoLichess.isOn() ? {} : info().screen_play || {}; }
    function question() { return status().question || ''; }

    /** A move on this page would get no answer: the board counts, and it is not there. */
    function isMissing() { return Boolean(status().missing) && info().has_board !== false; }

    /* -- commands ---------------------------------------------------------- */

    /** Sends an answer. What comes back is how things stand now, and whether it worked. */
    function send(what) {
        return fetch('/channel', { method: 'POST', body: new URLSearchParams({ action: 'screen_play', do: what }) })
            .then(function (response) { return response.json(); })
            .then(function (data) {
                if (data.screen_play) {
                    Object.assign(window._picoSystemInfo, { screen_play: data.screen_play, has_board: data.has_board });
                    draw();
                }
                if (data.error) { window.PicoGame.say(t('screen.' + data.error)); }
                return Boolean(data.success);
            }).catch(function () { return false; });
    }

    /* -- asked because the player does something ------------------------------ */

    /** The keys for who has no board: look for it once more, or play on the screen. */
    function ways() {
        return (status().anew ? [{ word: t('lv.anew'), value: 'anew', kind: 'plain' }] : [])
            .concat([{ word: t('lv.play_screen'), value: 'on', kind: 'main' }]);
    }

    /**
     * Called before a move of this page is made. Answers with true when the move must not go on as usual: the piece
     * goes back then, or again() makes the move once more, and it counts.
     */
    function settleMove(colour, again) {
        if (window.webExploreMovesActive || !window.isLiveMoveEntryPosition() || window.PicoGame.isOver() ||
            window.PicoControl.watches()) { return Promise.resolve(false); }
        if (!isMissing()) {
            // In the other look the page says so itself
            if (status().there && !status().on && window.PicoGame.ownSide() && info().has_board && !byId('ivory')) {
                window.PicoGame.say(t('screen.only_tried'));
            }
            return Promise.resolve(false);
        }
        return window.PicoAsk({
            title: t('lv.none_title'), text: t('screen.move_text'), still: isMissing,
            choices: [{ word: t('common.back') }, { word: t('screen.try'), value: 'try', kind: 'plain' }].concat(ways())
        }).then(function (value) {
            if (value === 'try') { return false; }  // asked again when the player is back at the game
            return (value ? send(value) : Promise.resolve(false)).then(function (done) {
                if (value === 'on' && done && colour === window.PicoGame.ownSide() && window.canSubmitWebBoardMove(colour)) {
                    again();
                } else {
                    window.updateChessGround();  // the piece goes back
                }
                return true;
            });
        });
    }

    /** Before a new game, when the board is missing: resolves to true when the game may begin on the screen. */
    function beforeNewGame() {
        return window.PicoAsk({
            title: t('lv.none_title'), text: t('screen.new_text'), still: isMissing,
            choices: [{ word: t('play.cancel') }].concat(ways())
        }).then(function (value) {
            return value ? send(value).then(function (done) { return done && value === 'on'; }) : false;
        });
    }

    /** The row in the question for a new game that leads back to the board. */
    function addRow(body, row) {
        if (!status().on || !status().there) { return; }
        row(body, t('screen.where'), function () { send('board'); }, t('screen.to_board')).textContent = t('screen.here');
    }

    /* -- asked because something happened --------------------------------------- */

    function askLost(still) {
        var now = status();
        window.PicoAsk({
            title: t('lv.lost_title'), still: still,
            text: (now.anew_failed ? t('lv.anew_failed') + ' ' : '') + t('screen.lost_text'),
            choices: [{ word: t('lv.wait') }]
                .concat(now.anew ? [{ word: t('lv.anew'), value: 'anew', kind: 'plain' }] : [])
                .concat([{ word: t('lv.go_on_screen'), value: 'on', kind: 'main' }])
                .concat(window.PicoGame.canEnd() ? [{ word: t('game.resign'), value: 'end', kind: 'danger' }] : [])
        }).then(function (value) {
            if (question() !== 'lost') { return; }  // answered elsewhere, or the board is there again
            if (value === 'end') {
                // asks once more; "no" leads back here
                Promise.resolve(window.PicoGame.resign()).then(function () { asked = ''; });
            } else {
                send(value || 'wait');
            }
        });
    }

    function askBack(still) {
        var runs = window.PicoGame.canEnd();
        window.PicoAsk({
            title: t('lv.back_title'), text: t(runs ? 'screen.back_text' : 'lv.back_idle'), still: still,
            choices: [{ word: t(runs ? 'lv.go_on_screen' : 'lv.stay') }, { word: t('lv.to_board'), value: 'board', kind: 'main' }]
        }).then(function (value) {
            if (question() === 'back') { send(value || 'stay'); }
        });
    }

    function askIfNeeded() {
        var now = window.PicoControl.watches() ? '' : ['lost', 'back'].indexOf(question()) >= 0 ? question() + Boolean(status().anew_failed) : '';
        if (!now) { asked = ''; return; }
        if (now === asked || window.PicoAsk.isOpen()) { return; }  // the player answers something else first
        asked = now;
        function still() { return question() + Boolean(status().anew_failed) === now; }
        if (question() === 'lost') { askLost(still); } else { askBack(still); }
    }

    /* -- the strip above the keys ------------------------------------------------ */

    /** [text, word of the key, what it does] or null */
    function stripContent() {
        if (window.PicoControl.watches()) { return null; }  // for who plays
        if (question() === 'waiting') { return [t('lv.waiting'), t('lv.other_way'), 'ask']; }
        if (question() !== 'moving') { return null; }
        var squares = status().squares || [];
        var text = !squares.length ? t('lv.moving_done')
            : squares.length === 1 ? t('lv.moving_one', { square: squares[0][0] }) : t('lv.moving', { n: squares.length });
        return [text, t('lv.stay'), 'stay'];
    }

    function showStrip() {
        var content = stripContent();
        if (!content) {
            if (strip) { strip.hidden = true; }
            return;
        }
        if (!strip) {
            strip = make('div', 'lv-strip sp-strip');  // looks like that of lichess-view.js
            strip.setAttribute('role', 'status');
            make('span', 'lv-text', strip);
            var key = make('button', 'lv-key', strip);
            key.type = 'button';
            key.addEventListener('click', function () { send(strip.dataset.does); });
            var ivory = document.querySelector('#ivory .iv-keys');
            if (ivory) { ivory.insertBefore(strip, ivory.firstChild); } else { byId('row-game-keys').before(strip); }
        }
        strip.hidden = false;
        strip.dataset.does = content[2];
        content.slice(0, 2).forEach(function (text, at) {
            if (strip.children[at].textContent !== text) { strip.children[at].textContent = text; }
        });
    }

    /* -- the page ------------------------------------------------------------------ */

    function draw() {
        if (!window.chessground1) { return; }
        var board = info().has_board;
        if (board !== undefined && board !== hadBoard) {
            // With a board, moves of this page are only tried out here. Without one they count.
            if (hadBoard !== null && !window.PicoLichess.isOn()) {
                window.setWebExploreMode(board && info().interaction_mode !== 'remote');
                window.PicoBoardHints.refresh();
            }
            hadBoard = board;
        }
        if (isMissing() && !window.webExploreMode && window.isLiveMoveEntryPosition() && info().interaction_mode !== 'remote') {
            window.setWebExploreMode(true);  // or the pieces could not be moved at all, and nobody would be asked
        }
        document.body.classList.toggle('sp-asks', Boolean(stripContent()));
        showStrip();
        askIfNeeded();
    }

    /**
     * After a move was sent. The page shows it at once, but PicoChess may have dropped it, because a new game was just
     * being set up or the connection was away. It would stand there as made, and nothing would happen any more.
     */
    function checkMove() {
        if (window.PicoLichess.isOn()) { return; }  // asks for itself
        var at = window.currentPosition;
        function shows() { return window.currentPosition === at && !window.webExploreMode; }
        function position(fen) { return fen.split(' ').slice(0, 2).join(' '); }
        setTimeout(function () {
            if (!shows()) { return; }
            fetch('/dgt?action=get_last_move', { cache: 'no-store' }).then(function (response) { return response.json(); }).then(function (data) {
                if (!shows() || data && data.fen && position(data.fen) === position(at.fen)) { return; }
                window.goToDGTFen();
                window.PicoGame.say(t('screen.not_taken'));
            }).catch(checkMove);
        }, TAKEN_MS);
    }

    window.PicoScreenPlay = {
        settleMove: settleMove, checkMove: checkMove, beforeNewGame: beforeNewGame, addRow: addRow,
        isMissing: isMissing,
        isOn: function () { return Boolean(status().on); },
        refresh: draw,
        setWords: function (catalog) { words = catalog || {}; draw(); }
    };

    document.addEventListener('picoinfo', function () { setTimeout(draw, 0); });  // app.js takes the news first
    document.addEventListener('DOMContentLoaded', function () {
        setInterval(draw, TICK_MS);  // a question that had to wait for another one
        draw();
    });
}());
