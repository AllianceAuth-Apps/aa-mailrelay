from unittest.mock import patch

from discordproxy.exceptions import DiscordProxyException

from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory

from app_utils.testing import NoSocketsTestCase

from mailrelay.views import admin_update_discord_channels

from .factories import create_superuser

VIEWS_PATH = "mailrelay.views"


@patch(VIEWS_PATH + ".DiscordChannel.objects.sync")
@patch(VIEWS_PATH + ".messages")
class TestViews(NoSocketsTestCase):
    def test_should_post_success_message(self, mock_messages, mock_sync):
        # given
        mock_sync.return_value = 3
        factory = RequestFactory()
        request = factory.post("/mailrelay/admin_update_discord_channels/")
        request.user = create_superuser(username="Clark Kent")
        # when
        response = admin_update_discord_channels(request)
        # then
        self.assertEqual(response.status_code, 302)
        self.assertTrue(mock_messages.success.called)

    def test_should_post_warning_message(self, mock_messages, mock_sync):
        # given
        mock_sync.side_effect = DiscordProxyException
        factory = RequestFactory()
        request = factory.post("/mailrelay/admin_update_discord_channels/")
        request.user = create_superuser(username="Clark Kent")
        # when
        response = admin_update_discord_channels(request)
        # then
        self.assertEqual(response.status_code, 302)
        self.assertTrue(mock_messages.warning.called)

    def test_should_not_update_channels_without_permission(
        self, mock_messages, mock_sync
    ):
        # given
        factory = RequestFactory()
        request = factory.post("/mailrelay/admin_update_discord_channels/")
        request.user = User.objects.create_user(username="Lex Luthor", is_staff=True)
        # when/then
        with self.assertRaises(PermissionDenied):
            admin_update_discord_channels(request)
        self.assertFalse(mock_sync.called)

    def test_should_not_update_channels_with_get_request(
        self, mock_messages, mock_sync
    ):
        # given
        factory = RequestFactory()
        request = factory.get("/mailrelay/admin_update_discord_channels/")
        request.user = create_superuser(username="Clark Kent")
        # when
        response = admin_update_discord_channels(request)
        # then
        self.assertEqual(response.status_code, 405)
        self.assertFalse(mock_sync.called)
