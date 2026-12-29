/*
 * Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program. If not, see <http://www.gnu.org/licenses/>.
 */

/*
 * No screen saver on this phone or computer while a game is running (menu Display).
 *
 * Browsers offer the Screen Wake Lock only to pages with HTTPS, which PicoChess does not have yet. Without it a
 * tiny video helps: Chrome, Edge and Firefox leave the screen on while a page that is seen plays a media stream
 * (Chromium: video_wake_lock.cc, Firefox: HTMLVideoElement::ShouldCreateVideoWakeLock). Safari, and with it every
 * browser on an iPhone or iPad, does so only for videos with sound. There nothing is promised.
 *
 * The display of the chess computer itself is no business of this script.
 */
(function () {
    'use strict';

    var SAVED = 'pico-awake';
    var LOOK = 10 * 1000;             // how often to see whether a game is running
    var LEFT_ALONE = 60 * 60 * 1000;  // no move and no touch for so long: nobody is there any more

    var holding = null;   // {release}, while the screen is kept on
    var asking = false;
    var sign = Date.now();  // of life
    var position = '';

    function isRemote() {
        return !/^(127\.0\.0\.1|localhost|::1|\[::1\])$/i.test(window.location.hostname || '');
    }

    function hasLock() { return Boolean(navigator.wakeLock && navigator.wakeLock.request); }

    /** On an iPhone Firefox and Chrome are called FxiOS and CriOS: they are Safari inside. */
    function videoHelps() {
        return /(Firefox|Chrome)\//.test(navigator.userAgent || '') &&
            Boolean(window.HTMLCanvasElement && window.HTMLCanvasElement.prototype.captureStream);
    }

    function isPossible() { return hasLock() || videoHelps(); }

    function isWanted() {
        try { return window.localStorage.getItem(SAVED) !== 'off'; } catch (error) { return true; }
    }

    function isNeeded() {
        var last = (window.fenHash && window.fenHash.last) || {};
        if (last.fen !== position) { position = last.fen; sign = Date.now(); }
        return isWanted() && !document.hidden && Date.now() - sign < LEFT_ALONE && window.PicoGame.canEnd();
    }

    function byLock() {
        return navigator.wakeLock.request('screen').then(function (lock) {
            var mine = { release: function () { lock.release(); } };
            lock.addEventListener('release', function () { if (holding === mine) { holding = null; } });
            return mine;
        });
    }

    function byVideo() {
        var canvas = document.createElement('canvas');
        canvas.width = canvas.height = 2;
        var pen = canvas.getContext('2d');  // Firefox gives no stream without it
        var video = document.createElement('video');
        video.muted = true;
        video.setAttribute('playsinline', '');
        video.setAttribute('aria-hidden', 'true');
        video.style.cssText = 'position:fixed;left:0;bottom:0;width:1px;height:1px;opacity:0;pointer-events:none';
        var stream = canvas.captureStream();
        video.srcObject = stream;
        document.body.appendChild(video);
        function draw() { pen.fillRect(0, 0, 2, 2); }  // a stream without pictures does not begin
        var drawing = setInterval(draw, 1000);
        draw();
        function release() {
            clearInterval(drawing);
            stream.getTracks().forEach(function (track) { track.stop(); });
            video.pause();
            video.srcObject = null;
            video.remove();
        }
        return video.play().then(function () { return { release: release }; }, function (error) {
            release();
            throw error;
        });
    }

    function look() {
        if (!isNeeded()) {
            if (holding) { holding.release(); }
            holding = null;
            return;
        }
        if (holding || asking) { return; }
        asking = true;
        (hasLock() ? byLock() : byVideo()).then(function (hold) {
            asking = false;
            holding = hold;
            if (!isNeeded()) { look(); }
        }, function () { asking = false; });  // a touch may be missing, or the battery is low: the next look tries again
    }

    window.PicoAwake = {
        isRemote: isRemote,
        isPossible: isPossible,
        isWanted: isWanted,
        isHolding: function () { return Boolean(holding); },
        toggle: function () {
            try { window.localStorage.setItem(SAVED, isWanted() ? 'off' : 'on'); } catch (error) { /* a private window */ }
            look();
        }
    };

    if (!isRemote() || !isPossible()) { return; }
    ['pointerdown', 'keydown'].forEach(function (name) {
        document.addEventListener(name, function () { sign = Date.now(); }, true);
    });
    document.addEventListener('pointerup', function () { setTimeout(look, 0); }, true);
    document.addEventListener('visibilitychange', look);
    setInterval(look, LOOK);
}());
