"""The pixel-art look: the scene file is up to date and the helpers escape job text."""
from fisherman import scene, theme
from fisherman.models import Flag


def test_static_scene_is_up_to_date():
    # run `python -m fisherman.scene` after changing a sprite
    assert scene.STATIC_SVG.read_text() == scene.svg_document()


def test_scene_is_deterministic():
    assert scene.scene() == scene.scene()


def test_job_text_is_escaped():
    html = theme.flags_html([Flag(kind="language", text="<script>x</script> Fluent German")], {"language": "Language"})
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert "<b>" not in theme.badge("<b>Remote</b>")


def test_every_page_has_a_view_and_icon():
    import os
    for key, file, name, sub, ic in theme.PAGES:
        assert os.path.exists(file), file
        assert ic in scene.ICONS
    assert theme.source_name("himalayas") == "Himalayas"
    assert theme.source_name("lever") == "Lever · spot"
