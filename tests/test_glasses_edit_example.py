from PIL import Image, ImageChops

from conftest import SKILLS_DIR


def test_changing_a_jacket_does_not_fix_the_glasses() -> None:
    strip = SKILLS_DIR / "otsev-lozhnogo-uspeha-operatsii" / "examples" / "oprava.png"
    with Image.open(strip) as image:
        assert image.size == (480, 132)
        original, before, reported, corrected = [
            image.crop((x, 0, x + 120, 132)) for x in range(0, 480, 120)
        ]

    # Отрицательный контроль. Куртка изменилась, область глаз осталась прежней.
    assert ImageChops.difference(before, reported).getbbox() is not None
    eyes = (26, 23, 100, 66)
    assert before.crop(eyes).tobytes() == reported.crop(eyes).tobytes()
    rim = (97, 47, 26)
    bridge = (59, 49)
    assert reported.getpixel(bridge) != rim
    assert corrected.getpixel(bridge) == rim

    for x, y in [(45, 45), (73, 51)]:
        assert corrected.getpixel((x, y)) == original.getpixel((x, y))
        assert any(corrected.getpixel((x, row)) == rim for row in range(y - 10, y))
        assert any(corrected.getpixel((x, row)) == rim for row in range(y + 1, y + 11))

    # В контрольной паре каждая перемена за пределами штрихов оправы — ошибка.
    for y in range(original.height):
        for x in range(original.width):
            pixel = corrected.getpixel((x, y))
            assert pixel == rim or pixel == original.getpixel((x, y))
