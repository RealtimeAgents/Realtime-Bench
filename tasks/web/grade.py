"""How the web tasks are judged: by their own server (serve.py), as in Realtime-Bench. Each names this
file in its task.toml."""

from tide.tasks import Grade


class WebTask(Grade):
    def heard(self, line):
        self.server.ask("/start", {})

    def look(self):
        return self.server.ask("/look")

    def done(self, state):
        return state["resolved"]

    def lost(self, state):
        return state["terminal_reason"]

    def faults(self):  # of the desktop only this counts, as before
        there = self.chrome.page_at(self.server.page)
        return [] if there else ["The task's page was closed or left"]

    def results(self):
        return self.server.ask("/verdict")
