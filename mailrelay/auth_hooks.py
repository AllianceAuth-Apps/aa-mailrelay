"""Alliance Auth hooks for Mail Relay."""

from allianceauth import hooks
from allianceauth.services.hooks import UrlHook

from . import urls


@hooks.register("url_hook")
def register_urls():
    """Register the URLs of Mail Relay."""
    return UrlHook(urls, "mailrelay", r"^mailrelay/")
