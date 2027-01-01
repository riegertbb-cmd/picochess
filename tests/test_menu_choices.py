# Copyright (C) 2027 Andreas Rieger und Claude (KI von Anthropic)
#
# This file is part of PicoChess and is licensed under the GNU General Public
# License, version 3 or (at your option) any later version. See LICENSE.

"""A tile of the menu must not fall back to the old value after a choice (clock.html)."""

import re
import shutil
import unittest

from tests import test_web_clock_menu as clock_menu

NAMES = ("post", "ask", "reloadSettings", "refreshTutorSettings", "setTutorSettingsOptimistic")

# A server that takes a choice when told to, and a page of which only the value of one tile is looked at.
PAGE = r"""
var server = {tutor_comment: 'off'}, shown = server, now = 0, timers = [], asked = 0, status = 200, hold = null;
var window = {PicoAccount: {refuse: function() {}}, PicoGame: {refresh: function() {}}};
var sending = null, choices = 0, tutorNews = 0, tutorChosen = null, currentView = null;
function setTimeout(then, wait) { timers.push({at: now + wait, then: then}); }
function _origSetTutorWatch() {}
function applyTutorSettings(settings) { shown = window._picoTutorSettings = settings; return settings; }
function applyMenuText() {}
function updateTileStates() {}
function fetch(url, options) {
    if (options) return Promise.resolve({ok: status === 200, status: status, headers: {get: function() {}}});
    asked += 1;
    var answer = Object.assign({}, server);
    var ready = {json: function() { return Promise.resolve(answer); }};
    return hold ? new Promise(function(then) { hold.push(function() { then(ready); }); }) : Promise.resolve(ready);
}
async function settle() { for (var i = 0; i < 50; i++) await null; }
async function pass(time) {
    now += time;
    var due = timers.filter(function(one) { return one.at <= now; });
    timers = timers.filter(function(one) { return one.at > now; });
    due.forEach(function(one) { one.then(); });
    await settle();
}
function choose(value) {
    setTutorSettingsOptimistic({tutor_comment: value});
    post('action=picotutor&tutor=comment&val=' + value);
    refreshTutorSettings();  // the page of the tutor comes back and reads what is set
}
function confirm(value) { server = {tutor_comment: value}; window.setTutorSettings(server); }
"""


@unittest.skipUnless(shutil.which("node"), "Node.js is required for browser JavaScript tests")
class TestMenuChoices(unittest.TestCase):
    run_node = clock_menu.TestWebClockMenu.run_node

    @classmethod
    def setUpClass(cls):
        cls.template = clock_menu.CLOCK_HTML.read_text(encoding="utf-8")

    def play(self, story):
        setter = clock_menu._block(self.template, "window.setTutorSettings = function(settings") + ";\n"
        body = PAGE + setter + "(async function() { var seen = [];\n" + story + "\nconsole.log(JSON.stringify(seen)); })();"
        return self.run_node(NAMES, body)

    def test_choice_stays_until_it_is_confirmed(self):
        seen = self.play("choose('all'); await settle(); seen.push(shown.tutor_comment);"
                         "await pass(500); seen.push(shown.tutor_comment);"
                         "confirm('all'); await pass(4000); seen.push(shown.tutor_comment, asked);")
        self.assertEqual(["all", "all", "all", 1], seen)

    def test_old_answer_that_comes_after_the_confirmation(self):
        seen = self.play("hold = []; choose('all'); await settle(); confirm('all');"
                         "hold.forEach(function(go) { go(); }); await settle(); seen.push(hold.length, shown.tutor_comment);")
        self.assertEqual([1, "all"], seen)

    def test_choice_during_a_question_asks_again(self):
        seen = self.play("hold = []; refreshTutorSettings(); await settle(); choose('all'); await settle();"
                         "confirm('all'); var first = hold; hold = null; first.forEach(function(go) { go(); });"
                         "await settle(); seen.push(shown.tutor_comment, window._picoCurrentSettings.tutor_comment);")
        self.assertEqual(["all", "all"], seen)

    def test_choice_that_picochess_drops_goes_back(self):
        seen = self.play("choose('all'); await pass(2900); seen.push(shown.tutor_comment);"
                         "await pass(200); seen.push(shown.tutor_comment);")
        self.assertEqual(["all", "off"], seen)

    def test_refused_choice_goes_back_at_once(self):
        seen = self.play("status = 401; choose('all'); await settle(); seen.push(shown.tutor_comment);")
        self.assertEqual(["off"], seen)

    def test_answer_to_a_choice_that_never_comes(self):
        seen = self.play("sending = new Promise(function() {}); refreshTutorSettings(); await pass(1400);"
                         "seen.push(asked); await pass(200); seen.push(asked);")
        self.assertEqual([0, 1], seen)

    def test_menu_reads_settings_through_ask_only(self):
        """Apart from a change of the language, which the server tells when it is done."""
        menu = self.template
        for part in ("refreshTutorSettings", "reloadSettings", "showTime", "showSystem", "showEngine"):
            self.assertNotIn("fetch('/info?action=get_current_settings')", clock_menu._function(menu, part), part)
        self.assertEqual(1, len(re.findall(r"fetch\('/info\?action=get_current_settings'\)", menu)))


if __name__ == "__main__":
    unittest.main()
