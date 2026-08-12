"""Testes para o RobotsChecker."""
import pytest

from scraper.fetcher import HttpResponse
from scraper.robots import RobotsChecker
from tests.fakes import ScriptedHttpClient

ROBOTS_TXT_DISALLOW_PRIVATE = "User-agent: *\nDisallow: /private/\n"
ROBOTS_TXT_DISALLOW_ALL = "User-agent: *\nDisallow: /\n"


@pytest.mark.asyncio
async def test_allows_url_not_covered_by_disallow():
    client = ScriptedHttpClient()
    client.program("http://a.com/robots.txt", [HttpResponse(200, ROBOTS_TXT_DISALLOW_PRIVATE)])
    checker = RobotsChecker(client, user_agent="test-bot")

    assert await checker.can_fetch("http://a.com/public/page") is True


@pytest.mark.asyncio
async def test_blocks_disallowed_path():
    client = ScriptedHttpClient()
    client.program("http://a.com/robots.txt", [HttpResponse(200, ROBOTS_TXT_DISALLOW_PRIVATE)])
    checker = RobotsChecker(client, user_agent="test-bot")

    assert await checker.can_fetch("http://a.com/private/secret") is False


@pytest.mark.asyncio
async def test_missing_robots_txt_allows_everything():
    client = ScriptedHttpClient()
    client.program("http://a.com/robots.txt", [HttpResponse(404, "not found")])
    checker = RobotsChecker(client, user_agent="test-bot")

    assert await checker.can_fetch("http://a.com/anything") is True


@pytest.mark.asyncio
async def test_robots_txt_is_fetched_only_once_per_domain():
    client = ScriptedHttpClient()
    client.program("http://a.com/robots.txt", [HttpResponse(200, ROBOTS_TXT_DISALLOW_PRIVATE)])
    checker = RobotsChecker(client, user_agent="test-bot")

    await checker.can_fetch("http://a.com/page1")
    await checker.can_fetch("http://a.com/page2")
    await checker.can_fetch("http://a.com/private/x")

    assert client.call_log.count("http://a.com/robots.txt") == 1


@pytest.mark.asyncio
async def test_network_error_fetching_robots_txt_allows_by_default():
    client = ScriptedHttpClient()
    client.program("http://a.com/robots.txt", [Exception("falha de rede qualquer")])
    checker = RobotsChecker(client, user_agent="test-bot")

    assert await checker.can_fetch("http://a.com/page") is True
