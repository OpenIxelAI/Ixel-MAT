"""The app's finishing touches in a real browser: the window's title, a verdict cut off partway, removing and
copying a conversation, ways to start, the keys that move between views, and Settings' list of sections.

Skipped when Playwright (and its Chromium) isn't installed.
"""
import json

import pytest

pytest.importorskip("playwright.sync_api")

from test_gui_browser import (LAST, browser, gui_url, open_app, open_settings, settings_gui,  # noqa: E402, F401
                              wait_until)


def ask(page, question, mode="quick"):
    page.click(f'.modes button[data-mode="{mode}"]')
    page.fill("#question", question)
    page.click("#ask")
    page.wait_for_selector(f"{LAST} .verdict", timeout=30_000)
    page.wait_for_selector("#ask:not([hidden])")


def open_page(browser, url, width=1280, height=860, **options):  # noqa: F811
    page = browser.new_page(viewport={"width": width, "height": height}, **options)
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    open_app(page, url)
    return page


def test_the_window_title_is_the_view_on_screen(gui_url, browser):  # noqa: F811
    page = open_page(browser, gui_url)
    assert page.title() == "Ixel"
    ask(page, "What is 17 × 23?")
    assert page.title() == "What is 17 × 23? · Ixel"
    page.click(".rail-item[data-view=health]")
    wait_until(page, "document.title === 'Health · Ixel'")
    # A reload on Health brings the conversation back out of sight: the title stays Health's
    page.reload()
    page.wait_for_selector(".convos .convo", state="attached")
    assert page.title() == "Health · Ixel"
    page.click(".rail-item[data-view=ask]")
    wait_until(page, "document.title === 'What is 17 × 23? · Ixel'")
    assert not page.errors, page.errors


@pytest.mark.parametrize("ending", [
    {"kind": "error", "data": {"message": "The moderator stopped answering."}}, None], ids=["error", "cut-off"])
def test_a_verdict_cut_off_partway_stops_saying_its_being_written(gui_url, browser, ending):  # noqa: F811
    page = open_page(browser, gui_url)
    events = [{"kind": "start", "data": {"rounds": ["answer", "verdict"], "mode": "quick"}},
              {"kind": "verdict_text", "data": {"text": "The answer is "}},
              {"kind": "verdict_text", "data": {"text": "**391**"}}] + ([ending] if ending else [])
    page.route("**/api/review", lambda route: route.fulfill(
        content_type="application/x-ndjson", body="".join(json.dumps(e) + "\n" for e in events)))
    page.fill("#question", "What is 17 × 23?")
    page.click("#ask")
    page.wait_for_selector(f"{LAST} .notice.error")
    page.wait_for_selector("#ask:not([hidden])")
    draft = page.locator(f"{LAST} .draft")
    assert "The answer is 391" in draft.inner_text() and "not finished" in draft.inner_text()
    assert draft.locator(".spin").count() == 0 and draft.locator(".streaming").count() == 0
    assert page.input_value("#question") == "What is 17 × 23?"  # to ask again
    assert not page.errors, page.errors


def test_removing_a_conversation_and_undoing_it(gui_url, browser):  # noqa: F811
    page = open_page(browser, gui_url)
    ask(page, "The first question")
    page.click("#new-question")
    ask(page, "The second question")
    names = page.locator(".convos .title")
    assert names.all_inner_texts() == ["The second question", "The first question"]

    def remove(name):
        row = page.locator(".convos li", has_text=name)
        row.hover()
        row.get_by_role("button", name=f"Remove {name}").click()

    # The one on screen goes, and the page is a new conversation; Undo brings it back as it was
    remove("The second question")
    assert names.all_inner_texts() == ["The first question"] and page.is_visible("#empty")
    page.locator(".toast").get_by_role("button", name="Undo").click()
    assert names.all_inner_texts() == ["The second question", "The first question"]
    assert page.is_visible(f"{LAST} .verdict") and page.is_hidden("#empty")
    assert page.locator(".toast").count() == 0

    # Another one goes without taking you away from this one, and a reload doesn't bring it back
    remove("The first question")
    assert page.inner_text("#convo-title") == "The second question"
    page.wait_for_timeout(300)  # the save after it
    page.reload()
    page.wait_for_selector(".convos .convo")
    assert names.all_inner_texts() == ["The second question"]
    assert not page.errors, page.errors


def test_a_conversation_being_answered_cant_be_removed(gui_url, browser):  # noqa: F811
    page = open_page(browser, gui_url)
    page.click('.modes button[data-mode="quick"]')
    page.fill("#question", "take your time: what is 17 × 23?")
    page.click("#ask")
    page.wait_for_selector(".convos .spin")
    assert page.locator(".convo-remove").count() == 0
    page.wait_for_selector(f"{LAST} .verdict", timeout=30_000)
    page.wait_for_selector(".convo-remove", state="attached")
    assert not page.errors, page.errors


