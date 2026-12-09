import asyncio
from base64 import b64decode

import httpx2

from buymeapy import Credentials
from buymeapy.aio import Client


def test_concurrent_requests_keep_upstream_credentials_separate():
    async def run():
        both_requests_started = asyncio.Event()
        usernames = set()

        async def respond(request):
            auth = request.headers["authorization"].split()[1]
            username = b64decode(auth).decode().split(":", 1)[0]
            assert request.url.host == "api.buymeapie.com"
            assert request.url.path == "/lists"
            assert "cookie" not in request.headers
            usernames.add(username)
            if len(usernames) == 2:
                both_requests_started.set()
            await both_requests_started.wait()
            return httpx2.Response(
                200,
                json=[{"id": 1, "name": username}],
                headers={"set-cookie": f"session={username}; Path=/"},
            )

        upstream = Client(httpx2.MockTransport(respond))
        alice, bob = await asyncio.wait_for(
            asyncio.gather(
                upstream.lists(Credentials("alice", "0159")),
                upstream.lists(Credentials("bob", "0159")),
            ),
            timeout=5,
        )
        assert alice[0].name == "alice"
        assert bob[0].name == "bob"

    asyncio.run(run())
