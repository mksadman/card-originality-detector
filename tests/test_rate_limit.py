"""How often one address may call the service."""

from fastapi.testclient import TestClient
from httpx2 import Response

from conftest import Service
from synthetic import photos


class Clock:
    now = 600.0

    def __call__(self) -> float:
        return self.now


def ask(client: TestClient) -> Response:
    return client.post("/v1/verifications")  # refused with 422, but counted


def assert_limited(response: Response) -> None:
    assert response.status_code == 429
    assert response.json() == {"detail": "RATE_LIMITED"}
    assert 0 < int(response.headers["retry-after"]) <= 60


def test_photo_uploads_are_limited(service: Service) -> None:
    with service.start(per_ip=2, clock=Clock()) as client:
        statuses = [client.post("/v1/verifications", files=photos()).status_code for _ in range(2)]
        assert statuses == [200, 200]
        assert_limited(client.post("/v1/verifications", files=photos()))


def test_addresses_are_counted_apart(service: Service) -> None:
    with service.start(per_ip=1, clock=Clock()) as client:
        assert ask(client).status_code == 422
        assert_limited(ask(client))
        elsewhere = TestClient(client.app, client=("192.0.2.2", 50000))
        assert ask(elsewhere).status_code == 422


def test_one_ipv6_network_counts_as_one_address(service: Service) -> None:
    with service.start(per_ip=1, clock=Clock(), ip="2001:db8::1") as client:
        assert ask(client).status_code == 422
        assert_limited(ask(TestClient(client.app, client=("2001:db8::ffff:2", 1))))
        assert ask(TestClient(client.app, client=("2001:db8:0:1::1", 1))).status_code == 422


def test_ipv4_addresses_written_as_ipv6_are_counted_apart(service: Service) -> None:
    with service.start(per_ip=1, clock=Clock(), ip="::ffff:192.0.2.1") as client:
        assert ask(client).status_code == 422
        assert_limited(ask(TestClient(client.app, client=("192.0.2.1", 1))))
        elsewhere = TestClient(client.app, client=("::ffff:192.0.2.2", 1))
        assert ask(elsewhere).status_code == 422


def test_the_limit_lifts_after_the_announced_wait(service: Service) -> None:
    clock = Clock()
    with service.start(per_ip=1, clock=clock) as client:
        ask(client)
        clock.now += 20
        limited = ask(client)
        assert_limited(limited)
        clock.now += int(limited.headers["retry-after"])
        assert ask(client).status_code == 422


def test_the_capture_page_is_not_limited(service: Service) -> None:
    with service.start(per_ip=1, clock=Clock()) as client:
        assert [client.get("/").status_code for _ in range(3)] == [200] * 3
