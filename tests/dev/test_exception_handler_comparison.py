"""Keep exception comparisons conservative and free of source execution."""

import pytest

from dev.regressions.compare_exception_handlers import compare_handlers


PREFIX = "from urllib.error import HTTPError, URLError\n"
BEFORE = (
    PREFIX
    + "try:\n    read()\nexcept (OSError, HTTPError, URLError) as exc:\n    report(exc)\n"
)
AFTER = "try:\n    read()\nexcept OSError as exc:\n    report(exc)\n"


def test_redundant_subclasses_preserve_handler_coverage() -> None:
    """Removing subclasses already covered by OSError preserves the caught class set."""

    assert compare_handlers(BEFORE, AFTER) == 1


@pytest.mark.parametrize(
    "candidate,message",
    [
        (AFTER.replace("OSError", "ValueError"), "classes changed"),
        (AFTER.replace("report(exc)", "discard(exc)"), "body changed"),
        (AFTER.replace("OSError", "make_exception()"), "Unsupported"),
        ("OSError = ValueError\n" + AFTER, "shadowed"),
        ("from unknown import OSError\n" + AFTER, "shadowed"),
        (AFTER.replace("except ", "except* "), "context changed"),
    ],
)
def test_unsupported_or_changed_handlers_fail(candidate, message) -> None:
    """Reject changed semantics and expressions that would require executing source."""

    with pytest.raises(ValueError, match=message):
        compare_handlers(BEFORE, candidate)


@pytest.mark.parametrize(
    "source",
    [
        (
            "from .json import JSONDecodeError\ntry:\n    read()\nexcept JSONDecodeError:"
            "\n    pass\n"
        ),
        "from unknown import *\ntry:\n    read()\nexcept OSError:\n    pass\n",
        (
            "import json\ndef run():\n    import custom as json\n    try:\n        read()"
            "\n    except json.JSONDecodeError:\n        pass\n"
        ),
        (
            "import json\njson.JSONDecodeError = ValueError\ntry:\n    read()\nexcept json"
            ".JSONDecodeError:\n    pass\n"
        ),
        "try:\n    read()\nexcept ((ValueError,),):\n    pass\n",
    ],
)
def test_unestablished_exception_identity_is_rejected(source) -> None:
    """Identical text must not pass when class identity or tuple validity is unknown."""

    with pytest.raises(ValueError):
        compare_handlers(source, source)
