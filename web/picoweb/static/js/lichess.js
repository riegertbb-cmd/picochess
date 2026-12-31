/*
  The page /lichess: the Lichess accounts of the users, and playing with one of them.
  Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
  Copyright (C) 2026 Andreas Rieger and Claude (AI by Anthropic)
  This file is part of PicoChess and is licensed under the GNU General Public
  License, version 3 or (at your option) any later version. See LICENSE.

  Every two seconds it asks /lichess/status and shows what comes. On another device the
  user is who has signed in; at the display one is chosen, and their password asked for
  where the server wants it. See lichess/web.py and docs/lichess.md.
*/
(function () {
    'use strict';
    var WORDS = window.PicoLichessWords;
    var now = null;         // the last status
    var chosen = '';        // the user this page is about
    var good = '';          // words about something that has worked
    var said = '';          // the answer to the last command here, already in the language of the page
    var sending = false;
    var abortable = false;
    var toTheBoard = false; // Lichess is being switched on here: the page with the board comes next
    var asksForBoard = false;
    var answer = null;      // what to do when the question on the page is answered

    function t(key, values) {
        return (WORDS.page[key] || key).replace(/\{(\w+)\}/g, function (all, name) {
            return values && name in values ? values[name] : all;
        });
    }
    function byId(id) { return document.getElementById(id); }
    function show(id, visible) { byId(id).classList.toggle('hidden', !visible); }

    // what PicoChess says, in the language of the page; "for 29 minutes" stands there as "for {n} minutes"
    function ownWords(message) {
        var number = (/\d+/.exec(message) || ['{n}'])[0];
        var own = WORDS.reasons[message] || WORDS.reasons[message.replace(number, '{n}')];
        return own ? own.replace('{n}', number) : message;
    }

    // How the board stands is asked every time, so an older answer about it is out of date.
    var ABOUT_THE_BOARD = ['no electronic board is set, so you play on the screen', 'connect the electronic board first'];
    function isAboutTheBoard(words) {
        return ABOUT_THE_BOARD.some(function (reason) { return ownWords(reason) === words; });
    }

    function user() {
        return ((now && now.users) || []).filter(function (one) { return one.kennung === chosen; })[0] || null;
    }

    // "Gewonnen (Aufgabe)" instead of "1-0 (resign)"; the result alone when the game is gone
    function resultText(status) {
        var game = status.game;
        if (!game || !game.finished) { return status.last_result || ''; }
        var outcome = game.winner ? t(game.winner === game.color ? 'won' : 'lost')
            : t(game.status === 'aborted' || game.status === 'noStart' ? 'nogame' : 'drawn');
        return outcome + ' (' + (WORDS.page['st_' + game.status] || game.status) + ')';
    }

    /* -- questions, on the page itself: the display of an appliance has no other place -- */

    function closeQuestion() {
        answer = null;
        asksForBoard = false;
        byId('ask-password').value = '';
        show('ask', false);
        show('switch', true);
    }

    // done(password) is called when the user goes on; the key says what it does
    function question(text, key, wantsPassword, done) {
        byId('ask-text').textContent = text;
        byId('ask-yes').textContent = t(key);
        show('ask-password-box', wantsPassword);
        byId('ask-password').value = '';
        byId('ask-yes').className = wantsPassword ? 'primary' : 'danger';
        show('switch', false);
        show('ask', true);
        answer = done;
        byId(wantsPassword ? 'ask-password' : 'ask-no').focus();
        byId('ask').scrollIntoView({block: 'nearest'});
    }

    // at the display nobody has signed in, so a user with a password is asked for it
    function withPassword(needed, done) {
        var one = user();
        if (!now || !now.at_device || !needed || !one || !one.password) { done(''); return; }
        question(t('password_of', {user: one.name}), 'go_on', true, done);
    }

    /* -- commands -- */

    function send(url, options, done) {
        if (sending) { return; }
        sending = true;
        good = '';
        options.method = 'POST';
        fetch(url, options).then(function (response) {
            return response.json().catch(function () { return {}; }).then(function (data) {
                said = response.ok ? '' : data.text || ownWords(data.error || '') || t('no_link');
                if (response.ok && done) { done(data); }
            });
        }).catch(function () { said = t('no_link'); }).then(function () {
            sending = false;
            refresh();
            window.setTimeout(refresh, 400);
            window.setTimeout(refresh, 1500);
        });
    }

    function play(action, values) {
        var body = new URLSearchParams({action: action});
        Object.keys(values || {}).forEach(function (key) { body.set(key, values[key]); });
        send('/lichess/action', {body: body});
    }

    function change(action, values, done) {
        withPassword(true, function (password) {
            var wish = {action: action, player: chosen, password: password};
            Object.keys(values || {}).forEach(function (key) { wish[key] = values[key]; });
            send('/lichess/account', {headers: {'Content-Type': 'application/json'}, body: JSON.stringify(wish)}, done);
        });
    }

    /** Switches on, after the questions that belong to it: about the game that runs, and how to play without a board. */
    function switchOn(asked, screen) {
        if (now.engine_game && !asked) {
            question(t('engine_game'), 'on', false, function () { switchOn(true); });
        } else if (now.board && !screen) {
            question(t('no_board'), 'play_screen', false, function () { switchOn(true, true); });
            asksForBoard = true;
        } else {
            withPassword(!(user() || {}).here, function (password) {
                play('on', Object.assign({player: chosen, password: password}, screen ? {screen: '1'} : {}));
                toTheBoard = true;
            });
        }
    }

    function switchOff() {
        if (now.state !== 'playing' || !now.game) { play('off'); return; }
        var how = abortable ? 'abort' : 'resign';
        question(t(abortable ? 'off_start' : 'off_running'), how + '_off', false, function () { play('off', {how: how}); });
    }

    /* -- showing how things stand -- */

    function renderPlayers(status) {
        var box = byId('player');
        var users = status.users || [];
        var known = users.map(function (one) { return one.kennung; });
        if (status.playing && known.indexOf(status.playing) >= 0) {
            chosen = status.playing;
        } else if (known.indexOf(chosen) < 0) {
            chosen = known.indexOf(status.clock_player) >= 0 ? status.clock_player : known[0] || '';
        }
        var content = JSON.stringify(users.map(function (one) { return [one.kennung, one.name]; }));
        if (box.dataset.content !== content) {
            box.dataset.content = content;
            box.textContent = '';
            users.forEach(function (one) { box.appendChild(new Option(one.name, one.kennung)); });
        }
        box.value = chosen;
        box.disabled = Boolean(status.enabled) || Boolean(answer);
        show('player-box', Boolean(status.at_device) && users.length > 1);
    }

    function renderAccount(status) {
        var one = user();
        // what concerns an account rests while somebody plays with it
        show('account-box', Boolean(status.ready) && !status.enabled);
        show('a-connect', Boolean(one) && !one.account);
        show('a-connected', Boolean(one) && Boolean(one.account));
        show('a-device', Boolean(one) && Boolean(status.device_token));
        if (!one) { byId('a-text').textContent = t('no_users'); return; }
        byId('a-text').textContent = t(one.account ? 'connected_as' : 'not_connected', {user: one.name, account: one.account});
        byId('btn-device').textContent = t('take_device', {user: one.name});
        byId('here').checked = Boolean(one.here);
        byId('a-hint').textContent = status.kiosk ? t(one.password ? 'kiosk' : 'needs_password', {user: one.name}) : t('connect_text');
        byId('a-address').textContent = 'http://' + status.address + '/lichess';
        show('a-address', Boolean(status.kiosk) && one.password);
        show('btn-connect', !status.kiosk);
    }

    function render(status) {
        now = status;
        var state = status.state || 'off';
        var game = status.game;
        var playing = state === 'playing';
        var busy = state === 'busy';
        renderPlayers(status);
        renderAccount(status);
        byId('state').textContent = t('s_' + state) + (state === 'seeking' && status.seeking ? ' ' + status.seeking : '');
        byId('account').textContent = status.account || '';
        var problem = said || ownWords(status.message || status.error || '');
        if (isAboutTheBoard(problem)) { problem = ''; }
        if (toTheBoard && !sending) {
            if (status.enabled) { window.location.href = '/'; return; }
            if (problem) { toTheBoard = false; }
        }
        if (asksForBoard && !status.board) { closeQuestion(); }
        var screen = Boolean(status.enabled && status.screen);
        var noBoard = Boolean(status.board) && !screen;
        byId('board-note').textContent = screen ? t('board_screen') : noBoard ? ownWords(status.board) : '';
        byId('board-note').classList.toggle('good', screen);
        show('board-note', noBoard || screen);
        show('to-board', screen && !status.board);
        show('how-box', !playing && !busy);
        show('how-link', !status.kiosk);
        var message = problem || good;
        byId('message').textContent = message;
        byId('message').classList.toggle('good', !problem);
        show('message', Boolean(message));
        byId('btn-on').disabled = Boolean(status.enabled) || !user() || !user().account;
        byId('btn-off').disabled = !status.enabled || !status.may_switch_off || (playing && !game);
        show('seek-box', Boolean(status.enabled) && !playing && !busy && state !== 'error');
        byId('btn-cancel').disabled = state !== 'seeking';
        Array.prototype.forEach.call(document.querySelectorAll('#presets button'), function (button) {
            button.disabled = noBoard || state !== 'idle';
        });
        var challenge = status.challenge;
        show('challenge-box', Boolean(challenge) && Boolean(status.enabled) && !playing);
        byId('btn-accept').disabled = noBoard;
        if (challenge) {
            byId('c-from').textContent = (challenge.from || '?') + (challenge.rating ? ' (' + challenge.rating + ')' : '');
            byId('c-clock').textContent = challenge.clock + ', ' + t(challenge.rated ? 'ratedyes' : 'ratedno');
            byId('c-color').textContent = t(challenge.color === 'white' || challenge.color === 'black' ? challenge.color : 'random');
        }
        show('game-box', Boolean(game) && playing);
        if (game && playing) {
            var rating = game.opponent_rating ? ' (' + game.opponent_rating + ')' : '';
            byId('g-opponent').textContent = (game.opponent || '?') + rating;
            byId('g-color').textContent = t(game.color);
            byId('g-clock').textContent = game.clock + ', ' + t(game.rated ? 'ratedyes' : 'ratedno');
            byId('g-status').textContent = (game.finished ? game.status : t('running')) + ', ' + t('moves_played') + ' ' + Math.ceil(game.moves / 2);
            show('g-draw', Boolean(game.opponent_offers_draw));
            show('btn-draw-no', Boolean(game.opponent_offers_draw));
            byId('btn-draw').textContent = t(game.opponent_offers_draw ? 'drawaccept' : 'draw');
            byId('btn-draw').disabled = Boolean(game.own_draw_offer) && !game.opponent_offers_draw;
            show('g-takeback', Boolean(game.opponent_proposes_takeback));
            show('btn-tb-yes', Boolean(game.opponent_proposes_takeback));
            show('btn-tb-no', Boolean(game.opponent_proposes_takeback));
            show('g-gone', Boolean(game.opponent_gone));
            abortable = game.moves < 2;
            byId('btn-resign').textContent = t(abortable ? 'abort' : 'resign');
        }
        show('result-box', Boolean(status.last_result) && !playing);
        byId('last-result').textContent = resultText(status);
    }

    function refresh() {
        fetch('/lichess/status', {cache: 'no-store'}).then(function (response) {
            return response.json().then(function (data) {
                if (response.ok) { render(data); return; }
                byId('state').textContent = data.text || '…';
            });
        }).catch(function () { byId('state').textContent = '…'; });
    }

    /* -- what the user does -- */

    document.addEventListener('click', function (event) {
        var button = event.target.closest('button[data-action]');
        if (!button || button.disabled) { return; }
        var action = button.getAttribute('data-action');
        if (action === 'resign') {
            if (abortable) { action = 'abort'; }    // a move that comes in meanwhile must not turn it into a resignation
            question(t('confirm_' + action), action, false, function () { play(action); });
        } else if (action === 'on') {
            switchOn();
        } else if (action === 'off') {
            switchOff();
        } else if (action === 'seek') {
            play('seek', {
                minutes: button.getAttribute('data-minutes'),
                increment: button.getAttribute('data-increment'),
                rated: byId('rated').checked ? 'true' : 'false'
            });
        } else {
            play(action);
        }
    });

    byId('ask').addEventListener('submit', function (event) {
        event.preventDefault();
        var done = answer;
        var password = byId('ask-password').value;
        closeQuestion();
        if (done) { done(password); }
    });
    byId('ask-no').addEventListener('click', function () { closeQuestion(); refresh(); });

    byId('player').addEventListener('change', function () {
        chosen = byId('player').value;
        said = '';
        byId('token').value = '';
        if (now) { render(now); }
    });

    byId('btn-connect').addEventListener('click', function () {
        change('begin', {}, function (data) { window.location.href = data.url; });
    });
    byId('token-form').addEventListener('submit', function (event) {
        event.preventDefault();
        var token = byId('token').value;
        change('token', {token: token}, function () { byId('token').value = ''; });
    });
    byId('here').addEventListener('change', function () { change('here', {on: byId('here').checked}); });
    byId('btn-remove').addEventListener('click', function () {
        question(t('confirm_remove', {account: (user() || {}).account || ''}), 'remove', false, function () { change('remove'); });
    });
    byId('btn-device').addEventListener('click', function () { change('device'); });

    Array.prototype.forEach.call(document.querySelectorAll('[data-t]'), function (node) {
        node.textContent = t(node.getAttribute('data-t'));
    });

    // back from Lichess; the address may come from anywhere, so only known words are shown
    var back = new URLSearchParams(window.location.search).get('said');
    if (back !== null) {
        if (back === 'connected') { good = t('connected'); } else { said = WORDS.reasons[back] || WORDS.reasons['Lichess was not allowed']; }
        window.history.replaceState(null, '', '/lichess');
    }

    refresh();
    window.setInterval(refresh, 2000);
}());
