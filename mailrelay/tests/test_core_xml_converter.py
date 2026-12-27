from unittest.mock import patch

from django.test import TestCase
from esi.exceptions import HTTPServerError
from eveuniverse.tests.testdata.factories_2 import CitadelTypeFactory

from mailrelay.core.xml_converter import eve_xml_to_discord_markup

XML_CONVERTER_PATH = "mailrelay.core.xml_converter"


class TestXmlToMarkup(TestCase):
    def test_should_replace_line_breaks(self):
        # when
        result = eve_xml_to_discord_markup("alpha<br>bravo<br><br>charlie")
        # then
        self.assertEqual(result, "alpha\nbravo\n\ncharlie")

    def test_should_convert_bold(self):
        # when
        result = eve_xml_to_discord_markup("<b>alpha</b>")
        # then
        self.assertEqual(result, "**alpha**")

    def test_should_convert_italic(self):
        # when
        result = eve_xml_to_discord_markup("<i>alpha</i>")
        # then
        self.assertEqual(result, "_alpha_")

    def test_should_convert_underline(self):
        # when
        result = eve_xml_to_discord_markup("<u>alpha</u>")
        # then
        self.assertEqual(result, "__alpha__")

    def test_should_convert_url_links(self):
        # when
        result = eve_xml_to_discord_markup(
            '<a href="https://www.example.com">alpha</a>'
        )
        # then
        self.assertEqual(result, "[alpha](https://www.example.com)")

    def test_should_handle_other_links(self):
        # given
        CitadelTypeFactory(id=35825)
        # when
        result = eve_xml_to_discord_markup(
            '<a href="showinfo:35825//1033237775571">alpha</a>'
        )
        # then
        self.assertEqual(result, "**alpha**")

    @patch(XML_CONVERTER_PATH + ".evexml.eve_link_to_url")
    def test_should_convert_mail_when_a_link_can_not_be_resolved(
        self, mock_eve_link_to_url
    ):
        # given
        mock_eve_link_to_url.side_effect = [
            HTTPServerError(status_code=503, headers={}, data=None),
            "https://www.example.com",
        ]
        # when
        result = eve_xml_to_discord_markup(
            '<a href="showinfo:5//30004984">alpha</a> <a href="showinfo:2//1">bravo</a>'
        )
        # then
        self.assertEqual(result, "**alpha** [bravo](https://www.example.com)")
