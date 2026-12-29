import re

from django.conf import settings
from django.contrib.staticfiles.storage import staticfiles_storage
from django.core.management import call_command

PALETTE = {
    "gray": "#bec5ca",
    "peach": "#f6d9c8",
    "orange": "#f0803c",
    "bg": "#f8f7f4",
    "text": "#444441",
    "card": "#ffffff",
    "border": "#e4e5e2",
}


def read_site_css():
    return (settings.BASE_DIR / "static/css/site.css").read_text(encoding="utf-8")


def expand_hex(color):
    """Turn a short color such as #fff into #ffffff."""
    if len(color) == 4:
        color = "#" + "".join(digit * 2 for digit in color[1:])
    return color.lower()


def test_site_css_defines_only_the_palette_colors():
    colors = dict(re.findall(r"--color-([\w-]+):\s*([^;}]+)", read_site_css()))
    assert {name: expand_hex(value.strip()) for name, value in colors.items()} == PALETTE


def test_site_css_loads_nothing_from_other_sites():
    css = read_site_css()
    urls = [url.strip("\"'") for url in re.findall(r"url\(([^)]+)\)", css)]
    fonts = [url for url in urls if url.startswith(("../fonts/shabnam/", "../fonts/eb-garamond/"))]
    # Two Shabnam files, two files in two parts of EB Garamond, and Shabnam again for code.
    assert len(fonts) == 7
    icons = set(urls) - set(fonts) - {"../images/wave.svg"}
    assert icons
    for icon in icons:
        assert re.fullmatch(r"\.\./vendor/lucide/[a-z-]+\.svg", icon)
        assert (settings.BASE_DIR / "static/css" / icon).is_file()
    assert "@import" not in css


def test_collectstatic_works_with_the_production_storage(settings, tmp_path):
    settings.STATIC_ROOT = tmp_path
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    }
    # Fails if a CSS file points to a font or file that does not exist.
    call_command("collectstatic", interactive=False, verbosity=0)

    assert re.fullmatch(r"static/css/site\.\w+\.css", staticfiles_storage.url("css/site.css")[1:])
    collected_css = next((tmp_path / "css").glob("site.*.css")).read_text(encoding="utf-8")
    assert re.search(r"Shabnam-Regular\.\w{12}\.woff2", collected_css)
    assert re.search(r"EBGaramond\.\w{12}\.woff2", collected_css)
    assert re.search(r"EBGaramond-Italic\.\w{12}\.woff2", collected_css)
    assert (tmp_path / "fonts/shabnam/LICENSE.txt").exists()
    assert (tmp_path / "fonts/eb-garamond/OFL.txt").exists()


def test_only_two_vendor_files_are_over_the_commit_limit():
    vendor = settings.BASE_DIR / "static/vendor"
    large = {
        str(path.relative_to(settings.BASE_DIR))
        for path in vendor.rglob("*")
        if path.is_file() and path.stat().st_size > 500 * 1024
    }
    config = (settings.BASE_DIR / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    exempt = re.compile(re.search(r"exclude: >-\s+(\^static/\S+)", config)[1])
    chunks = "static/vendor/mermaid/chunks/mermaid.esm.min"
    assert large == {f"{chunks}/chunk-MWUZ53VY.mjs", f"{chunks}/elk-QQWTBHY4.mjs"}
    assert all(exempt.match(path) for path in large)
    assert not exempt.match(f"{chunks}/other.mjs")
    assert not exempt.match("core/elk-QQWTBHY4.mjs")


def test_katex_css_uses_only_its_own_woff2_fonts():
    folder = settings.BASE_DIR / "static/vendor/katex"
    urls = re.findall(r"url\(([^)]+)\)", (folder / "katex.min.css").read_text(encoding="utf-8"))
    assert {folder / url for url in urls} == set((folder / "fonts").glob("*.woff2"))


def test_hand_written_css_uses_only_the_palette():
    for name in ["admin.css", "markdown-editor.css"]:
        css = (settings.BASE_DIR / "static/css" / name).read_text(encoding="utf-8")
        colors = {expand_hex(color) for color in re.findall(r"#[0-9a-fA-F]{3,8}\b", css)}
        assert colors <= set(PALETTE.values())
        assert not re.search(r"\b(rgba?|hsla?|oklch)\(", css)
        assert "http" not in css


def test_every_page_names_its_icon(client, db):
    """Without the name, browsers ask for /favicon.ico and report an error."""
    page = client.get("/fa/").content.decode()
    path = re.search(r'<link rel="icon"[^>]+href="/static/([^"]+)"', page)[1]
    assert (settings.BASE_DIR / "static" / path).exists()
