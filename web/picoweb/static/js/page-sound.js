// The voice of PicoChess on this page: a phone or a computer in the network speaks as the chess computer does.
// Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
// This file is part of PicoChess and is licensed under the GNU General Public
// License, version 3 or (at your option) any later version. See LICENSE.
//
// The sound key is all it takes. The page tells the server whether it wants to speak, and the server then sends it the
// clips of the chosen speaker. Only when no speaker is chosen does the browser speak with a voice of its own.
// As long as nobody has used the key on this browser, the page speaks by itself while a game against the engine is played
// on its screen (gamecontrol.py, speaks()), and the chess computer is silent meanwhile. That holds only while the page is
// to be seen and says so again and again: a phone that was put away cannot speak, and cannot say so either.
// Of several pages that one browser has open, only one speaks: the one that was turned on or looked at last.
// Rules: AGENTS.md, "PicoTalker Web Audio Routing". Tests: tests/page_sound_test.js.
(function () {
    'use strict';

    var SAVED = 'pico-sound';     // this browser remembers what was chosen
    var SPEAKER = 'pico-sound-page';  // and which of its pages speaks
    var LONGEST = 10000;          // a clip whose length is not known yet may take this long (ms)
    var TOO_OLD = 20000;          // what has waited longer than this belongs to a move that is long over
    var SAME_TAP = 700;           // the tap that lets the page speak may have been meant for the sound key
    var SAY_AGAIN = 5000;         // a page that speaks by itself says so this often (ms), see SPEAKS_BY_ITSELF_FOR in server.py
    var LOCALES = { en: 'en-US', de: 'de-DE', nl: 'nl-NL', fr: 'fr-FR', es: 'es-ES', it: 'it-IT' };
    // A hundredth of a second of silence: browsers let a page speak only after a tap, and this finds out
    var SILENCE = 'data:audio/wav;base64,UklGRnQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YVAAAACAgICAgICAgICAgICA' +
        'gICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgA==';

    var on = false;               // this page speaks
    var choice = '';              // what was chosen with the key, 'on' or 'off', where the browser cannot remember it
    var here = false;             // a game against the engine is played on this page
    var waiting = false;          // it would like to, but the browser asks for a tap first
    var tapped = -SAME_TAP;       // when such a tap came
    var me = String(Math.random());
    var quiet = false;            // another page of this browser speaks in its place
    var recorded = true;          // PicoChess has a speaker with clips
    var playable = canPlay();     // and this browser can play them
    // Sound > Announcements: which moves are said (none, opponent, both), and how a move is worded
    var choices = { moves: 'opponent', pawn: true, captures: 'natural', origin: false, castling_name: 'short' };
    var mode = '';
    var language = 'en';
    var words = {};
    var socket = null;
    var player = null;
    var queue = [];
    var playing = null;           // the clip that is heard now: {ends, timer}

    /** The clips are Ogg Vorbis. Safari, and with it every browser on an iPhone or iPad, plays that since 18.4 only. */
    function canPlay() {
        try { return document.createElement('audio').canPlayType('audio/ogg; codecs="vorbis"') !== ''; } catch (error) { return true; }
    }

    function remote() {
        return !/^(127\.0\.0\.1|localhost|::1|\[::1\])$/i.test(window.location.hostname || '');
    }

    /** chosen: 'on', 'off', or '' for what holds without a choice */
    function remember(chosen) {
        choice = chosen;
        try { window.localStorage.setItem(SAVED, chosen); } catch (error) { /* a private window */ }
    }

    function remembered() {
        try { return window.localStorage.getItem(SAVED) || ''; } catch (error) { return choice; }
    }

    /** Without a choice a page speaks while it is played on. Who has chosen "mute" gets no voice of the browser for it,
        and a browser that cannot play the clips leaves them to the chess computer. */
    function couldByItself() { return here && recorded && playable; }

    function byItself() { return couldByItself() && !remembered(); }

    /** Here the clips would be lost: such a page never speaks, whatever was chosen, or with "Only phone/PC speaks" nobody
        would. Without a speaker the browser has a voice of its own, and that works everywhere. */
    function isDeaf() { return recorded && !playable; }

    function wanted() { return !isDeaf() && remembered() === 'on' || byItself(); }

    function tellServer() {
        if (!socket || socket.readyState !== 1) { return; }
        socket.send(JSON.stringify(on && byItself() ? { sound: true, by_itself: true } : { sound: on }));
    }

    function show() {
        var button = document.getElementById('btn-mute');
        if (button) { button.classList.toggle('is-muted', !on); }
        document.dispatchEvent(new CustomEvent('picosound'));
    }

    /* ── the clips of the speaker ─────────────────── */

    function play(source, rate) {
        if (!player) { player = new Audio(); }  // the same one again and again: an iPad lets only that speak
        player.onended = player.onerror = player.onloadedmetadata = null;
        player.defaultPlaybackRate = rate > 0 ? rate : 1;
        player.src = source;
        player.playbackRate = player.defaultPlaybackRate;
        return Promise.resolve(player.play());
    }

    function silence() {
        if (playing) { window.clearTimeout(playing.timer); }
        playing = null;
        queue = [];
        if (player) {
            player.onended = player.onerror = player.onloadedmetadata = null;
            player.pause();
        }
        if (window.speechSynthesis) { window.speechSynthesis.cancel(); }
    }

    function next() {
        if (!on || playing) { return; }
        queue = queue.filter(function (clip) { return Date.now() - clip.came < TOO_OLD; });
        var clip = queue.shift();
        if (!clip) { return; }
        var turn = playing = { ends: 0, timer: null };

        function over() {
            if (playing !== turn) { return; }
            window.clearTimeout(turn.timer);
            playing = null;
            next();
        }
        // After the computer has slept, a clip may never tell that it has ended. All others would wait for it.
        function within(time) {
            window.clearTimeout(turn.timer);
            turn.ends = Date.now() + time;
            turn.timer = window.setTimeout(function () {
                if (playing !== turn) { return; }
                player.onended = player.onerror = player.onloadedmetadata = null;
                player.pause();
                player = null;  // it may be stuck for good
                over();
            }, time);
        }

        var played = play('data:' + (clip.audio.mime_type || 'audio/ogg') + ';base64,' + clip.audio.base64,
            clip.audio.rate);
        player.onended = player.onerror = over;
        player.onloadedmetadata = function () {
            var seconds = player.duration / player.playbackRate;
            if (playing === turn && isFinite(seconds)) { within(seconds * 1000 + 2000); }
        };
        within(LONGEST);
        played.catch(function (error) {
            if (playing !== turn) { return; }
            if (error && error.name === 'NotAllowedError') { askForTap(); } else { over(); }
        });
    }

    /** What was said while nobody could hear it is not said later. */
    function forgetOld() {
        if (playing && Date.now() > playing.ends) { silence(); }
        queue = queue.filter(function (clip) { return Date.now() - clip.came < TOO_OLD; });
        next();
    }

    /* ── on and off ───────────────────────────────── */

    function speaker() {
        try { return window.localStorage.getItem(SPEAKER); } catch (error) { return me; }
    }

    function claim() {
        try { window.localStorage.setItem(SPEAKER, me); } catch (error) { /* a private window */ }
    }

    function turn(speaks) {
        waiting = false;
        quiet = false;
        if (on !== speaks) {
            on = speaks;
            silence();
            if (on) {  // now, during the tap: later the browser may not allow it any more
                claim();
                play(SILENCE, 1).catch(function (error) {
                    if (error && error.name === 'NotAllowedError') { askForTap(); }
                });
            }
        }
        tellServer();  // also when only the reason is another one
        show();
    }

    function set(speaks) {
        if (speaks && isDeaf()) {  // the key stays "off"; what was chosen before counts again once the browser can play them
            if (window.PicoGame) { window.PicoGame.say(words['sound.cannot'] || ''); }
            return;
        }
        remember(speaks ? 'on' : 'off');
        turn(speaks);
    }

    /** Some browsers allow it at once, the others after the first tap. */
    function begin() {
        waiting = true;
        play(SILENCE, 1).then(function () { if (waiting && wanted()) { turn(true); } }, function () { });
    }

    /** Something has changed that decides whether a page speaks without a choice, or whether it can speak at all. */
    function follow() {
        if (!remote() || (remembered() && playable)) { return; }
        if (!wanted()) {
            if (on || waiting || quiet) { turn(false); }
        } else if (!on && !waiting && !quiet && !document.hidden) {
            begin();
        }
    }

    /** Nobody sees this page now. What came on by itself goes off until somebody does, and the chess computer speaks. */
    function rest() {
        silence();
        on = false;
        waiting = false;
        tellServer();
        show();
    }

    function askForTap() {
        silence();
        on = false;
        waiting = true;
        tellServer();
        show();
    }

    /** Another page of this browser speaks now. What was chosen stays as it is. */
    function makeWay() {
        silence();
        on = false;
        quiet = true;
        tellServer();
        show();
    }

    function onTap() {
        if (!waiting) { return; }
        if (!wanted()) {  // switched off in another window
            waiting = false;
            return;
        }
        tapped = Date.now();
        turn(true);
    }

    function toggle() {
        if (on && Date.now() - tapped < SAME_TAP) { return; }  // this very tap has just turned it on
        if (!on && couldByItself()) {  // back to what holds without a choice, or everything would be said twice
            remember('');
            turn(true);
        } else {
            set(!on);
        }
    }

    /* ── the voice of the browser ─────────────────── */

    function mayUseBrowser() {
        var config = window.picoWebConfig || {};
        return !!window.speechSynthesis && config.webSpeechFallback !== false;
    }

    function speak(text) {
        if (!on || recorded || !mayUseBrowser() || !text) { return; }
        var speech = new window.SpeechSynthesisUtterance(text);
        speech.lang = LOCALES[language] || LOCALES.en;
        // Safari takes the voice of the system otherwise. The list may still be empty when the page opens.
        var voice = window.speechSynthesis.getVoices().filter(function (one) {
            return String(one.lang).replace('_', '-').toLowerCase().indexOf(language) === 0;
        })[0];
        if (voice) { speech.voice = voice; }
        window.speechSynthesis.speak(speech);
    }

    function word(key, square) { return (words['say.' + key] || '').replace('{0}', square); }

    function square(name) { return name.charAt(0).toUpperCase() + ' ' + name.charAt(1); }

    /** Could another pawn have taken there? It stands two files away, beside the one that did. */
    function otherPawn(move, board) {
        var file = String.fromCharCode(2 * move.to.charCodeAt(0) - move.from.charCodeAt(0));
        var piece = /[a-h]/.test(file) && board.get ? board.get(file + move.from.charAt(1)) : null;
        return Boolean(piece) && piece.type === 'p' && piece.color === move.color;
    }

    /** One move as people say it, in the same way as movespeech.py: "Dame schlägt den Turm auf D 8, Schach". */
    function moveText(move, board) {
        var said, small = choices.castling_name === 'small' ? '_small' : '';
        if (move.flags.indexOf('k') >= 0) {
            said = word('kingside' + small);
        } else if (move.flags.indexOf('q') >= 0) {
            said = word('queenside' + small);
        } else {
            var who = word(move.piece), where = square(move.to), started = true;
            if (choices.origin) {
                who += ' ' + word('from', square(move.from));
            // Two pieces of a kind can go there: the notation says which one, and so does the voice
            } else if (/^[NBRQK]([a-h][1-8]?|[1-8])x?[a-h][1-8]/.test(move.san || '')) {
                who += ' ' + square(move.from);
            } else {
                started = false;
                if (move.captured && move.piece === 'p' && otherPawn(move, board)) {
                    who = word('file_pawn', move.from.charAt(0).toUpperCase());
                } else if (move.piece === 'p' && !move.captured && !choices.pawn) {
                    who = '';
                }
            }
            if (move.captured && choices.captures === 'brief') {
                said = [who, word('takes'), word(move.captured)].join(' ') + ', ' + where;
            } else if (move.captured) {
                said = [who, word('takes'), word('the_' + move.captured), word('on', where)].join(' ');
            } else {
                said = (who + ' ' + (started ? word('to', where) : where)).trim();
            }
            if (move.promotion) { said += ', ' + word(move.promotion); }
        }
        var state = stateText(board);
        return state ? said + ', ' + state : said;
    }

    function stateText(board) {
        if (board.in_checkmate()) { return word('mate'); }
        return board.in_check() ? word('check') : '';
    }

    /** Only "Schach" or "Schachmatt" for a move that is not announced. A replay has no own moves. */
    function wantedText(move, board, own) {
        var said = own && mode !== 'pgnreplay' ? choices.moves === 'both' : choices.moves !== 'none';
        return said ? moveText(move, board) : stateText(board);
    }

    /* ── what the page uses ───────────────────────── */

    window.PicoSound = {
        isRemote: remote,
        isOn: function () { return on; },
        set: set,
        toggle: toggle,
        moveText: moveText,
        /** `own`: the player has made the move */
        sayMove: function (move, board, own) {
            if (on && !recorded) { speak(wantedText(move, board, own)); }
        },
        /** The end of a game: 'white_wins', 'black_wins', 'draw' or 'over'. */
        sayEnd: function (end) { speak(word(end)); },
        /** Something else that has to be known, see game-notice.js. */
        say: speak,
        /** The browser speaks on this page, because PicoChess has no speaker. */
        speaksItself: function () { return on && !recorded && mayUseBrowser(); },
        clip: function (audio) {
            if (!on || !audio || !audio.base64) { return; }
            queue.push({ audio: audio, came: Date.now() });
            next();
        },
        /** A new connection: the server does not know yet whether this page speaks. */
        connected: function (connection) {
            socket = connection;
            tellServer();
            forgetOld();
        },
        /** Whether a game against the engine is played on this page, see control.js. */
        playedHere: function (now) {
            here = now;
            follow();
        },
        info: function (info) {
            if (info && Object.prototype.hasOwnProperty.call(info, 'recorded_voice')) {
                recorded = Boolean(info.recorded_voice);
                if (recorded && window.speechSynthesis) { window.speechSynthesis.cancel(); }
                follow();
            }
            if (info && info.announcements) { Object.assign(choices, info.announcements); }
            if (info && info.interaction_mode) { mode = info.interaction_mode; }
        },
        setWords: function (catalog, chosen) {
            words = catalog || {};
            language = LOCALES[chosen] ? chosen : 'en';
        }
    };

    show();
    if (!remote()) { return; }  // at the chess computer itself its loudspeaker speaks
    document.addEventListener('visibilitychange', function () {
        if (document.hidden) {
            if (byItself() && (on || waiting)) { rest(); }
            return;
        }
        if (quiet && wanted()) {
            turn(true);
        } else {
            forgetOld();
            follow();
        }
    });
    window.addEventListener('storage', function (event) {
        // Two that begin in the same moment both hear of the other: only what is written there now counts
        if (event.key === SPEAKER && speaker() !== me && on) { makeWay(); }
    });
    // A touch of the chess board makes no click, so both
    document.addEventListener('pointerup', onTap, true);
    document.addEventListener('click', onTap, true);
    window.setInterval(function () { if (on && byItself()) { tellServer(); } }, SAY_AGAIN);
    if (wanted()) { begin(); }
}());
