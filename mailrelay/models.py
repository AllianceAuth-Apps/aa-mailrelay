"""Models for Mail Relay."""

import datetime as dt

from discordproxy.discord_api_pb2 import Embed

from django.db import models
from django.utils.timezone import now

from allianceauth.services.hooks import get_extension_logger
from app_utils.datetime import DATETIME_FORMAT
from app_utils.logging import LoggerAddTag
from app_utils.urls import static_file_absolute_url
from memberaudit.models import Character, CharacterMail

from . import __title__
from .app_settings import MAILRELAY_OLDEST_MAIL_HOURS, MAILRELAY_RELAY_GRACE_MINUTES
from .core.xml_converter import eve_xml_to_discord_markup
from .managers import DiscordChannelManager
from .providers import create_discordproxy_client
from .utils import chunks_by_lines

logger = LoggerAddTag(get_extension_logger(__name__), __title__)


class RelayConfig(models.Model):
    """A configuration for mail relay."""

    # label IDs are defined by ESI
    _LABEL_ID_SENT = 2
    _LABEL_IDS_RECEIVED = (1, 4, 8)  # inbox, corporation, alliance

    class ChannelPingType(models.TextChoices):
        """A ping type."""

        NONE = "PN", "(none)"
        HERE = "PH", "@here"
        EVERYONE = "PE", "@everyone"

    class MailCategory(models.TextChoices):
        """A mail category."""

        ALL = "AL", "All mails"
        ALLIANCE = "AM", "Alliance mails"
        CORPORATION = "CM", "Corporation mails"

    character = models.ForeignKey(Character, on_delete=models.CASCADE)
    discord_channel = models.ForeignKey(
        "DiscordChannel", on_delete=models.SET_NULL, null=True
    )
    is_enabled = models.BooleanField(
        default=True,
        help_text="Toogle for activating or deactivating relaying mails.",
    )
    last_service_run_at = models.DateTimeField(
        null=True,
        default=None,
        editable=False,
        help_text="Time of last successful service run.",
    )
    mail_category = models.CharField(
        max_length=2,
        choices=MailCategory.choices,
        help_text="Category of mails that you want to relay to Discord.",
    )
    mails_sent = models.ManyToManyField(
        CharacterMail,
        related_name="+",
        editable=False,
        help_text="Latest mails that have already been sent.",
    )
    ping_type = models.CharField(
        max_length=2,
        choices=ChannelPingType.choices,
        default=ChannelPingType.NONE,
        verbose_name="channel pings",
        help_text="Option to ping every member of the channel.",
    )

    def __str__(self) -> str:
        return f"#{self.pk}"

    @property
    def is_service_up(self) -> bool | None:
        """Return True if service is up, else False."""
        if not self.last_service_run_at:
            return None

        return now() - self.last_service_run_at < dt.timedelta(
            minutes=MAILRELAY_RELAY_GRACE_MINUTES
        )

    def new_mails_queryset(self) -> models.QuerySet:
        """Determine which mails have not yet been sent."""
        if oldest_timestamp := self._oldest_timestamp():
            # remove the links only, the mails belong to Member Audit
            old_mails = self.mails_sent.filter(timestamp__lt=oldest_timestamp)
            self.mails_sent.remove(*old_mails)

        return self._matching_mails_queryset().exclude(
            pk__in=self.mails_sent.values_list("pk", flat=True)
        )

    def sent_mails_queryset(self) -> models.QuerySet:
        """Determine which mails have already been sent and still match this config."""
        return self._matching_mails_queryset().filter(
            pk__in=self.mails_sent.values_list("pk", flat=True)
        )

    @staticmethod
    def _oldest_timestamp() -> dt.datetime | None:
        if not MAILRELAY_OLDEST_MAIL_HOURS:
            return None
        return now() - dt.timedelta(hours=MAILRELAY_OLDEST_MAIL_HOURS)

    def _matching_mails_queryset(self) -> models.QuerySet:
        """Return mails matching the age limit and mail category, sent or not."""
        mails_qs = self.character.mails.select_related("sender")
        if oldest_timestamp := self._oldest_timestamp():
            mails_qs = mails_qs.filter(timestamp__gte=oldest_timestamp)

        if self.mail_category == self.MailCategory.ALL:
            # a sent mail can also be a received one, e.g. to the own corporation
            sent_only_mails = self.character.mails.filter(
                labels__label_id=self._LABEL_ID_SENT
            ).exclude(labels__label_id__in=self._LABEL_IDS_RECEIVED)
            mails_qs = mails_qs.exclude(pk__in=sent_only_mails.values("pk"))

        elif self.mail_category == self.MailCategory.ALLIANCE:
            alliance_id = self.character.eve_character.alliance_id
            if alliance_id:
                mails_qs = mails_qs.filter(recipients__id=alliance_id)
            else:
                mails_qs = mails_qs.none()

        elif self.mail_category == self.MailCategory.CORPORATION:
            corporation_id = self.character.eve_character.corporation_id
            mails_qs = mails_qs.filter(recipients__id=corporation_id)

        else:
            raise NotImplementedError(f"Unknown mail category: {self.mail_category}")

        return mails_qs

    def send_mail(self, mail: CharacterMail) -> bool:
        """Send one mail to channel and return True if it was sent.

        Args:
        - mail: mail to be sent
        - timeout: timeout for request to Discord in seconds
        """
        if not mail.body:
            return False

        if not self.discord_channel:
            raise ValueError(f"No channel configured for config {self}")

        client = create_discordproxy_client()
        embeds = self._generate_embeds(mail)
        for num, embed in enumerate(embeds, start=1):
            content = self._content_with_mentions() if num == 1 else ""
            client.create_channel_message(
                channel_id=self.discord_channel.id, content=content, embed=embed
            )
        self.mails_sent.add(mail)
        return True

    def _content_with_mentions(self) -> str:
        if self.ping_type == self.ChannelPingType.EVERYONE:
            mention = "@everyone "
        elif self.ping_type == self.ChannelPingType.HERE:
            mention = "@here "
        else:
            mention = ""
        if self.mail_category == self.MailCategory.ALLIANCE:
            title = "Alliance"
        elif self.mail_category == self.MailCategory.CORPORATION:
            title = "Corporation"
        else:
            title = "Eve"
        return f"{mention}**New {title} Mail**"

    def _generate_embeds(self, mail: CharacterMail) -> list:
        recipients = ", ".join(
            [obj.name_plus for obj in mail.recipients.order_by("name")]
        )
        from_name = mail.sender.name_plus if mail.sender else "?"
        sent_text = mail.timestamp.strftime(DATETIME_FORMAT) if mail.timestamp else "?"
        full_description = (
            f"**From**: {from_name}\n**Sent**: {sent_text}\n**To**: {recipients}\n\n"
        )
        full_description += eve_xml_to_discord_markup(mail.body)
        description_chunks = chunks_by_lines(full_description, 3500)
        chunks_count = len(description_chunks)
        footer_icon_url = static_file_absolute_url("mailrelay/mailrelay_logo.png")
        embeds = []
        for num, description_chunk in enumerate(description_chunks, start=1):
            footer_text = __title__
            footer_text += f" {num}/{chunks_count}" if chunks_count > 1 else ""
            title = mail.subject if num == 1 else ""
            embeds.append(
                Embed(
                    footer=Embed.Footer(text=footer_text, icon_url=footer_icon_url),
                    description=description_chunk,
                    timestamp=mail.timestamp.isoformat() if mail.timestamp else None,
                    title=title,
                )
            )
        return embeds

    def record_service_run(self):
        """Record successful service run."""
        self.last_service_run_at = now()
        self.save(update_fields=["last_service_run_at"])


class DiscordChannel(models.Model):
    """A Discord channel."""

    id = models.BigIntegerField(primary_key=True)
    name = models.CharField(max_length=100, db_index=True)
    category = models.ForeignKey(
        "DiscordCategory",
        on_delete=models.SET_DEFAULT,
        default=None,
        null=True,
        related_name="channels",
    )
    last_update_at = models.DateTimeField(auto_now=True)

    objects = DiscordChannelManager()

    def __str__(self) -> str:
        if self.category:
            return f"{self.category.name} / {self.name}"
        return str(self.name)


class DiscordCategory(models.Model):
    """A Discord category."""

    id = models.BigIntegerField(primary_key=True)
    name = models.CharField(max_length=100, db_index=True)
    last_update_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Discord categories"

    def __str__(self) -> str:
        return str(self.name)
