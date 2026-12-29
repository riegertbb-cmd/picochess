/*
  Put into every page of another device (accounts/web.py): when PicoChess refuses something
  because nobody has signed in, or no administrator, this offers the way to the page /login.
  Copyright (C) 2026 Andreas Rieger and Claude (AI by Anthropic)
  This file is part of PicoChess and is licensed under the GNU General Public
  License, version 3 or (at your option) any later version. See LICENSE.
*/
(function () {
    'use strict';

    if (window.picoLogin) { return; }  // a script may run again when jQuery moves the page around
    window.picoLogin = true;

    var HEADER = 'X-PicoChess-Login';
    var german = document.currentScript && document.currentScript.dataset.language === 'de';
    var GERMAN = {
        user: 'Dafür musst du dich anmelden.', admin: 'Das darf nur ein Verwalter.', go: 'Anmelden', no: 'Abbrechen'
    };
    var ENGLISH = {
        user: 'Please sign in to do this.', admin: 'Only an administrator may do this.', go: 'Sign in', no: 'Cancel'
    };
    var box = null;

    function key(label, blue, action) {
        var button = document.createElement('button');
        button.type = 'button';
        button.textContent = label;
        button.style.cssText = 'min-height:52px;padding:6px 20px;border:0;margin:0;font:inherit;color:#fff;background:' + (blue ? '#1f4fc0' : '#5d574b');
        button.addEventListener('click', action);
        return button;
    }

    function offer(who) {
        if (box) { return; }
        // fork: web/words; the language may have changed while the main page was open
        var pages = window.picoWords;
        var words = (pages ? pages.lang === 'de' : german) ? GERMAN : pages ? pages.dict(ENGLISH) : ENGLISH;
        box = document.createElement('div');
        box.setAttribute('role', 'alertdialog');
        box.setAttribute('aria-label', words[who]);
        box.style.cssText = 'position:fixed;left:0;right:0;bottom:var(--pa-keys,0px);z-index:100000;display:flex;flex-wrap:wrap;gap:10px;'
            + 'align-items:center;justify-content:center;padding:14px;background:#151412;color:#ece5d3;font:600 18px/1.3 system-ui,sans-serif';
        var text = document.createElement('span');
        text.textContent = words[who];
        box.appendChild(text);
        box.appendChild(key(words.go, true, function () {
            var here = window.location.pathname + window.location.search;
            window.location.href = '/login?next=' + encodeURIComponent(here) + (who === 'admin' ? '&admin=1' : '');
        }));
        box.appendChild(key(words.no, false, function () { box.remove(); box = null; }));
        document.body.appendChild(box);
    }

    function look(status, who) {
        if ((status !== 401 && status !== 403) || (who !== 'user' && who !== 'admin')) { return; }
        // The menu of the main page says it itself, see static/js/account-strip.js
        if (document.dispatchEvent(new CustomEvent('picologin', { detail: who, cancelable: true }))) { offer(who); }
    }

    var fetchBefore = window.fetch;
    window.fetch = function () {
        return fetchBefore.apply(this, arguments).then(function (answer) {
            look(answer.status, answer.headers.get(HEADER));
            return answer;
        });
    };

    var openBefore = XMLHttpRequest.prototype.open;
    XMLHttpRequest.prototype.open = function (method, address) {
        this.addEventListener('load', function () {
            // the header of another web site may not be read, and the browser would complain on the console
            if (new URL(address, window.location.href).origin === window.location.origin) {
                look(this.status, this.getResponseHeader(HEADER));
            }
        });
        return openBefore.apply(this, arguments);
    };
}());
