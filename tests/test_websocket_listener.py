"""A reply to a plain send() reaches the listener: its task is kept while it runs, and ends with the connection."""
import asyncio
import json

from ixel_mat.agents.base import AgentConfig
from ixel_mat.agents.websocket import WebSocketAgent


class OneFinalReply:
    """A gateway's connection that says one run finished, then stays quiet."""

    def __init__(self):
        self.frames = [json.dumps({"type": "event", "event": "chat", "payload": {"state": "final", "runId": "r1"}})]

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self.frames:
            return self.frames.pop()
        await asyncio.Event().wait()

    async def close(self):
        pass


def listening(fetch):
    agent = WebSocketAgent(AgentConfig(name="gw", label="Gateway", type="websocket", url="ws://127.0.0.1:1"))
    heard = []

    async def hear(text):
        heard.append(text)

    agent._ws, agent._connected, agent._listen_callback, agent._fetch_reply = OneFinalReply(), True, hear, fetch
    agent._reader_task = asyncio.create_task(agent._reader_loop())
    return agent, heard


def test_the_reply_is_forwarded_and_its_task_let_go():
    async def scenario():
        async def fetch(session_key=""):
            await asyncio.sleep(0.01)
            return "hello"

        agent, heard = listening(fetch)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert len(agent._forwards) == 1  # held while it runs
        await asyncio.gather(*agent._forwards)
        await asyncio.sleep(0)
        assert heard == ["hello"] and not agent._forwards
        await agent.disconnect()

    asyncio.run(scenario())


def test_disconnecting_ends_a_forward_under_way():
    async def scenario():
        async def fetch(session_key=""):
            await asyncio.Event().wait()

        agent, heard = listening(fetch)
        await asyncio.sleep(0.01)
        (task,) = agent._forwards
        await agent.disconnect()
        await asyncio.wait([task], timeout=2)
        assert task.cancelled() and not heard

    asyncio.run(scenario())
