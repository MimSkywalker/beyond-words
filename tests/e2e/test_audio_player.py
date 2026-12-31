"""The player of the podcast (static/js/audio-player.js), with a silent file from "another site"."""

import re
from datetime import UTC, datetime, timedelta
from io import BytesIO

import pytest
from django.utils import translation
from PIL import Image
from playwright.sync_api import expect

from core.formatting import format_digits
from core.models import SiteSettings
from school.silent_mp3 import silent_mp3
from school.tests.factories import EpisodeFactory
from tests.utils import fa

pytestmark = pytest.mark.e2e

SOUND = silent_mp3(100)
AUDIO = "https://audio.example.com/*.mp3"
DIAGRAM = "```mermaid\nflowchart LR\nA --> B\n```"


@pytest.fixture
def site(page, live_server):
    """Another site with the audio. With the mode "hold" it does not answer yet."""
    SiteSettings(show_school=True).save()

    class Site:
        sound = SOUND
        mode = "play"
        requests = 0
        held = None

        def answer(self, route):
            self.requests += 1
            if self.mode == "hold":
                self.held = route
                return
            if self.mode == "fail":
                route.fulfill(status=404)
                return
            first = int(re.match(r"bytes=(\d+)", route.request.headers.get("range", "bytes=0"))[1])
            route.fulfill(
                status=206,
                body=self.sound[first:],
                headers={
                    "Content-Type": "audio/mpeg",
                    "Accept-Ranges": "bytes",
                    "Content-Range": f"bytes {first}-{len(self.sound) - 1}/{len(self.sound)}",
                },
            )

        def open(self, path):
            page.goto(f"{live_server.url}{path}", wait_until="networkidle")

    other = Site()
    page.route(AUDIO, other.answer)
    return other


@pytest.fixture
def episode(db):
    # The database says 24:10, and the file is 1:40 long.
    return EpisodeFactory(
        slug="one",
        title_fa="یک",
        title_en="One",
        show_in_english=True,
        body_md_en="Text",
        duration=timedelta(minutes=24, seconds=10),
    )


def make_rows(count):
    first = datetime(2026, 1, 1, tzinfo=UTC)
    for day in range(count):
        EpisodeFactory(title_fa=f"قسمت {day}", published_at=first + timedelta(days=day))


def expect_state(player, state):
    expect(player).to_have_attribute("data-state", state)


def time_of(page):
    return page.locator("audio").first.evaluate("(audio) => audio.currentTime")


