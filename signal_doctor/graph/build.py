"""Build the LangGraph graph and drive one chat session (used by the UI, the eval and the tests)."""

import uuid
from typing import Callable

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import START, StateGraph
from langgraph.types import Command

from .nodes import make_nodes
from .state import State, initial_state


def build_graph(router: Callable | None = None, llm: Callable | None = None):
    """Nodes route themselves with Command(goto=...). InMemorySaver only: nothing is written to disk."""
    graph = StateGraph(State)
    for name, node in make_nodes(router, llm).items():
        graph.add_node(name, node)
    graph.add_edge(START, "start")
    return graph.compile(checkpointer=InMemorySaver())


class Session:
    """One conversation. start() and send() return what to show next:
    {"messages", "buttons", "expects", "step", "status", "done", "playbook_id", "tools_called"}.
    send() takes "btn:<id>" for a button tap or plain text for typing.
    """

    def __init__(self, graph, lang: str = "en"):
        self.graph = graph
        self.lang = lang
        self.config = {"configurable": {"thread_id": uuid.uuid4().hex}}

    def start(self) -> dict:
        return self._run(initial_state(self.lang))

    def send(self, value: str) -> dict:
        return self._run(Command(resume=value))

    # shortcut: a thread lives until close(); Phase 7 must also drop sessions idle for 30 minutes.
    def close(self) -> None:
        """Forget this conversation (call when the chat ends or the tab closes)."""
        self.graph.checkpointer.delete_thread(self.config["configurable"]["thread_id"])

    def _run(self, graph_input) -> dict:
        self.graph.invoke(graph_input, self.config)
        snapshot = self.graph.get_state(self.config)
        values = snapshot.values
        if snapshot.interrupts:
            view = dict(snapshot.interrupts[0].value)
            done = False
        else:  # ended: the last node's messages are still in the outbox
            view = {"messages": values.get("outbox") or [], "buttons": [], "expects": None, "step": None}
            done = True
        view.update(
            status=values.get("status"),
            done=done,
            playbook_id=values.get("playbook_id"),
            tools_called=list(values.get("tools_called") or []),
            lang=values.get("lang"),
        )
        return view
