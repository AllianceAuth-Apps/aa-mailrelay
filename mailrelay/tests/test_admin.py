import datetime as dt
from unittest.mock import patch

from discordproxy.exceptions import DiscordProxyException

from django.contrib.admin.sites import AdminSite
from django.contrib.auth.models import Permission, User
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.timezone import now

from app_utils.testing import create_fake_user
from memberaudit.tests.utils import add_memberaudit_character_to_user

from mailrelay.admin import RelayConfigAdmin
from mailrelay.models import RelayConfig

from .factories import (
    create_character_mail,
    create_discord_category,
    create_discord_channel,
    create_eve_entities_from_evecharacter,
    create_eve_entity,
    create_fake_request,
    create_relay_config,
    create_superuser,
)

ADMIN_PATH = "mailrelay.admin"
MODELS_PATH = "mailrelay.models"


def create_staff_user(*codenames) -> User:
    user = User.objects.create_user(username="Lex Luthor", is_staff=True)
    user.user_permissions.set(
        Permission.objects.filter(
            content_type__app_label="mailrelay", codename__in=codenames
        )
    )
    return user


@patch(MODELS_PATH + ".MAILRELAY_OLDEST_MAIL_HOURS", 2)
class TestRelayConfigAdmin(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.modeladmin = RelayConfigAdmin(model=RelayConfig, admin_site=AdminSite())
        cls.admin_user = create_superuser(username="Clark Kent")
        cls.user = create_fake_user(1001, "Bruce Wayne")
        cls.character = add_memberaudit_character_to_user(cls.user, 1001)

    def test_channel_normal(self):
        # given
        category = create_discord_category(name="Gotham")
        channel = create_discord_channel(name="City Hall", category=category)
        config = create_relay_config(character=self.character, discord_channel=channel)
        # when
        result = self.modeladmin._channel(config)
        # then
        self.assertEqual(result, "Gotham / City Hall")

    def test_channel_empty(self):
        # given
        config = create_relay_config(character=self.character, discord_channel=None)
        # when
        result = self.modeladmin._channel(config)
        # then
        self.assertIn("Error", result)

    def test_organization(self):
        # given
        config = create_relay_config(character=self.character)
        # when
        result = self.modeladmin._organization(config)
        # then
        self.assertEqual(result, "Wayne Technologies Inc.<br>Wayne Enterprises")

    @patch(ADMIN_PATH + ".RelayConfigAdmin.message_user")
    @patch(ADMIN_PATH + ".create_discordproxy_client")
    def test_action_send_test_message(
        self, mock_create_discord_client, mock_message_user
    ):
        # given
        config = create_relay_config(character=self.character)
        request = create_fake_request(user=self.admin_user)
        queryset = RelayConfig.objects.all()
        # when
        self.modeladmin.send_test_message(request, queryset)
        # then
        channel_ids = {
            obj[1]["channel_id"]
            for obj in mock_create_discord_client.return_value.create_channel_message.call_args_list
        }
        self.assertSetEqual(channel_ids, {config.discord_channel.pk})
        self.assertTrue(mock_message_user.called)

    @patch(ADMIN_PATH + ".RelayConfigAdmin.message_user", spec=True)
    @patch(ADMIN_PATH + ".create_discordproxy_client", spec=True)
    def test_action_send_test_message_with_error(
        self, mock_create_discord_client, mock_message_user
    ):
        # given
        mock_create_discord_client.return_value.create_channel_message.side_effect = (
            DiscordProxyException
        )
        create_relay_config(character=self.character)
        request = create_fake_request(user=self.admin_user)
        queryset = RelayConfig.objects.all()
        # when
        self.modeladmin.send_test_message(request, queryset)
        # then
        self.assertTrue(mock_message_user.called)

    def test_should_open_new_change_view(self):
        # given
        create_discord_channel(name="City Hall")
        self.client.force_login(self.admin_user)
        # when
        response = self.client.get("/admin/mailrelay/relayconfig/")
        # then
        self.assertEqual(response.status_code, 200)

    def test_should_show_update_button_with_change_permission(self):
        # given
        user = create_staff_user("view_relayconfig", "change_relayconfig")
        self.client.force_login(user)
        # when
        response = self.client.get("/admin/mailrelay/relayconfig/")
        # then
        self.assertContains(
            response, reverse("mailrelay:admin_update_discord_channels")
        )

    def test_should_hide_update_button_without_change_permission(self):
        # given
        user = create_staff_user("view_relayconfig")
        self.client.force_login(user)
        # when
        response = self.client.get("/admin/mailrelay/relayconfig/")
        # then
        self.assertNotContains(
            response, reverse("mailrelay:admin_update_discord_channels")
        )

    def test_should_offer_resending_mails_with_change_permission(self):
        # given
        create_relay_config(character=self.character)
        self.client.force_login(create_staff_user("change_relayconfig"))
        # when
        response = self.client.get(reverse("admin:mailrelay_relayconfig_changelist"))
        # then
        self.assertContains(response, 'value="resent_mails"')

    def test_should_not_offer_resending_mails_without_change_permission(self):
        # given
        create_relay_config(character=self.character)
        self.client.force_login(create_staff_user("view_relayconfig"))
        # when
        response = self.client.get(reverse("admin:mailrelay_relayconfig_changelist"))
        # then
        self.assertContains(response, 'value="send_test_message"')
        self.assertNotContains(response, 'value="resent_mails"')

    @override_settings(
        CELERY_ALWAYS_EAGER=True, CELERY_EAGER_PROPAGATES_EXCEPTIONS=True
    )
    @patch(ADMIN_PATH + ".RelayConfigAdmin.message_user")
    @patch(MODELS_PATH + ".RelayConfig.send_mail", autospec=True)
    def test_action_resent_mails_should_resend_forwarded_mails_oldest_first(
        self, mock_send_mail, mock_message_user
    ):
        # given
        create_eve_entities_from_evecharacter(self.character.eve_character)
        create_eve_entity(id=1002, name="Peter Parker")
        newer_mail = create_character_mail(
            character=self.character, sender_id=1002, timestamp=now()
        )
        older_mail = create_character_mail(
            character=self.character,
            sender_id=1002,
            timestamp=now() - dt.timedelta(hours=1),
        )
        create_character_mail(character=self.character, sender_id=1002, timestamp=now())
        config = create_relay_config(character=self.character)
        config.mails_sent.add(newer_mail, older_mail)
        request = create_fake_request(user=self.admin_user)
        # when
        self.modeladmin.resent_mails(request, RelayConfig.objects.order_by("pk"))
        # then
        mails = [obj[1]["mail"] for obj in mock_send_mail.call_args_list]
        self.assertListEqual(mails, [older_mail, newer_mail])
        self.assertSetEqual(set(config.mails_sent.all()), {older_mail, newer_mail})
        mock_message_user.assert_called_once_with(
            request, "Started resending 2 mail(s) for 1 config(s)."
        )

    @patch(ADMIN_PATH + ".RelayConfigAdmin.message_user")
    def test_action_resent_mails_should_report_when_there_is_nothing_to_resend(
        self, mock_message_user
    ):
        # given
        config = create_relay_config(character=self.character)
        request = create_fake_request(user=self.admin_user)
        # when
        self.modeladmin.resent_mails(request, RelayConfig.objects.order_by("pk"))
        # then
        mock_message_user.assert_called_once_with(
            request, f"{config}: No mails to resend"
        )

    @patch(ADMIN_PATH + ".RelayConfigAdmin.message_user")
    @patch(ADMIN_PATH + ".create_discordproxy_client")
    def test_action_send_test_message_should_skip_configs_without_channel(
        self, mock_create_discord_client, mock_message_user
    ):
        # given
        config_1 = create_relay_config(character=self.character, discord_channel=None)
        config_2 = create_relay_config(character=self.character)
        request = create_fake_request(user=self.admin_user)
        queryset = RelayConfig.objects.order_by("pk")
        # when
        self.modeladmin.send_test_message(request, queryset)
        # then
        mock_create_message = (
            mock_create_discord_client.return_value.create_channel_message
        )
        channel_ids = [
            obj[1]["channel_id"] for obj in mock_create_message.call_args_list
        ]
        self.assertListEqual(channel_ids, [config_2.discord_channel.pk])
        mock_message_user.assert_any_call(
            request, f"{config_1}: No channel configured", level="WARNING"
        )

    @override_settings(
        CELERY_ALWAYS_EAGER=True, CELERY_EAGER_PROPAGATES_EXCEPTIONS=True
    )
    @patch(ADMIN_PATH + ".RelayConfigAdmin.message_user")
    @patch(MODELS_PATH + ".RelayConfig.send_mail", autospec=True)
    def test_action_resent_mails_should_skip_configs_without_channel(
        self, mock_send_mail, mock_message_user
    ):
        # given
        create_eve_entities_from_evecharacter(self.character.eve_character)
        create_eve_entity(id=1002, name="Peter Parker")
        mail = create_character_mail(
            character=self.character, sender_id=1002, timestamp=now()
        )
        config_1 = create_relay_config(character=self.character, discord_channel=None)
        config_1.mails_sent.add(mail)
        config_2 = create_relay_config(character=self.character)
        config_2.mails_sent.add(mail)
        request = create_fake_request(user=self.admin_user)
        # when
        self.modeladmin.resent_mails(request, RelayConfig.objects.order_by("pk"))
        # then
        configs = [obj[0][0] for obj in mock_send_mail.call_args_list]
        self.assertListEqual(configs, [config_2])
        mock_message_user.assert_any_call(
            request, f"{config_1}: No channel configured", level="WARNING"
        )
