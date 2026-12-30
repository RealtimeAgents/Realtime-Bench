"""How the five games are judged: by the game's own count, which its server reports (desktop_bridge)."""

from tide.tasks import Grade


class Game(Grade):
    def heard(self, line):
        self.server.ask("/start", {})

    def look(self):
        return self.server.ask("/state")

    def lost(self, state):
        """Why the game is over, once it is."""
        if state["result"]:
            return state["result"]["status"]
        return state["broken"] and "The game's page was closed or hidden"

    def broken(self, state):
        # A game stands still while its page is not seen. Only a page that is there and in front
        # has lost it through no doing of the player.
        if state["broken"] and self._page_is_seen():
            return state["broken"]
        return None

    def _page_is_seen(self):
        page = self.chrome.page_at(self.server.page)
        return page is not None and self.chrome.read(page, "document.hidden") is not True

    def results(self):
        state = self.look()
        return {"result": state["result"], "stood_still_s": state["stood_still_ms"] / 1000}

    # ---- what the sentences ask for ----------------------------------------------------------------
    def eaten(self, state):
        return (state["result"] or state)["eaten"]

    def rows(self, state):
        shown = state["labels"].get("Rows", "")
        return state["result"]["rows"] or 0 if state["result"] else int(shown) if shown.isdigit() else 0

    def saved(self, state):
        return state["result"]["saved"] if state["result"] else 0

    def won(self, state):
        return bool(state["result"]) and state["result"]["status"] == "won"