def colors_of_wave(page):
    """The orange and the gray columns of the wave, and the middle of the handle, in pixels."""
    page.mouse.move(0, 0)
    box = page.locator(".wave-bars").bounding_box()
    # The handle goes half of its width over the end.
    clip = {**box, "x": box["x"] - 9, "width": box["width"] + 18}
    image = Image.open(BytesIO(page.screenshot(clip=clip))).convert("RGB")

    # The soft edge of the handle is almost as gray as a bar, so the colors are compared closely.
    def columns(color, rows):
        def is_near(pixel):
            return all(abs(a - b) < 6 for a, b in zip(pixel, color, strict=True))

        found = [
            x for x in range(image.width) if any(is_near(image.getpixel((x, y))) for y in rows)
        ]
        return [x - 9 for x in found]

    everywhere = range(image.height)
    dark = columns((0x44, 0x44, 0x41), [image.height // 2])
    handle = (dark[0] + dark[-1] + 1) / 2 if dark else None
    orange, gray = (0xF0, 0x80, 0x3C), (0xBE, 0xC5, 0xCA)
    return columns(orange, everywhere), columns(gray, everywhere), handle


def colors_when_handle_is_drawn(page):
    """Look again for a short time: on a busy computer a picture can be older than the page."""
    for _ in range(50):
        colors = colors_of_wave(page)
        if colors[2] is not None:
            break
        page.wait_for_timeout(100)
    return colors


def assert_wave_is_at_the_end(page):
    orange, gray, handle = colors_when_handle_is_drawn(page)
    assert gray == []
    width = page.locator(".wave-bars").bounding_box()["width"]
    assert handle == pytest.approx(width, abs=1)
    # After the last bar there is only the space between two bars.
    assert width - orange[-1] < 7


def test_play_pause_and_the_real_duration(page, site, episode):
    site.open("/fa/school/podcast/one/")
    player = page.locator("[data-player]")
    expect(player.locator("audio")).to_be_hidden()
    expect(player.locator("[data-elapsed]")).to_have_text("۰۰:۰۰")
    expect(player.locator("[data-total]")).to_have_text("۲۴:۱۰")
    assert site.requests == 0
    player.get_by_role("button", name=fa("Play"), exact=True).click()
    expect_state(player, "playing")
    # The file knows better than the database.
    expect(player.locator("[data-total]")).to_have_text("۰۱:۴۰")
    slider = player.get_by_role("slider", name=fa("Position in the episode"))
    assert 99 < float(slider.get_attribute("max")) < 101
    expect(player.locator("[data-elapsed]")).to_have_text("۰۰:۰۱")
    player.get_by_role("button", name=fa("Pause"), exact=True).click()
    expect_state(player, "paused")


def test_keyboard_moves_the_place_and_every_part_has_a_name(page, site, episode):
    site.open("/en/school/podcast/one/")
    player = page.get_by_role("group", name="Player: One")
    names = ["Playback speed: 1", "Volume", "Back 15 seconds", "Play", "Forward 30 seconds"]
    slider = player.get_by_role("slider", name="Position in the episode")
    slider.focus()
    for name in names:
        page.keyboard.press("Tab")
        role = "slider" if name == "Volume" else "button"
        expect(player.get_by_role(role, name=name, exact=True)).to_be_focused()
    page.keyboard.press("Tab")
    expect(player.get_by_role("link", name="Download the episode")).to_be_focused()

    # Before the file is open: the place is kept for the start.
    slider.focus()
    page.keyboard.press("ArrowRight")
    expect(slider).to_have_attribute("aria-valuetext", "00:05 of 24:10")
    player.get_by_role("button", name="Forward 30 seconds").press("Enter")
    expect(slider).to_have_attribute("aria-valuetext", "00:35 of 24:10")
    assert site.requests == 0
    player.get_by_role("button", name="Play", exact=True).press("Space")
    expect_state(player, "playing")
    assert time_of(page) >= 35
    player.get_by_role("button", name="Back 15 seconds").press("Enter")
    page.wait_for_function("document.querySelector('audio').currentTime < 30")
    slider.press("End")
    expect_state(player, "paused")
    player.get_by_role("button", name="Play", exact=True).press("Enter")
    expect_state(player, "playing")
    assert time_of(page) < 10


def test_mouse_on_the_wave_goes_from_left_to_right_in_persian(page, site, episode):
    site.open("/fa/school/podcast/one/")
    slider = page.locator("[data-position]")
    box = slider.bounding_box()
    slider.click(position={"x": box["width"] * 0.25, "y": box["height"] / 2})
    assert 300 < time_of(page) < 420
    left, right = page.locator("[data-elapsed]"), page.locator("[data-total]")
    assert left.bounding_box()["x"] < right.bounding_box()["x"]


@pytest.mark.parametrize("path", ["podcast/", "podcast/one/"])
@pytest.mark.parametrize("screen", [390, 1440])
def test_orange_part_of_the_wave_ends_at_the_handle(page, site, episode, path, screen):
    page.set_viewport_size({"width": screen, "height": 900})
    site.open(f"/fa/school/{path}")
    slider = page.locator("[data-position]")
    slider.scroll_into_view_if_needed()
    width = page.locator(".wave-bars").bounding_box()["width"]

    def move(seconds):
        slider.fill(seconds)
        # The ring of the focus is not a part of the wave.
        slider.blur()

    move("725")
    orange, gray, handle = colors_when_handle_is_drawn(page)
    assert handle == pytest.approx(width / 2, abs=1)
    assert orange[-1] <= handle <= gray[0] + 1
    # Bars that are lower than the handle are hidden behind it.
    assert gray[0] - orange[-1] < 20

    move("1450")
    assert_wave_is_at_the_end(page)

    # Without the focus of the keyboard, the handle is hidden at the start.
    move("0")
    orange, gray, handle = colors_of_wave(page)
    assert orange == []
    assert gray[0] < 3
    slider.press("Home")
    assert colors_of_wave(page)[2] == pytest.approx(0, abs=1)


@pytest.mark.parametrize("path", ["podcast/", "podcast/one/"])
@pytest.mark.parametrize("screen", [390, 1440])
def test_playing_to_the_real_end_fills_the_wave(page, site, episode, path, screen):
    # Not a whole number of seconds, like every real file.
    site.sound = silent_mp3(245.7)
    page.set_viewport_size({"width": screen, "height": 900})
    site.open(f"/fa/school/{path}")
    player = page.locator("[data-player]").first
    elapsed = player.locator("[data-elapsed], [data-time]")
    player.locator("[data-toggle]").click()
    expect_state(player, "playing")
    page.locator("audio").first.evaluate("(audio) => (audio.currentTime = audio.duration - 1.5)")
    expect(elapsed).to_have_text("۰۴:۰۴")
    expect_state(player, "paused")
    assert page.locator("audio").first.evaluate("(audio) => audio.ended")
    expect(elapsed).to_have_text("۰۴:۰۶")
    if path == "podcast/one/":
        expect(player.locator("[data-total]")).to_have_text("۰۴:۰۶")
    assert_wave_is_at_the_end(page)

    player.locator("[data-toggle]").click()
    expect_state(player, "playing")
    expect(elapsed).to_have_text("۰۰:۰۱")
    assert time_of(page) < 5


def test_play_after_the_end_was_chosen_starts_from_zero(page, site, episode):
    site.open("/fa/school/podcast/one/")
    page.locator("[data-position]").press("End")
    expect(page.locator("[data-elapsed]")).to_have_text("۲۴:۱۰")
    page.locator("[data-toggle]").click()
    expect_state(page.locator("[data-player]"), "playing")
    expect(page.locator("[data-elapsed]")).to_have_text("۰۰:۰۱")


def test_speed_and_volume(page, site, episode):
    site.open("/fa/school/podcast/one/")
    speed = page.locator("[data-speed]")
    for text, rate in [("۱٫۲۵", 1.25), ("۱٫۵", 1.5), ("۲", 2), ("۱", 1)]:
        speed.click()
        expect(speed).to_have_text(f"{text}×")
        expect(speed).to_have_attribute("aria-label", f"{fa('Playback speed')}: {text}")
        assert page.locator("audio").evaluate("(audio) => audio.playbackRate") == rate
    page.locator("[data-volume]").press("Home")
    assert page.locator("audio").evaluate("(audio) => audio.volume") == 0


def test_slow_file_is_not_an_error(page, site, episode):
    page.clock.install()
    site.mode = "hold"
    site.open("/fa/school/podcast/one/")
    player, link = page.locator("[data-player]"), page.locator("[data-file-link]")
    status = player.get_by_role("status")
    player.locator("[data-toggle]").click()
    expect_state(player, "loading")
    page.clock.run_for(1000)
    expect(status).to_have_text(fa("Loading…"))
    page.clock.run_for(18_000)
    expect(link).to_be_hidden()
    page.clock.run_for(2000)
    expect(link).to_be_visible()
    expect(link).to_have_attribute("href", episode.audio_url)
    text_box, link_box = status.bounding_box(), link.bounding_box()
    assert link_box["y"] >= text_box["y"] + text_box["height"]
    # Much later it still loads.
    page.clock.run_for(300_000)
    expect_state(player, "loading")
    expect(status).to_have_text(fa("Loading…"))


def test_text_and_link_go_when_the_sound_starts(page, site, episode):
    page.clock.install()
    site.mode = "hold"
    site.open("/fa/school/podcast/one/")
    player = page.locator("[data-player]")
    player.locator("[data-toggle]").click()
    page.clock.run_for(21_000)
    expect(page.locator("[data-file-link]")).to_be_visible()
    site.mode = "play"
    site.answer(site.held)
    expect_state(player, "playing")
    expect(page.locator("[data-file-link]")).to_be_hidden()
    expect(player.get_by_role("status")).to_have_text("")


def test_error_has_a_link_and_the_button_tries_again_from_the_same_place(page, site, episode):
    site.mode = "fail"
    site.open("/fa/school/podcast/one/")
    player = page.locator("[data-player]")
    player.locator("[data-skip='30']").click()
    player.locator("[data-toggle]").click()
    expect_state(player, "error")
    message = fa("The audio could not be loaded. Please try again.")
    expect(player.get_by_role("status")).to_have_text(message)
    link = page.locator("[data-file-link]")
    expect(link).to_be_visible()
    expect(link).to_have_attribute("rel", "noopener")
    site.mode = "play"
    player.get_by_role("button", name=fa("Play"), exact=True).click()
    expect_state(player, "playing")
    expect(link).to_be_hidden()
    assert time_of(page) >= 30


def test_only_one_episode_plays_and_an_error_stays_in_its_row(page, site):
    make_rows(3)
    site.open("/fa/school/podcast/")
    players = page.locator("[data-player]")
    latest, second = players.nth(0), players.nth(1)
    latest.get_by_role("button", name="پخش قسمت 2").click()
    expect_state(latest, "playing")
    second.get_by_role("button", name="پخش قسمت 1").click()
    expect_state(second, "playing")
    expect_state(latest, "paused")
    site.mode = "fail"
    page.locator("[data-episodes] [data-player]").nth(1).locator("[data-toggle]").click()
    expect_state(players.nth(2), "error")
    expect(players.nth(2).locator("[data-file-link]")).to_be_visible()
    expect(players.nth(1).locator("[data-file-link]")).to_be_hidden()


@pytest.mark.parametrize("language", ["fa", "en"])
@pytest.mark.parametrize("screen", [390, 1440])
def test_newest_episode_shows_the_elapsed_time_after_the_start(
    page, site, episode, language, screen
):
    def digits(text):
        with translation.override(language):
            return format_digits(text)

    page.set_viewport_size({"width": screen, "height": 900})
    site.open(f"/{language}/school/podcast/")
    player = page.locator("[data-latest] [data-player]")
    time, button = player.locator("[data-time]"), player.locator("[data-toggle]")

    def place_of_wave():
        # From the edge of the card, because a click can scroll the page.
        card, wave = player.bounding_box(), player.locator(".wave").bounding_box()
        return wave["x"] - card["x"], wave["y"] - card["y"], wave["width"]

    place = place_of_wave()
    expect(time).to_have_text(digits("24:10"))
    button.click()
    # Any second after the start: a busy computer can miss the first one.
    later = "|".join(digits(f"00:{second:02}") for second in range(1, 20))
    expect(time).to_have_text(re.compile(f"^({later})$"))
    assert place_of_wave() == pytest.approx(place, abs=0.1)
    button.click()
    expect_state(player, "paused")
    # A pause does not bring the whole time back.
    player.locator("[data-position]").press("ArrowRight")
    expect(time).to_have_text(re.compile(digits("00:0") + digits("[67]")))
    assert place_of_wave() == pytest.approx(place, abs=0.1)
    # An episode of more than an hour has room too.
    time.evaluate("(item, text) => (item.textContent = text)", digits("1:09:09"))
    assert time.evaluate("(item) => item.scrollWidth <= item.clientWidth")
    assert place_of_wave() == pytest.approx(place, abs=0.1)


def test_another_page_of_the_list_stops_the_sound_and_its_buttons_work(page, site):
    make_rows(23)
    site.open("/fa/school/podcast/")
    row = page.locator("[data-episodes] [data-player]").first
    row.locator("[data-toggle]").click()
    expect_state(row, "playing")
    page.evaluate("window.oldAudio = document.querySelector('[data-episodes] audio')")
    page.locator("[data-live-links] [rel=next]").click()
    expect(page.locator("[data-episodes] [data-player]")).to_have_count(2)
    assert page.evaluate("window.oldAudio.paused")
    page.locator("[data-episodes] [data-toggle]").last.click()
    expect_state(page.locator("[data-episodes] [data-player]").last, "playing")


def test_audio_of_another_site_plays_beside_a_diagram(page, site):
    EpisodeFactory(slug="diagram", body_md_fa=DIAGRAM)
    site.open("/fa/school/podcast/diagram/")
    assert page.locator("meta[http-equiv='Content-Security-Policy']").count() == 1
    page.locator("[data-toggle]").click()
    expect_state(page.locator("[data-player]"), "playing")


@pytest.mark.parametrize("path", ["/fa/school/", "/fa/school/podcast/", "/fa/school/podcast/one/"])
def test_without_scripts_the_browser_has_its_own_player(browser, live_server, episode, path):
    SiteSettings(show_school=True).save()
    context = browser.new_context(java_script_enabled=False)
    page = context.new_page()
    page.goto(f"{live_server.url}{path}")
    expect(page.locator("audio[controls]")).to_be_visible()
    expect(page.locator("[data-toggle]")).to_be_hidden()
    expect(page.locator("[data-position], [data-speed]").first).to_be_hidden()
    context.close()


@pytest.mark.parametrize("language", ["fa", "en"])
@pytest.mark.parametrize("screen", [320, 390, 768, 1024, 1440])
def test_nothing_is_cut_off(page, site, episode, assert_no_green, language, screen):
    make_rows(3)
    page.set_viewport_size({"width": screen, "height": 900})
    for path in ["podcast/", "podcast/one/", ""]:
        site.open(f"/{language}/school/{path}")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        # The card hides what does not fit in it.
        cut = page.evaluate(
            """() => [...document.querySelectorAll("[data-player], [data-share-box]")]
                .flatMap((card) => [...card.querySelectorAll("button, a, input, span")])
                .filter((item) => item.checkVisibility() && item.getClientRects().length)
                .filter((item) => {
                    const box = item.getBoundingClientRect();
                    const card = item.closest(".card").getBoundingClientRect();
                    const isInside = box.left >= card.left - 1 && box.right <= card.right + 1;
                    return box.width > 1 && !isInside;
                }).map((item) => item.outerHTML.slice(0, 90))"""
        )
        assert cut == []
    assert_no_green(page)