def test_copying_the_conversation_as_markdown(gui_url, browser):  # noqa: F811
    page = open_page(browser, gui_url)
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    assert page.is_hidden("#convo-copy")
    ask(page, "What is 17 × 23?")
    ask(page, "And again?")
    page.click("#convo-copy button")
    page.wait_for_selector("#convo-copy .copied")
    text = page.evaluate("navigator.clipboard.readText()").replace("\r\n", "\n")
    assert text.startswith("## What is 17 × 23?\n\n17 × 23 = 391\n\n**Corrections**\n\n- One answer said 381.\n\n")
    assert "\n\n---\n\n## And again?\n\n" in text and "_Quick, high confidence, written by " in text
    page.click("#new-question")
    assert page.is_hidden("#convo-copy")
    assert not page.errors, page.errors


def test_ways_to_start_fill_the_box_and_send_nothing(gui_url, browser):  # noqa: F811
    page = open_page(browser, gui_url)
    sent = []
    page.on("request", lambda r: sent.append(r.url) if r.url.endswith("/api/review") else None)
    page.click(".starter:has-text('Weigh a decision')")
    assert page.input_value("#question").startswith("Help me decide")
    assert page.evaluate("document.activeElement.id") == "question"
    assert page.is_hidden(".starter >> nth=0")  # there's something in the box now
    page.fill("#question", "")
    page.click(".starter:has-text('Review some code')")
    assert page.is_visible("#attach") and page.evaluate("document.activeElement.id") == "material"
    assert not sent and not page.errors, page.errors


def test_keys_move_between_views(gui_url, browser):  # noqa: F811
    page = open_page(browser, gui_url)
    mac = page.evaluate("/Mac/.test(navigator.platform)")
    held = "Control" if mac else "Alt"
    page.focus("#question")
    page.keyboard.press(f"{held}+Digit6")
    page.wait_for_selector("#view-settings:not([hidden])")
    assert page.evaluate("document.activeElement.id") == "settings-title"
    page.keyboard.press("5")  # alone it's only a character
    assert page.is_visible("#view-settings")
    page.keyboard.press(f"{held}+Digit1")
    page.wait_for_selector("#view-ask:not([hidden])")
    assert page.input_value("#question") == ""
    assert not page.errors, page.errors


def test_newest_shows_only_well_up_a_conversation_and_goes_to_its_end(gui_url, browser):  # noqa: F811
    page = open_page(browser, gui_url, height=600, reduced_motion="reduce")
    assert page.is_hidden("#jump")
    ask(page, "What is 17 × 23?", "review")
    ask(page, "And again?", "review")
    page.evaluate("document.querySelector('#scroller').scrollTop = 0")
    page.wait_for_selector("#jump:not([hidden])")
    page.click("#jump")
    page.wait_for_selector("#jump", state="hidden")
    assert page.evaluate("(s => s.scrollHeight - s.scrollTop - s.clientHeight)(document.querySelector('#scroller'))") < 2
    page.click("#new-question")
    assert page.is_hidden("#jump")
    assert not page.errors, page.errors


@pytest.mark.parametrize("width", [1280, 390])
def test_settings_lists_its_sections_and_goes_to_them(settings_gui, browser, width):  # noqa: F811
    url, _ = settings_gui
    page, errors, violations = open_settings(browser, url, viewport={"width": width, "height": 800})
    nav = page.locator("#settings-nav button")
    # Each section on the page, in its order (the headings are drawn in capitals)
    assert nav.all_text_contents() == page.locator("#view-settings .set-group h2").all_text_contents()
    marked = page.locator("#settings-nav [aria-current]")
    assert marked.all_text_contents() == ["Appearance"]
    for name in ("Saver", "What Ixel keeps"):  # the last is too near the end to reach the top
        nav.get_by_text(name, exact=True).click()
        assert marked.all_text_contents() == [name]
        heading = page.locator("#view-settings .set-group h2", has_text=name)
        assert heading.evaluate("h => h === document.activeElement")
        box, bar = heading.bounding_box(), page.locator("#settings-nav").bounding_box()
        assert box["y"] >= (bar["y"] + bar["height"] if width < 960 else 52) and box["y"] < 800  # not under the list
    page.evaluate("document.querySelector('#view-settings .scroller').dispatchEvent(new WheelEvent('wheel'))")
    page.evaluate("document.querySelector('#view-settings .scroller').scrollTop = 0")
    wait_until(page, "document.querySelector('#settings-nav [aria-current]').textContent === 'Appearance'")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors and not violations, (errors, violations)


def test_the_hint_under_the_box_is_centred_in_a_wide_window(gui_url, browser):  # noqa: F811
    page = open_page(browser, gui_url, width=1920, height=1000)
    hint, box = (page.locator(s).bounding_box() for s in ("#mode-hint", ".composer"))
    assert abs((hint["x"] + hint["width"] / 2) - (box["x"] + box["width"] / 2)) < 2
