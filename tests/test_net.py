import socket

import httpx
import pytest

from fullride import config, net

LONG = "Useful words about the award. " * 20


@pytest.fixture
def web(monkeypatch):
    """A fake internet: {url: (status, headers, body)}. Host names ending in .internal resolve to a private address."""
    pages, seen = {}, []

    def answer(request):
        host = request.headers["host"]
        url = f"{request.url.scheme}://{host}{request.url.raw_path.decode()}"
        seen.append((url, request.url.host, request.headers["user-agent"]))
        status, headers, body = pages.get(url, (404, {}, "missing"))
        return httpx.Response(status, headers={"content-type": "text/html", **headers}, content=body)

    def resolve(host, port, **_):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5" if host.endswith(".internal") else "93.184.216.34", port))]

    monkeypatch.setattr(net, "_transport", lambda: httpx.MockTransport(answer))
    monkeypatch.setattr(net.socket, "getaddrinfo", resolve)
    monkeypatch.setattr(config, "FETCH_DELAY_S", 0)
    net._sites.clear()
    return pages, seen


def html(body):
    return 200, {}, f"<html><head><title>T</title></head><body>{body}</body></html>"


@pytest.mark.parametrize("address, public", [
    ("93.184.216.34", True), ("10.0.0.1", False), ("127.0.0.1", False), ("169.254.169.254", False), ("192.168.1.1", False),
    ("100.64.0.1", False), ("0.0.0.0", False), ("224.0.0.1", False), ("240.0.0.1", False), ("::1", False), ("fe80::1%eth0", False),
    ("fc00::1", False), ("::ffff:127.0.0.1", False), ("64:ff9b::7f00:1", False), ("2002:7f00:1::", False),
    ("2606:4700::1111", True)])
def test_public_addresses(address, public):
    assert net.is_public(address) is public


def test_connects_to_the_checked_address_with_a_clear_agent(web):
    web[0]["https://a.example/p"] = html(LONG)
    assert net.fetch("https://a.example/p").title == "T"
    assert all(ip == "93.184.216.34" and "Fullride" in agent for _, ip, agent in web[1])


def test_private_address_and_redirect_to_it_are_refused(web):
    web[0]["https://a.example/jump"] = (302, {"location": "http://router.internal/admin"}, "")
    web[0]["http://router.internal/admin"] = html(LONG)
    for url in ("http://router.internal/admin", "https://a.example/jump"):
        with pytest.raises(net.FetchError, match="private"):
            net.fetch(url)
    assert not [url for url, _, _ in web[1] if "internal" in url]


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://a.example/x", "http://user:pw@a.example/", "http://a.example:8080/",
                                 "javascript:alert(1)", "http://"])
def test_odd_addresses_are_refused(web, url):
    with pytest.raises(net.FetchError):
        net.fetch(url)
    assert not web[1]


def test_robots_and_limits(web, monkeypatch):
    web[0]["https://a.example/robots.txt"] = (200, {}, "User-agent: *\nDisallow: /private\nAllow: /private/open$\nDisallow: /*?sort=")
    web[0]["https://a.example/private/open"] = html(LONG)
    net.fetch("https://a.example/private/open")
    for path in ("/private/x", "/list?sort=1"):
        with pytest.raises(net.FetchError, match="asks automated readers"):
            net.fetch("https://a.example" + path)
    monkeypatch.setattr(config, "FETCH_MAX_BYTES", 1000)
    web[0]["https://a.example/big"] = html("x" * 5000)
    with pytest.raises(net.FetchError, match="larger"):
        net.fetch("https://a.example/big")


@pytest.mark.parametrize("answer, message", [
    ((403, {}, ""), "refused"), ((404, {}, ""), "no longer exists"), ((500, {}, ""), "error"),
    (html("Loading"), "almost no readable text"), (html("<h1>Page not found</h1>" + LONG), "no longer exists")])
def test_unreadable_pages_say_why(web, answer, message):
    web[0]["https://a.example/p"] = answer
    with pytest.raises(net.FetchError, match=message):
        net.fetch("https://a.example/p")


