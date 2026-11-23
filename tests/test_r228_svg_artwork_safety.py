import pytest
from windows_icon import validate_svg_artwork


def test_safe_static_vector_and_local_gradient():
    validate_svg_artwork('''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <defs><linearGradient id="g"><stop stop-color="#fff"/></linearGradient></defs>
        <rect width="24" height="24" fill="url(#g)"/></svg>''')


@pytest.mark.parametrize('payload', [
    '<svg xmlns="http://www.w3.org/2000/svg" onload="evil()"/>',
    '<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><image href="https://example.com/x"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><foreignObject/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><rect style="fill:url(https://example.com/a)"/></svg>',
    '<!DOCTYPE svg [<!ENTITY a SYSTEM "file:///etc/passwd">]><svg xmlns="http://www.w3.org/2000/svg"/>',
    '<html/>',
    '<svg',
])
def test_active_or_invalid_svg_is_rejected(payload):
    with pytest.raises(ValueError):
        validate_svg_artwork(payload)
