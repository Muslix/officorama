"""Weniger Bilder je Sekunde dürfen den Tests nichts vormachen (`calm_frames.js`)."""

import pytest
from playwright.sync_api import Page

MOVING = """<button style="position: absolute; left: 0">Los</button><script>
  const button = document.querySelector("button");
  let frames = 0;
  button.addEventListener("click", () => { window.clicked = frames; });
  requestAnimationFrame(function step() {
    frames += 1;
    button.style.left = `${Math.min(frames, 20) * 5}px`;
    requestAnimationFrame(step);
  });
</script>"""


def shown(page: Page) -> None:
    page.route("**/bewegt", lambda route: route.fulfill(body=MOVING, content_type="text/html"))
    page.goto("http://bewegt.test/bewegt")


def test_a_click_waits_until_the_element_stands_still(page: Page) -> None:
    shown(page)
    page.get_by_role("button").click()
    assert page.evaluate("window.clicked") >= 20


def frames_in_a_second(page: Page) -> int:
    return page.evaluate("""() => new Promise((done) => {
        const until = performance.now() + 1000;
        let count = 0;
        requestAnimationFrame(function step() {
            if (performance.now() >= until) return done(count);
            count += 1;
            requestAnimationFrame(step);
        });
    })""")


def test_the_page_draws_twenty_frames_a_second(page: Page) -> None:
    shown(page)
    assert frames_in_a_second(page) <= 25


@pytest.mark.alle_bilder
def test_who_measures_frames_gets_them_all(page: Page) -> None:
    shown(page)
    assert frames_in_a_second(page) > 25