def test_text_keeps_split_words_and_drops_menus(web):
    web[0]["https://a.example/p"] = html(f"<nav>Menu</nav><p>Closes 15<sup>th</sup> May</p><table><tr><td>A</td><td>B</td></table>"
                                         f"<script>bad()</script>{LONG}")
    text = net.fetch("https://a.example/p").text
    assert "Closes 15th May" in text and "A | B" in text and "Menu" not in text and "bad()" not in text


def test_best_link_looks_for_topics_not_yet_covered():
    def page(url, title, *links):
        return net.Page(url, title, "", [net.Link("https://a.example" + path, text) for path, text in links])
    first = page("https://a.example/award", "Award", ("/award/eligibility", "Who can apply"), ("/news/1", "Scholarship news"),
                 ("/other", "Other"), ("/award/phd", "PhD funding"))
    tried = {net.same_page(first.url)}
    link = net.best_link([first], tried)
    assert link.url.endswith("/eligibility")
    second = page(link.url, "Who can apply", ("/award/benefits", "What it covers"), ("/award/eligibility-2", "Eligibility"))
    assert net.best_link([first, second], tried | {net.same_page(link.url)}).url.endswith("/benefits")


def test_best_link_prefers_the_money_page_over_a_page_that_only_names_the_programme():
    links = [("/the-award-experience", "The Award experience", False), ("/webinar-scholarships", "Webinar: scholarships", False),
             ("/admission", "Admission", True), ("/fees", "Scholarships and fees", True)]
    home = net.Page("https://award.example/", "Award", "", [net.Link("https://award.example" + p, t, "", m) for p, t, m in links])
    assert net.best_link([home], {net.same_page(home.url)}, frozenset({"award"})).url.endswith("/fees")


def test_course_content_never_takes_the_place_of_money():
    links = [("/network", "Discover our network", False), ("/curriculum", "Curriculum and course content", False), ("/fees", "Tuition fees", True)]
    home = net.Page("https://x.example/", "Home", "", [net.Link("https://x.example" + p, t, "", m) for p, t, m in links])
    tried = {net.same_page(home.url)}
    assert net.best_link([home], tried).url.endswith("/fees")
    assert net.best_link([home], tried | {net.same_page("https://x.example/fees")}) is None
    assert net.best_link([home], tried, wanted=net.CONTENT).url.endswith("/curriculum")


def test_a_page_that_only_names_the_scholarship_does_not_count_as_money():
    links = [net.Link("https://x.example/fees", "Fees and scholarships", "", True), net.Link("https://x.example/faq", "FAQ", "", False)]
    home = net.Page("https://x.example/", "Home", "", links)
    who = net.Page("https://x.example/who-can-apply", "Who can apply for the X scholarship", "", [])
    assert net.best_link([home, who], {net.same_page(home.url), net.same_page(who.url)}).url.endswith("/fees")


def test_catalogue_is_followed_until_a_page_repeats(web):
    def listing(names, *numbers):
        items = "".join(f"<li><a href='https://{n}.example/'>Programme {n}</a> short text</li>" for n in names)
        return html(LONG + "<a href='/about'>About us</a>" + items + "".join(f"<a href='?page={n}'>{n}</a>" for n in numbers))
    web[0]["https://c.example/list"] = listing("ab", 0, 1)
    web[0]["https://c.example/list?page=0"] = listing("ab", 0, 1)
    web[0]["https://c.example/list?page=1"] = listing("cd", 0, 1, 2)
    web[0]["https://c.example/list?page=2"] = listing("e", 3)
    web[0]["https://c.example/list?page=3"] = listing("e", 4)
    entries, pages, reason = net.read_catalogue("https://c.example/list", 40)
    assert [e.text for e in entries] == [f"Programme {n}" for n in "abcde"] and pages == 3 and "repeated" in reason
    assert net.read_catalogue("https://c.example/list", 2)[1:] == (2, "stopped at the cap of 2 pages")
